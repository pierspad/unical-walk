// Reproducible, HUD-free renders of the local campus only.
import {parseArgs} from "node:util";
import {existsSync, readFileSync, mkdirSync, writeFileSync, renameSync} from "node:fs";
import {resolve} from "node:path";
import {chromium} from "playwright-core";
import {createServer} from "vite";
import {toWorld} from "../src/registration.js";

const string = {type:"string"};
const {values:o} = parseArgs({options:{
  hero:{type:"boolean"}, building:string, lat:string, lon:string, distance:string,
  tilt:string, headings:string, out:string
}});
const map = JSON.parse(readFileSync("public/survey/campus_map.json"));
const headings = (o.headings ?? "0,45,90,135,180,225,270,315").split(",").map(Number);
const tilt = Number(o.tilt ?? 36);
let distance = Number(o.distance ?? 42);
if (!(tilt>=0 && tilt<90 && distance>=3 && distance<=2500) ||
    !headings.every(h=>h>=0 && h<360) || new Set(headings).size!==headings.length)
  throw Error("Use unique headings [0,360), tilt [0,90) and distance [3,2500] metres.");
let lat=Number(o.lat), lon=Number(o.lon), y=null;
if (o.building) {
  const matches = map.buildings.filter(b=>b.name===o.building || b.id===o.building);
  if (matches.length!==1) throw Error("Specify a unique building name or OSM ID");
  const b=matches[0];
  if (b.extra_osm) throw Error("No standard volume for this footprint. Use coordinates instead.");
  if (!o.distance) distance=Math.max(42,Math.ceil(2.35*Math.hypot(b.radius_m,b.height_m/2)));
  lat=b.lat; lon=b.lon; y=b.ground_m+b.height_m/2;
}
const [s,w,n,e]=map.bounds;
if (!o.hero && !(lat>=s && lat<=n && lon>=w && lon<=e))
  throw Error("Choose --hero, --building 30A or --lat and --lon inside the campus.");
const [x,z]=toWorld([lon,lat],map.origin);
const dir=resolve(o.hero?"../docs/assets":o.out ?? "../exports/views/"+(o.building?.replace(/[^a-z0-9_-]/gi,"_") || [lat,lon].join("_")));
mkdirSync(dir,{recursive:true});
const server=await createServer({
  server:{host:"127.0.0.1",port:5196},
  plugins:[{name:"offline-camera",transform(source,id){
    if (!id.endsWith("/src/main.js")) return;
    return source.replace("await renderer.compileAsync(scene, camera);","")
      .replace("\nanimate();","") + `
    window.captureCampus = ({hero,x,y,z,heading,tilt,distance})=>{
      const a=heading*Math.PI/180, t=tilt*Math.PI/180;
      setMode("orbit");
      omino.visible=markerRing.visible=false;
      const target=hero ? new THREE.Vector3(0,24,-65)
        : new THREE.Vector3(x,y??groundHeightAt(x,z),z);
      if (!Number.isFinite(target.y)) throw Error("No surface at this point");
      if (hero) camera.position.set(270,194,225);
      else camera.position.set(target.x-distance*Math.sin(t)*Math.sin(a),
        target.y+distance*Math.cos(t),target.z+distance*Math.sin(t)*Math.cos(a));
      camera.fov = 58;
      camera.lookAt(target);
      camera.updateProjectionMatrix();
      refreshShadow(target,true);
      renderer.render(scene,camera);
      const canvas=renderer.domElement;
      const sample=document.createElement("canvas");
      sample.width=sample.height=64;
      const ctx=sample.getContext("2d");
      ctx.drawImage(canvas,0,0,64,64);
      if (new Set(new Uint32Array(ctx.getImageData(0,0,64,64).data.buffer)).size<32)
        throw Error("Empty or uniform frame");
      return {png:canvas.toDataURL(), pose:{target:target.toArray(), camera:camera.position.toArray(),
        width:canvas.width,height:canvas.height,fovY:camera.fov,
        projection:camera.projectionMatrix.toArray(),world:camera.matrixWorld.toArray()}};
    };`;
  }}]
});
let browser;
try {
  await server.listen();
  browser=await chromium.launch({
    executablePath:process.env.CHROMIUM || (!process.env.CI && existsSync("/usr/bin/chromium")?"/usr/bin/chromium":undefined),
    args:["--enable-unsafe-swiftshader"]
  });
  const page=await browser.newPage({viewport:{width:1600,height:900}});
  page.on("pageerror",console.error);
  await page.goto(server.resolvedUrls.local[0]);
  await page.waitForSelector('#loading[data-ready="1"]',{state:"attached",timeout:120000});
  const poses=[];
  for (const heading of o.hero?[0]:headings) {
    const {png,pose}=await page.evaluate(opts=>window.captureCampus(opts),
      {hero:o.hero,x,y,z,heading,tilt,distance});
    const file=o.hero?"unical-walk-hero.png":heading+".png";
    const path=resolve(dir,file);
    writeFileSync(path+".tmp",Buffer.from(png.split(",")[1],"base64"));
    renameSync(path+".tmp",path);
    console.log(path);
    poses.push({file,heading,...pose});
  }
  if (!o.hero) writeFileSync(resolve(dir,"poses.json"),JSON.stringify({
    source:"UniCal Walk synthetic render",origin:map.origin,axes:"east, up, south (metres)",
    matrices:"Three.js column-major",lat,lon,distance,tilt,poses
  },null,2));
} finally {
  await browser?.close();
  await server.close();
}
