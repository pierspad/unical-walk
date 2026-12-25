// Planar, four-point registration. Coordinates go from lower left counterclockwise
// in world space (image Y points down). Never infer scale from an Earth URL.
function homographyCoeffs(points) {
  if (!Array.isArray(points) || points.length !== 4 ||
      !points.every(p => p?.length === 2 && p.every(v => Number.isFinite(v) && v >= 0 && v <= 1))) return null;
  for (let i=0; i<4; i++) {
    const [a,b] = points[i], [c,d] = points[(i+1)%4], [e,f] = points[(i+2)%4];
    if ((c-a)*(f-b)-(d-b)*(e-a) >= -0.0001) return null;
  }
  const [[x,y],[u,v],[p,q],[r,s]] = points;
  const det = (u-p)*(s-q)-(r-p)*(v-q);
  if (Math.abs(det) < 1e-9) return null;
  const g = ((x-u+p-r)*(s-q)-(y-v+q-s)*(r-p))/det;
  const h = ((u-p)*(y-v+q-s)-(v-q)*(x-u+p-r))/det;
  return {x,y,u,v,p,q,r,s,g,h};
}

export function rectify(points) {
  const k = homographyCoeffs(points);
  if (!k) return null;
  const {x,y,u,v,r,s,g,h} = k;
  return ([X,Y]) => {
    const a=u-x+g*(u-X), b=r-x+h*(r-X), c=v-y+g*(v-Y), d=s-y+h*(s-Y);
    const D=a*d-b*c;
    const result = [((X-x)*d-(Y-y)*b)/D, ((Y-y)*a-(X-x)*c)/D];
    if (!result.every(n => Number.isFinite(n) && n >= -.025 && n <= 1.025)) return null;
    return result.map(n => Math.min(1,Math.max(0,n)));
  };
}

// Inverse mapping: normalized wall coords [0..1, 0..1] -> image coords [0..1, 0..1].
export function unrectify(points) {
  const k = homographyCoeffs(points);
  if (!k) return null;
  const {x,y,u,v,r,s,g,h} = k;
  return ([sU, sV]) => {
    const w = 1 + g * sU + h * sV;
    if (!Number.isFinite(w) || Math.abs(w) < 1e-6) return null;
    return [
      (x + (u - x + g * u) * sU + (r - x + h * r) * sV) / w,
      (y + (v - y + g * v) * sU + (s - y + h * s) * sV) / w,
    ];
  };
}

export function sides(building) {
  const ring = building?.footprint_m || [];
  return ring.map(([x,y],index) => {
    const [x2,y2] = ring[(index+1)%ring.length];
    const width = Math.hypot(x2-x,y2-y);
    return {index,x,y,width,dx:(x2-x)/width,dy:(y2-y)/width};
  }).filter(s => s.width > .5);
}

export function suggestedSide(building, heading) {
  const angle = heading * Math.PI/180;
  const score = s => (s.dx*Math.cos(angle)-s.dy*Math.sin(angle))*Math.min(1,s.width/4);
  return sides(building).sort((a,b)=>score(b)-score(a))[0];
}

export function projectView(building, view) {
  const reg = view.registration;
  const project = rectify(reg?.corners);
  const side = sides(building).find(s => s.index === reg?.side);
  if (!project || !side || !(reg.height > 0 && reg.height <= 150)) return null;
  if (!(Math.abs(reg.floor??0)<=100 && (reg.inset??0)>=0 && (reg.inset??0)<=100)) return null;
  const features = [];
  let rejected = 0;
  const entries = [
    ...(view.lines || []).map(item => ({item, kind: item.kind})),
    ...(view.doors || []).map(item => ({item, kind: "door"})),
    ...(view.windows || []).map(item => ({item, kind: "window"})),
  ];
  for (const {item, kind} of entries) {
    const isRect = kind === "door" || kind === "window";
    let start, end;
    if (isRect && Array.isArray(item.quad) && item.quad.length === 4) {
      const pts = item.quad.map(project);
      if (!pts.every(Boolean)) { rejected++; continue; }
      const uMin = Math.min(...pts.map(p => p[0]));
      const uMax = Math.max(...pts.map(p => p[0]));
      const vMin = Math.min(...pts.map(p => p[1]));
      const vMax = Math.max(...pts.map(p => p[1]));
      start = [uMin * side.width, vMin * reg.height];
      end = [uMax * side.width, vMax * reg.height];
    } else {
      const a = project(isRect ? [item.x0,item.y1] : item.p0);
      const b = project(isRect ? [item.x1,item.y0] : item.p1);
      if (!a || !b) { rejected++; continue; }
      start = [a[0]*side.width,a[1]*reg.height];
      end = [b[0]*side.width,b[1]*reg.height];
    }
    const w = Math.abs(start[0]-end[0]), h = Math.abs(start[1]-end[1]);
    if ((kind==="volume" && (w<.1 || !(item.depth>=.1 && item.depth<=25) || Math.min(start[1],end[1])<.1)) ||
        Math.hypot(w,h)<.04 ||
        (kind==="door" && (w<.35 || w>6 || h<1 || h>5)) ||
        (kind==="window" && (w<.25 || w>20 || h<.25 || h>12)) ||
        (["stair","ramp"].includes(kind) && (w<.25 || end[1]<=start[1]))) {
      rejected++; continue;
    }
    features.push({kind,start,end,item});
  }
  return {side,features,rejected};
}

export const surfaceColors = {
  grass:"#719b49",
  asphalt:"#454956",
  parking:"#3d4654",
  sidewalk:"#ce9a83",
  paving:"#c3b9a2",
  walkway:"#d99252",
  structure:"#9ca8b8",
};
export function toWorld([lon,lat],origin) {
  const unit = Math.PI*6378137/180;
  return [(lon-origin.lon)*unit*Math.cos(origin.lat*Math.PI/180), -(lat-origin.lat)*unit];
}
