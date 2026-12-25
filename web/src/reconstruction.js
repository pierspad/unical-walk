import * as T from "three";
import {projectView, surfaceColors, toWorld} from "./registration.js";

function facade(b,view,projection) {
  const group = new T.Group();
  const {side:s,features} = projection;
  const inset=Number(view.registration.inset)||0;
  group.position.set(s.x-s.dy*inset,b.ground_m+(Number(view.registration.floor)||0),-s.y-s.dx*inset);
  group.rotation.y = Math.atan2(s.dy,s.dx);
  group.userData = {building:b.id, side:s.index, status:view.registration.status};
  function box(x,y,z,w,h,d,color,angle=0) {
    const mesh = new T.Mesh(new T.BoxGeometry(w,h,d),new T.MeshStandardMaterial({color}));
    mesh.position.set(x,y,z);
    mesh.rotation.z = angle;
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
    return mesh;
  }
  for (const {kind,start:[x,y],end:[u,v],item} of features) {
    const w=Math.abs(u-x), h=Math.abs(v-y), cx=(x+u)/2, cy=(y+v)/2;
    const length=Math.hypot(w,h), angle=Math.atan2(v-y,u-x);
    if (kind === "volume") {
      const shape = new T.Shape();
      shape.moveTo(x,0); shape.lineTo(u,0); shape.lineTo(u,v); shape.lineTo(x,y); shape.closePath();
      const mesh=new T.Mesh(new T.ExtrudeGeometry(shape,{depth:item.depth,bevelEnabled:false}),
        new T.MeshStandardMaterial({color:0xc2b39e}));
      mesh.castShadow=mesh.receiveShadow=true;
      if (item.label) mesh.name = item.label;
      group.add(mesh);
    } else if (kind === "door") {
      const n = item.type?.startsWith("double") ? 2 : 1;
      const glass = item.type?.endsWith("glass");
      const bottom = Math.min(y,v);
      box(cx,cy,.07,w+.15,h+.12,.18,0x353943);
      for (let i=0;i<n;i++) {
        const center = cx-w/2+w/n*(i+.5);
        const leaf = box(center,cy,.175,w/n-.025,h,.045,glass ? 0x517281 : 0x87523b);
        leaf.name = item.label || item.room || "Ingresso";
        leaf.userData = {room:item.room,label:item.label,panic:item.panic,access:item.access};
        if (item.panic === "yes") box(center,bottom+1,.235,w/n*.85,.07,.07,0xd54732);
        else if (item.panic === "no") box(center+(i ? -1 : 1)*w/n*.32,bottom+1,.23,.04,.28,.05,0xd2d4d7);
      }
    } else if (kind === "window") {
      const frame = box(cx,cy,.055,w+.10,h+.10,.13,0x2c3440);
      const pane = box(cx,cy,.105,Math.max(.1,w-.08),Math.max(.1,h-.08),.04,0x5b84a1);
      if (item.label) frame.name = pane.name = item.label;
      pane.userData = {label:item.label || "Finestra"};
    } else if (kind === "stair" || kind === "ramp") {
      const depth = Math.max(.6, Math.min(6, Number(item.width)||1.4));
      const color = ({fire:0x7d848a,rubber:0x27282b,tile:0xc2b39e,brick:0xa64e38})[item.finish] || 0xa39e94;
      if (kind === "ramp") {
        const mesh = box(cx,cy-.055,depth/2,length,.11,depth,color,angle);
        mesh.userData.walkable=true;
        if (item.label) mesh.name = item.label;
      } else {
        const count=Math.max(1,Math.min(100,Math.round(item.steps || h/.17)));
        for (let i=0;i<count;i++) {
          const stepMesh = box(x+(u-x)*(i+.5)/count,y+h*(i+1)/count-.05,depth/2,w/count,.1,depth,color);
          stepMesh.userData.walkable=true;
          if (item.label) stepMesh.name = item.label;
        }
        if (item.finish === "fire") {
          box(cx,cy-.12,depth/2,length,.16,depth*.9,0x414750,angle);
          box(cx,cy+1,depth,length,.055,.055,0x454954,angle);
          for (let i=0;i<=count;i+=3) box(x+(u-x)*i/count,y+h*i/count+.5,depth,.05,1,.05,0x454954);
        }
      }
    } else {
      const mesh = box(cx,cy,.065,length,.095,.15,0xcac1ae,angle);
      if (item.label) mesh.name = item.label;
    }
  }
  return group;
}

