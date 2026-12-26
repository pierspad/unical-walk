import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {chromium} from "playwright-core";
import {createServer} from "vite";

const server=await createServer({server:{host:"127.0.0.1",port:5197}});
await server.listen();
const browser=await chromium.launch({executablePath:process.env.CHROMIUM || "/usr/bin/chromium"});
try {
  const page=await browser.newPage({viewport:{width:1366,height:850}});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(5000);
  let saved;
  const image=await page.evaluate(()=>{
    const c=document.createElement("canvas");
    c.width=640;c.height=360;
    const ctx=c.getContext("2d");
    ctx.fillStyle="white";ctx.fillRect(128,72,384,216);
    return c.toDataURL("image/jpeg");
  });
  const poly=[[.2,.2],[.8,.2],[.8,.8],[.2,.8]];
  // Intercept every local API request, including uploads and saves.
  await page.route("**/api/**",route=>{
    const req=route.request(), path=new URL(req.url()).pathname;
    const body=req.postDataJSON();
    let json={};
    if (path==="/api/campus-map") json=JSON.parse(readFileSync("public/survey/campus_map.json"));
    if (path==="/api/orbis-video") {
      if (body.action==="list") json={sessions:[{id:"walk",name:"Giro"}]};
      else if (body.action==="info") json={count:100,duration:3.3};
      else if (body.action==="trajectory-status") json={state:"idle"};
      else if (body.action==="trajectory") json={state:"done",reference:"campus_xy",count:12,selected:13,start:0,end:3200000,
        diagnostics:{gps_rms_m:1.75},preview:[[0,0],[3,4],[12,3]]};
      else if (body.action==="posed") {
        const lens={width:640,height:360,fx:520,fy:520,cx:320,cy:180,k:0};
        json={image,index:90,pts_us:3000000,height:body.height,polygons:[],lens,pose:{...lens,
          schema:"unical-frame-v1",frame_id:"orb_walk_90",center:[40,50,217],right:[1,0,0],forward:[0,1,0],
          pts_us:3000000,support:150}};
      }
      else json={image,index:body.polygon?60:5,pts_us:body.polygon?2000000:166667,
        polygons:[poly],support:body.polygon?45:null};
    }
    if (path==="/api/upload-building-view") json={path:"private/"+body.dir+".jpg"};
    if (path==="/api/annotations") saved=body.buildings.w1279361641;
    if (path.startsWith("/api/photo/")) return route.fulfill({contentType:"image/jpeg",body:Buffer.from(image.split(",")[1],"base64")});
    return route.fulfill({json});
  });
  await page.goto(server.resolvedUrls.local[0]+"survey.html");
  await page.waitForSelector("#mode-dot.local");
  await page.fill("#search-input","30A");
  await page.locator(".sr-item").filter({hasText:"30A"}).first().click();
  await page.click('[data-dir="NE"]');
  await page.click("#orbis-empty");
  await page.click("#orbis-find");
  await page.click("#orbis-save");
  await page.waitForSelector("#tracer-empty.hidden",{state:"attached"});
  assert.equal(saved.views.NE.unposed,true);
  assert.equal(saved.views.NE.regions[0].confirmed,false);
  await page.click("#tracer-canvas");
  await page.click("#tracer-more-menu summary");
  await page.click("#orbis-open");
  await page.click("#orbis-follow");
  await page.waitForSelector("#orbis-save:enabled");
  assert.match(await page.textContent("#orbis-info"),/45 punti/);
  assert.equal(await page.locator('#orbis-dir option[value="NE"]').count(),0);
  await page.selectOption("#orbis-dir","E");
  await page.click("#orbis-save");
  await page.waitForSelector("#orbis",{state:"hidden"});
  assert.equal(saved.views.E.orbis.sourcePts,166667);
  assert.equal(saved.views.E.regions[0].originId,saved.views.NE.regions[0].id);
  assert.equal(saved.fit.observations,0);
  await page.click("#tracer-more-menu summary");
  await page.click("#orbis-open");
  await page.click("#orbis-solve");
  await page.waitForSelector("#orbis-path");
  await page.fill("#orbis-height","1.6");
  await page.click("#orbis-posed");
  await page.waitForSelector("#orbis-save:enabled");
  await page.selectOption("#orbis-dir","S");
  await page.click("#orbis-save");
  await page.waitForSelector("#orbis",{state:"hidden"});
  assert.equal(saved.views.S.pose.frame.pts_us,3000000);
  assert.equal(saved.views.S.unposed,false);
  assert.equal(saved.views.S.orbis.height,1.6);
  assert.equal(saved.fit.observations,0);
  assert.deepEqual(errors,[]);
  console.log("OrbisCam review, tracking, provenance and empty destinations OK");
} finally {
  await browser.close();
  await server.close();
}
