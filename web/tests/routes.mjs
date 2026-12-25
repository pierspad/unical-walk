import assert from "node:assert/strict";
import { chromium } from "playwright-core";
import { createServer } from "vite";

// Use the exported Draco model, the viewer's collision code and fixed physics
// steps. Inject the test bindings only into the local test server.
const server = await createServer({
  server: { host: "127.0.0.1", port: 5193 },
  plugins: [{
    name: "walk-test",
    transform(source, id) {
      if (id.endsWith("/src/main.js")) {
        return source.replace("renderer.render(scene, camera);","").replace("renderMinimap2D();","")
          .replace("await renderer.compileAsync(scene, camera);","") + "\nwindow.walkTest = { keys, look, camera, ominoState, updateOmino, ceilingHeightAt, collision, groundHeightAt, deckAt, setDeckLevel, data: () => manifest };";
      }
    },
  }],
});
let browser;
try {
  await server.listen();
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM || "/usr/bin/chromium",
    args: ["--enable-unsafe-swiftshader"],
  });
  const page = await browser.newPage({ viewport: {width: 800, height: 540} });
  page.on("pageerror", e => console.error(e));
  await page.goto(server.resolvedUrls.local[0]);
  await page.waitForSelector('#loading[data-ready="1"]', {state:"attached", timeout:60000});
  await page.click("#btn-enter-explore");
  await page.waitForSelector("#loading.hidden", {state:"attached", timeout:10000});
  await page.keyboard.press("m");
  assert.equal(await page.locator("#minimap-wrap.expanded").count(),1);
  await page.keyboard.press("m");
  await page.keyboard.press("h");
  assert.equal(await page.isVisible("#hud-body"),false);
  await page.keyboard.press("h");
  await page.keyboard.press("u");
  assert.equal(await page.isVisible("#minimap-wrap"),false);
  await page.click("#restore-hud");
  assert.equal(await page.isVisible("#hud-body"),true);
  const results = await page.evaluate(() => {
    const {ominoState: actor, updateOmino, ceilingHeightAt, collision, groundHeightAt, deckAt, setDeckLevel, data} = window.walkTest;
    const manifest = data();
    const [x,,z] = manifest.bridge_spine_gltf.start;
    const [dx,,dz] = manifest.spawns.omino.heading;
    const xy = (u,s) => [x-dz*u+dx*s, z+dx*u+dz*s];
    const paths = {
      scoperto: [[28,-4.5],[17,-2.3],[9.5,-4.6],[5,-9],[0,2],[0,105]],
      coperto: [[28,-4.5],[25.7,-3.9],[17,1.1],[12.5,2.4],[7,8],[6.4,15],[6.4,52],[0,54],[0,104]],
      lobby3B: [[0,109.2],[11.5,109.2]],
      court29: [[65,768],[-58,768]],
      court32: [[60,841],[-55,841]],
      alley: [[32,730],[32,848]],
      court1B: [[32.3,69],[32.3,73.1],[32.8,77.7],[33.4,87.6]],
      // Regression routes along OSM ways 31321562, 340920776, 1159179710 and 1159179717.
      vermicelli: [[-46.4,1298.5],[-26.8,1294.2],[-16.3,1293.2],[-8,1284.8],[.4,1276.5]],
      polifunzionale: [[314.1,-128.3],[286.5,-62.2],[273.7,-56.6]],
      arcade: [[94.6,-305.1],[59.2,-331.4]],
      curved: [[59.2,-331.4],[72.4,-358.7],[76,-358.9],[82,-357.5],[91,-352],
               [95.9,-345.5],[99.9,-339.2],[101.9,-333.1],[102.5,-325.7],
               [101.8,-319.1],[98.8,-312.6],[94.6,-305.1]],
    };
    const stats = {};
    for (const [name, [start,...points]] of Object.entries(paths)) {
      const [a,b] = xy(...start);
      const startCeil = name === "lobby3B" ? 31 : ["vermicelli", "polifunzionale", "arcade", "curved"].includes(name) ? 32.0 : 28.8;
      const floor = groundHeightAt(a,b,startCeil);
      if (floor == null) throw Error(name+" missing starting surface");
      actor.pos.set(a,floor,b);
      actor.vel.set(0,0,0);
      actor.velY = 0;
      actor.grounded = true;
      let step = 0;
      for (const point of points) {
        const [tx,tz] = xy(...point);
        actor.targetWalk = {x:tx,z:tz};
        for (let frame=0; frame<2400 && actor.targetWalk; frame++) {
          const prev = actor.pos.y;
          updateOmino(1/60);
          step = Math.max(step,Math.abs(actor.pos.y-prev));
        }
        if (actor.targetWalk || !Number.isFinite(actor.pos.y)) throw Error(name+" blocked at "+point+" pos="+actor.pos.toArray()+" ceiling="+ceilingHeightAt(actor.pos.x,actor.pos.y,actor.pos.z));
      }
      if (name === "lobby3B" && actor.pos.y < 29.5) throw Error("Fell off the 3B catwalk");
      stats[name] = {step, height:actor.pos.y};
      if (name === "scoperto" || name === "coperto") {
        const level = name === "scoperto" ? "upper" : "lower";
        const deck = deckAt(actor.pos);
        if (!deck || Math.abs(actor.pos.y-deck[level]) > .2) throw Error(name+" wrong deck");
        const other = level === "upper" ? "lower" : "upper";
        setDeckLevel(other);
        if (Math.abs(actor.pos.y-deck[other]) > .2) throw Error("deck switch failed");
      }
    }
    // Approach the plaza below its floor and a covered-deck guardrail in
    // small steps. A floor-only ray test would let the capsule pass through.
    function cross(from, to, station, y) {
      const [x0,z0] = xy(from,station);
      const test = actor.pos.clone().set(x0,y,z0);
      const sign = Math.sign(to-from);
      for (let i=0;i<Math.abs(to-from)*20;i++) {
        test.x -= dz*sign*.05;
        test.z += dx*sign*.05;
        collision.pushOut(test,.36);
      }
      return (test.x-x)*-dz+(test.z-z)*dx;
    }
    const edge = cross(17,10,-16,25.2);
    const [ax,az] = xy(0,105);
    const level = deckAt({x:ax,z:az}).lower;
    const rail = cross(0,9,105,level+.06);
    if (edge < 15 || rail > 7 || rail < 1) throw Error("Barrier penetration "+[edge,rail]);
    const {keys,look} = window.walkTest;
    const yaw = actor.targetCamYaw;
    look(250,0,.0016);
    if (Math.abs(actor.targetCamYaw-yaw+.4)>1e-6) throw Error("Lost mouse delta");
    actor.pos.set(ax,level+.06,az);
    actor.camYaw=actor.targetCamYaw=Math.atan2(-dx,-dz);
    actor.vel.set(0,0,0);
    keys.add("KeyW");
    for (const [speed,min,max] of [["walk",6.8,8.2],["run",17.5,20.2]]) {
      const start=actor.pos.clone();
      for (let i=0;i<60;i++) updateOmino(1/60);
      const distance=Math.hypot(actor.pos.x-start.x,actor.pos.z-start.z);
      if (distance<min || distance>max) throw Error(speed+" distance "+distance);
      keys.add("ShiftLeft");
    }
    keys.clear();
    const fovSlider = document.querySelector("#fov-slider");
    const cam = window.walkTest.camera;
    if (fovSlider && cam) {
      fovSlider.value = "120";
      fovSlider.dispatchEvent(new Event("input"));
      if (!(cam.fov > 80)) throw Error("FOV 120H did not widen vertical FOV: " + cam.fov);
      fovSlider.value = "60";
      fovSlider.dispatchEvent(new Event("input"));
      if (!(cam.fov < 45)) throw Error("FOV 60H did not narrow vertical FOV: " + cam.fov);
      fovSlider.value = "90";
      fovSlider.dispatchEvent(new Event("input"));
    }
    return stats;
  });
  console.table(results);
  for (const [route, result] of Object.entries(results)) assert.ok(result.step < .45, route);
} finally {
  await browser?.close();
  await server.close();
}