// Subdivide before sampling so long triangles follow changes in elevation.
function groundPatch(patch,origin,sample) {
  if (!Object.hasOwn(surfaceColors,patch.kind) || patch.points?.length < 3 || patch.points.length>128) return;
  const points=patch.points.map(p=>new T.Vector2(...toWorld(p,origin)));
  if (!points.every(p=>p.length()<2500)) return;
  const extraH = Math.max(0, Math.min(40, Number(patch.height_m) || 0));
  const lift = .025 + extraH;
  const vertices=[];
  function triangle(a,b,c,level) {
    if (level && Math.max(a.distanceTo(b),b.distanceTo(c),c.distanceTo(a))>3) {
      const ab=a.clone().lerp(b,.5), bc=b.clone().lerp(c,.5), ca=c.clone().lerp(a,.5);
      triangle(a,ab,ca,level-1); triangle(ab,b,bc,level-1);
      triangle(bc,c,ca,level-1); triangle(ab,bc,ca,level-1);
      return;
    }
    const heights=[a,b,c].map(p=>sample(p.x,p.y));
    if (heights.every(Number.isFinite)) [a,b,c].forEach((p,i)=>vertices.push(p.x,heights[i]+lift,p.y));
  }
  for (const [i,j,k] of T.ShapeUtils.triangulateShape(points,[])) triangle(points[i],points[j],points[k],5);
  if (!vertices.length) return;

  // Build perimeter curb / vertical side skirt for raised sidewalks & custom shapes
  if (extraH > 0.03) {
    for (let i = 0; i < points.length; i++) {
      const a = points[i];
      const b = points[(i + 1) % points.length];
      const ha = sample(a.x, a.y);
      const hb = sample(b.x, b.y);
      if (!Number.isFinite(ha) || !Number.isFinite(hb)) continue;
      vertices.push(
        a.x, ha, a.y,
        b.x, hb, b.y,
        b.x, hb + lift, b.y,
        a.x, ha, a.y,
        b.x, hb + lift, b.y,
        a.x, ha + lift, a.y
      );
    }
  }

  const geometry=new T.BufferGeometry();
  geometry.setAttribute("position",new T.Float32BufferAttribute(vertices,3));
  geometry.computeVertexNormals();
  const mat = new T.MeshStandardMaterial({
    color: surfaceColors[patch.kind],
    side: T.DoubleSide,
    polygonOffset: true,
    polygonOffsetFactor: -2,
    polygonOffsetUnits: -2,
  });
  const mesh=new T.Mesh(geometry, mat);
  mesh.name=patch.label || patch.kind;
  mesh.receiveShadow=true;
  if (extraH > 0.05) mesh.castShadow = true;
  if (extraH > 0 && extraH <= 0.35) mesh.userData.walkable = true;
  if (patch.label) mesh.userData.label = patch.label;
  return mesh;
}

export function reconstruction(map,annotations,sample,preview=false,dir=null,focus=null) {
  const root=new T.Group();
  root.name="Rilievi";
  for (const b of map.buildings) {
    const best = new Map();
    for (const [direction,view] of Object.entries(annotations.buildings?.[b.id]?.views || {})) {
      if (!preview && view.registration?.status !== "checked") continue;
      const p=projectView(b,view);
      if (!p?.features.length) continue;
      const score=(b.id===focus && direction===dir?100000:0)+(view.registration.status==="checked"?10000:0)+p.features.length;
      const key=[p.side.index,view.registration.floor??0,view.registration.inset??0].join("/");
      const old=best.get(key);
      if (!old || old.score<score) best.set(key,{score,view,p,direction});
    }
    for (const {view,p,direction} of best.values()) {
      const wall=facade(b,view,p);
      wall.userData.direction=direction;
      root.add(wall);
    }
  }
  for (const patch of annotations.surfaces || []) {
    if (!preview && patch.status!=="checked") continue;
    const mesh=groundPatch(patch,map.origin,sample);
    if (mesh) root.add(mesh);
  }
  return root;
}
