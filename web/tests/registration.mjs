import assert from "node:assert/strict";
import {rectify,unrectify,projectView,suggestedSide} from "../src/registration.js";
import {predictBuildingSurfaces,refineModelFromConfirmed} from "../src/projection3d.js";
import {computePose} from "../src/orbits.js";
import {reconstruction} from "../src/reconstruction.js";
import {Box3} from "three";

const oblique=[[.2,.9],[.7,.8],[.9,.2],[.1,.1]];
assert.deepEqual(oblique.map(rectify(oblique)).map(p=>p.map(Math.round)),[[0,0],[1,0],[1,1],[0,1]]);
const inv = unrectify(oblique);
const roundTrip = [[0,0],[1,0],[1,1],[0,1]].map(inv);
for (let i=0;i<4;i++) {
  assert.ok(Math.abs(roundTrip[i][0]-oblique[i][0])<1e-6);
  assert.ok(Math.abs(roundTrip[i][1]-oblique[i][1])<1e-6);
}
assert.equal(rectify(oblique.slice().reverse()),null);
assert.equal(rectify([[0,0],[0,0],[1,1],[1,0]]),null);
const b={id:"test",ground_m:10,footprint_m:[[0,0],[10,0],[10,5],[0,5]]};
assert.equal(suggestedSide(b,0).index,0);
const view={registration:{corners:[[0,1],[1,1],[1,0],[0,0]],side:0,height:5,status:"draft"},
  lines:[{kind:"volume",p0:[.1,.4],p1:[.4,.4],depth:2},
    {kind:"stair",p0:[.4,1],p1:[.6,.8],steps:6,finish:"fire"},
    {kind:"ramp",p0:[.7,1],p1:[.95,.96]}],
  doors:[{x0:.25,x1:.45,y0:.58,y1:1,type:"double-glass",panic:"yes",room:"A1"}],
  windows:[{x0:.5,x1:.65,y0:.2,y1:.45,label:"Finestra 1P"},
    {quad:[[.7,.42],[.86,.40],[.85,.18],[.71,.20]],label:"Finestra Quad"}]};
assert.equal(projectView(b,view).features.length,6);
const map={buildings:[b],origin:{lat:39,lon:16}};
const ann={buildings:{test:{views:{N:view}}},surfaces:[{kind:"sidewalk",label:"Marciapiede",height_m:.15,status:"draft",points:[[16,39],[16.0001,39],[16,39.0001]]}]};
assert.equal(reconstruction(map,ann,()=>10).children.length,0);
const preview=reconstruction(map,ann,()=>10,true);
assert.equal(preview.children.length,2);
const wall=preview.children[0];
assert.equal(wall.children.filter(o=>o.userData.walkable).length,7);
assert.equal(wall.children.filter(o=>o.name==="A1").length,2);
assert.equal(wall.children.filter(o=>o.name==="Finestra 1P").length,2);
const sidewalk = preview.children[1];
assert.equal(sidewalk.name, "Marciapiede");
assert.equal(sidewalk.userData.walkable, true);
wall.updateMatrixWorld(true);
const bounds=new Box3().setFromObject(wall.children[0]);
assert.deepEqual(bounds.min.toArray(),[1,10,0]);
assert.deepEqual(bounds.max.toArray(),[4,13,2]);
view.registration.status="checked";
assert.equal(reconstruction(map,ann,()=>10).children.length,1);

