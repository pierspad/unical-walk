import assert from "node:assert/strict";
import {predictBuildingSurfaces, readFrame, regionCorner} from "../src/projection3d.js";
import {archiveView, markMeasured, refreshRegions, refit, transferAreas} from "../src/viewEvidence.js";

const b = {id:"test",lat:39,lon:16,ground_asl_m:210,height_m:8,footprint_m:[[0,0],[20,0],[20,20],[0,20]]};
const truth = {tracks:{t0:{anchor:[0,0],xyz:[1.5,-1,9]}}};
function view(heading, width, height) {
  const pose = {actual:{lat:39,lon:16,alt_m:214,dist_m:90,heading_deg:heading,tilt_deg:60}};
  const regions = predictBuildingSurfaces(b,pose,width/height,truth);
  for (const r of regions) r.pts.forEach((_,j)=>{
    if (regionCorner(r,j,4)==="t0") markMeasured(r,j);
  });
  return {pose, regions, imageSize:[width,height], confirmed:true};
}
const record = {views:{N:view(0,1600,900),E:view(90,900,1200),S:view(180,1200,900)}};
const expected = record.views.S.regions[0].pts[0];
record.views.S.regions = [];
record.views.S.confirmed = false;
refit(b,record);
assert.equal(record.fit.observations,2);
assert.equal(record.fit.corners,1);
const [x,y] = record.views.S.regions[0].pts[0];
assert.ok(Math.hypot(x-expected[0],y-expected[1]) < .0005);
assert.equal(record.views.S.regions[0].confirmed,false);
const snapshot = JSON.stringify(record);
refit(b,record);
assert.equal(JSON.stringify(record),snapshot);
record.views.E.occluded = true;
refit(b,record);
assert.equal(record.fit.corners,0);
assert.equal(record.fit.views,1);
record.views.E = view(2,1200,900);
refit(b,record);
assert.equal(record.fit.corners,0);
record.views.E = view(90,900,1200);
record.views.W = view(270,1600,900);
record.views.W.regions = [record.views.W.regions[0]];
record.views.W.regions[0].pts[0]=[.03,.02];
refit(b,record);
assert.deepEqual(record.model3d.tracks.t0.views,["N","E"]);
const old = structuredClone(record.views.N.regions[0]);
refreshRegions(b,record.views.N,"N",record.model3d);
assert.deepEqual(record.views.N.regions[0],old);

const frame = {schema:"unical-frame-v1",building_id:"test",width:800,height:600,frame_id:"f1",pts_us:123456,
  center:[10,-50,214],right:[1,0,0],forward:[0,1,0],fx:700,fy:700,cx:400,cy:300};
assert.throws(()=>readFrame(frame,b,[600,800]));
assert.throws(()=>readFrame({...frame,right:[0,1,0]},b,[800,600]));
const pose = {frame:readFrame(frame,b,[800,600])};
const wall = predictBuildingSurfaces(b,pose,4/3)[0];
assert.equal(wall.id,"wall_0");
assert.deepEqual(wall.pts[0],[.325, .5+4*700/600/50]);
const source = {side:0,height:8,corners:[[0,1],[1,1],[1,0],[0,0]]};
const target = {...source,corners:[[.1,.9],[.9,.9],[.9,.1],[.1,.1]]};
const views = {
 N:{registration:source,confirmed:true,photo:"local:private",regions:[{id:"area",kind:"custom",confirmed:true,pts:[[.2,.2],[.4,.2],[.3,.4]]}]},
 NE:{registration:target}
};
const copies=transferAreas(views,"NE");
assert.equal(copies.length,1);
assert.ok(Math.abs(copies[0].pts[0][0]-.26)<1e-6);
assert.equal(copies[0].confirmed,false);
views.NE.regions=copies;
assert.equal(transferAreas(views,"NE").length,0);
const rec={views};
archiveView(rec,"N");
assert.equal(rec.revisions[0].view.photo,undefined);
views.N.regions.length=0;
assert.equal(rec.revisions[0].view.regions.length,1);
console.log("Held-out corner, aspect, occlusion, parallax, outlier, pinhole, transfer and history OK");

const draft = structuredClone(record.views.N);
draft.confirmed = false;
draft.regions = [draft.regions[0]];
const roof = draft.regions[0];
roof.pts[0] = [.4321,.5432];
roof.pts[1] = [0,0];
refreshRegions(b,draft,"N",record.model3d);
assert.deepEqual(roof.pts[0],[.4321,.5432]);
assert.notDeepEqual(roof.pts[1],[0,0]);
views.NE.regions=[];
source.generated=true;
assert.deepEqual(transferAreas(views,"NE"),[]);

const {nearestCorner}=await import("../src/imageCorners.js");
const gray=new Uint8Array(27*27);
for(let y=0;y<27;y++)for(let x=17;x<27;x++)gray[y*27+x]=255;
assert.equal(nearestCorner(gray,27,10),null);
gray.fill(0,0,10*27);
const [dx,dy]=nearestCorner(gray,27,10);
assert.ok(Math.hypot(dx-4,dy+3)<2);

const {matchVideoWalls}=await import("../src/viewEvidence.js");
const outline={id:"video_42",kind:"custom",pts:[...wall.pts].reverse(),predicted:true};
const frameView={orbis:{index:42},pose,imageSize:[800,600],regions:[structuredClone(wall),outline]};
const ambiguous=structuredClone(frameView);
ambiguous.regions.push({...wall,id:"wall_duplicate"});
matchVideoWalls(ambiguous);
assert.equal(ambiguous.regions.length,3);
matchVideoWalls(frameView);
assert.equal(frameView.regions.length,1);
assert.deepEqual(frameView.regions[0].pts,wall.pts);
assert.equal(frameView.regions[0].videoOutline,"video_42");
assert.equal(frameView.regions[0].confirmed,false);
