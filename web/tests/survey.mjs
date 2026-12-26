import assert from "node:assert/strict";
import {chromium} from "playwright-core";
import {createServer} from "vite";

const server = await createServer({server:{host:"127.0.0.1",port:5195}});
await server.listen();
const browser = await chromium.launch({executablePath:process.env.CHROMIUM || "/usr/bin/chromium"});
try {
  const page = await browser.newPage({viewport:{width:1366,height:850}});
  const errors = [];
  page.on("pageerror", e=>errors.push(e.message));
  page.setDefaultTimeout(7500);
  // Static test never touches local annotations.
  await page.route("**/api/health", route => route.abort());
  await page.goto(server.resolvedUrls.local[0] + "survey.html");
  async function select() {
    await page.waitForSelector("#mode-dot.static");
    await page.fill("#search-input","30A");
    await page.locator(".sr-item").filter({hasText:"30A"}).first().click();
    await page.click('[data-dir="NE"]');
    assert.match(await page.getAttribute("#tracer-earth-link","href"), /earth\.google\.com.*45h,\d+t/);
  }
  async function discard() {
    const closed = page.evaluate(() => new Promise(resolve =>
      document.querySelector("#preview").addEventListener("close", () => resolve(true), {once:true})));
    await page.click('#preview [value="cancel"]');
    await closed;
  }
  const openMoreMenu = () => page.evaluate(() => { document.querySelector("#tracer-more-menu").open = true; });
  await select();
  assert.equal(await page.isVisible(".topbar"),false);
  assert.equal(await page.isVisible("#align-bar"),false);
  assert.equal((await page.locator("#tracer-view").boundingBox()).y,0);
  // Test persistent 1-permission getDisplayMedia reuse with a synthetic browser stream.
  await openMoreMenu();
  assert.equal(await page.isChecked("#delay"), true);
  assert.match(await page.textContent("label.delay"), /2\s*s/);
  await page.uncheck("#delay");
  await page.evaluate(() => {
    window.gdmCalls = 0;
    window.openCalls = [];
    window._origOpen = window.open;
    window.open = (url, target) => {
      window.openCalls.push({ url, target });
      const win = { closed: false, location: { href: url }, close() { this.closed = true; } };
      return win;
    };
    const canvas = document.createElement("canvas");
    canvas.width = 1440;
    canvas.height = 900;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, 720, 900);
    navigator.mediaDevices.getDisplayMedia = async () => {
      window.gdmCalls++;
      window.testStream = canvas.captureStream(10);
      const timer = setInterval(() => {
        if (!window.testStream.active) return clearInterval(timer);
        ctx.fillStyle = "#141414";
        ctx.fillRect(720, 0, 720, 900);
      }, 50);
      return window.testStream;
    };
  });
  // Test persistent capture on E & S so NE remains clean for the file-upload/discard test.
  await page.click('[data-swdir="E"]');
  await openMoreMenu();
  await page.click("#capture-tab");
  await page.waitForSelector("#tracer-empty.hidden", { state: "attached" });
  assert.equal(await page.evaluate(() => window.gdmCalls), 1);
  assert.equal(await page.evaluate(() => window.testStream.active), true);
  await openMoreMenu();
  assert.equal(await page.isVisible("#capture-status"), true);
  assert.match(await page.evaluate(() => window.openCalls[0].url), /earth\.google\.com/);
  assert.equal(await page.evaluate(() => window.openCalls[0].target), "unical_earth_capture");
  await page.click('[data-swdir="S"]');
  await openMoreMenu();
  await page.click("#capture-tab");
  await page.waitForSelector("#tracer-empty.hidden", { state: "attached" });
  assert.equal(await page.evaluate(() => window.gdmCalls), 1);
  await openMoreMenu();
  await page.click("#disconnect-capture");
  assert.equal(await page.evaluate(() => window.testStream.active), false);
  // Verify parking entities are searchable & open the drawer cleanly
  await page.click("#tracer-back");
  assert.equal(await page.isVisible(".topbar"),true);
  await page.fill("#search-input", "Parcheggio");
  await page.locator(".sr-item").filter({ hasText: /Parcheggio/ }).first().click();
  await page.waitForSelector("#building-drawer:not(.hidden)");
  assert.match(await page.textContent("#b-dept"), /Parcheggio/);
  await page.click("#drawer-close");
  await page.fill("#search-input", "30A");
  await page.locator(".sr-item").filter({ hasText: "30A" }).first().click();
  await page.click('[data-dir="NE"]');
  assert.equal(await page.isVisible("#capture-status"), false);
  await page.evaluate(() => { window.open = window._origOpen; });
  await page.click('[data-swdir="NE"]');
  const png = await page.screenshot();
  const upload = () => page.setInputFiles("#tracer-file-input",{name:"test.png",mimeType:"image/png",buffer:png});
  await upload();
  await discard();
  await openMoreMenu();
  assert.equal(await page.isVisible("#remove-view"),false);
  await upload();
  await page.click('#preview [value="save"]');
  await page.waitForSelector("#tracer-empty.hidden",{state:"attached"});
  assert.equal(await page.isVisible("#align-bar"),true);
  assert.match(await page.textContent("#fit-info"), /senza posa/);
  const frame = {schema:"unical-frame-v1",building_id:"w1279361641",width:1366,height:850,
    frame_id:"walk_42",pts_us:123456,center:[40,50,217],right:[1,0,0],forward:[0,1,0],
    fx:1200,fy:1200,cx:683,cy:425};
  await page.setInputFiles("#frame-pose",{name:"frame.json",mimeType:"application/json",
    buffer:Buffer.from(JSON.stringify(frame))});
  await page.waitForFunction(()=>JSON.parse(localStorage.unical_studio_annotations)
    .buildings.w1279361641.views.NE.pose?.frame?.frame_id==="walk_42");
  await page.waitForSelector("#confirm-next:not(.hidden)");
  await page.click("#confirm-next");
  await page.waitForFunction(() => {
    const rec = JSON.parse(localStorage.unical_studio_annotations || "{}").buildings?.w1279361641;
    return rec?.views?.NE?.confirmed === true && Boolean(rec?.model3d);
  });
  await page.click('[data-swdir="NE"]');
  await page.waitForSelector("#tracer-empty.hidden",{state:"attached"});
  await page.evaluate(() => { document.querySelector("#interior").open = true; });
  await page.click("#register");
  const rect=await page.locator("#tracer-canvas").boundingBox();
  const x=rect.x+rect.width/2,y=rect.y+rect.height/2;
  for (const [dx,dy] of [[-300,200],[300,200],[300,-200],[-300,-200]]) await page.mouse.click(x+dx,y+dy);
  await page.click('[data-ttool="line"]');
  await page.mouse.click(450,400);
  await page.mouse.click(550,400);
  assert.match(await page.textContent("#alignment"),/1 elementi 3D/);
  // Test right-click delete + Ctrl+Z undo restoring the traced element
  await page.mouse.click(500,400,{button:"right"});
  assert.doesNotMatch(await page.textContent("#alignment"),/1 elementi 3D/);
  await page.keyboard.press("Control+z");
  assert.match(await page.textContent("#alignment"),/1 elementi 3D/);
  const popup=page.waitForEvent("popup");
  await page.click("#align-bar .open-model");
  const model=await popup;
  assert.match(model.url(),/preview=w1279361641/);
  await model.close();
  await page.reload();
  await select();
  await page.waitForSelector("#tracer-empty.hidden",{state:"attached"});
  const saved = await page.evaluate(()=>JSON.parse(localStorage.unical_studio_annotations).buildings.w1279361641);
  assert.equal(saved.views.NE.pose.frame.pts_us,123456);
  assert.equal(saved.fit.observations,0);
  await openMoreMenu();
  page.once("dialog", d=>d.accept());
  await page.click("#remove-view");
  await page.waitForSelector("#tracer-empty");
  // Verify removed photo does NOT leave the direction badge marked green/completed
  assert.equal(await page.locator('[data-swdir="NE"].traced').count(), 0);
  const v = await page.evaluate(()=>JSON.parse(localStorage.unical_studio_annotations).buildings.w1279361641.views.NE);
  assert.equal(v.photo,undefined);
  assert.equal(v.confirmed,false);
  assert.equal(v.lines.length,1);
  await page.click("#tracer-back");
  await page.click("#tool-surface");
  for (const [x,y] of [[360,410],[440,412],[450,500]]) await page.mouse.click(x,y);
  await page.click("#finish-ground");
  assert.match(await page.textContent("#point-count"),/1 forme/);
  assert.deepEqual(errors,[]);
  console.log("30A · Earth, preview, discard, save, reload, removal and line retention OK");
} finally {
  await browser.close();
  await server.close();
}