// 3D projection & progressive multi-view solver test
const cube = {
  id: "cube30a",
  ground_asl_m: 210,
  height_m: 8,
  footprint_m: [[0, 0], [20, 0], [20, 20], [0, 20]],
};
const poseN = { lat: 39.36, lon: 16.22, alt_m: 214, dist_m: 90, heading_deg: 0, tilt_deg: 60 };
const poseE = { lat: 39.36, lon: 16.22, alt_m: 214, dist_m: 90, heading_deg: 90, tilt_deg: 60 };
const predN = predictBuildingSurfaces(cube, poseN, 16 / 9);
assert.ok(predN.some((r) => r.id === "roof" && r.label === "Tetto"));
assert.ok(predN.some((r) => r.kind === "wall"));
const trueShift = { dx: 1.5, dy: -1.0, dz: 0.4, dh: 1.2, ox: 0.03, oy: -0.02, fovScale: 1.05 };
const views = {
  N: { pose: poseN, regions: predictBuildingSurfaces(cube, poseN, 16 / 9, trueShift).map((r) => ({ ...r, confirmed: true })) },
  E: { pose: poseE, regions: predictBuildingSurfaces(cube, poseE, 16 / 9, trueShift).map((r) => ({ ...r, confirmed: true })) },
};
const fit = refineModelFromConfirmed(cube, views, 16 / 9);
assert.equal(fit.viewCount, 2);
assert.ok(fit.rmse < 0.006, `Expected RMSE < 0.006, got ${fit.rmse}`);

// Actual Earth camera URL pose projection test (lifts camera by +6 m -> shifts projected points down in Y)
const liftedPose = {
  ...poseN,
  actual: { lat: poseN.lat, lon: poseN.lon, alt_m: poseN.alt_m + 6, dist_m: poseN.dist_m, fov_deg: 35, heading_deg: 0, tilt_deg: 60 },
};
const predNom = predictBuildingSurfaces(cube, poseN, 16 / 9).find((r) => r.id === "roof");
const predLift = predictBuildingSurfaces(cube, liftedPose, 16 / 9).find((r) => r.id === "roof");
assert.ok(predLift.pts[0][1] > predNom.pts[0][1] + 0.02, "Expected camera lift to shift roof downward");

// Flat parking ground region test
const parking = {
  id: "park_test",
  name: "Parcheggio Test",
  entity_type: "parking",
  lat: 39.36,
  lon: 16.22,
  ground_asl_m: 210,
  height_m: 0.2,
  radius_m: 25,
  footprint_m: [[0, 0], [30, 0], [30, 20], [0, 20]],
};
const parkPose = computePose(parking, "N", 0);
assert.equal(parkPose.tilt_deg, 22);
const parkPred = predictBuildingSurfaces(parking, parkPose, 16 / 9);
assert.equal(parkPred.length, 1);
assert.equal(parkPred[0].id, "ground");
assert.equal(parkPred[0].kind, "ground");

// Occlusion-aware framing test: tall 30B west of 30A must steepen tilt when looking E
const b30a = {
  id: "30A",
  name: "30A",
  lat: 39.363206,
  lon: 16.226459,
  ground_m: 19.2,
  ground_asl_m: 212.3,
  height_m: 7.5,
  radius_m: 14.9,
  footprint_m: [[30.16, 100.35], [50.57, 102.01], [48.82, 123.66], [28.41, 122.02]],
};
const b30b = {
  id: "30B",
  name: "30B",
  lat: 39.363128,
  lon: 16.226121,
  ground_m: 18.1,
  ground_asl_m: 211.1,
  height_m: 23.0,
  radius_m: 19.3,
  footprint_m: [[22.6, 90.66], [22.03, 95.68], [23.3, 95.81], [20.86, 117.6], [19.11, 117.41], [18.73, 120.73], [0.48, 118.77], [0.93, 114.69], [0.64, 114.66], [2.97, 94.26], [3.55, 94.32], [3.85, 91.6], [3.28, 91.54], [3.62, 88.54]],
};
const occPoseE = computePose(b30a, "E", 90, { buildings: [b30a, b30b] });
assert.ok(occPoseE.tilt_deg < 60, `Expected tilt < 60° to clear 30B, got ${occPoseE.tilt_deg}°`);
assert.equal(occPoseE.occluded_by, "30B");

console.log("Facade registration, geometry, windows, raised sidewalks, 3D prediction solver and confidence OK");
