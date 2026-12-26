import {rectify, unrectify} from "./registration.js";
import {predictBuildingSurfaces, refineModelFromConfirmed, viewAspect} from "./projection3d.js";

export function markMeasured(region, index) {
  const old = region.measured ?? (region.confirmed ? region.pts.map((_,i)=>i) : []);
  region.measured = index == null ? region.pts.map((_,i)=>i) : [...new Set([...old,index])];
  region.confirmed = true;
  region.predicted = false;
}

export function refreshRegions(building, view, dir, params) {
  if (!view.pose || view.occluded) return;
  const kept = (view.regions || []).filter(r => r.confirmed || r.kind === "custom" || r.renamed);
  const ids = new Set([...kept.map(r=>r.id), ...(view.hiddenRegions || [])]);
  const suggestions = view.unposed ? [] : predictBuildingSurfaces(building, {...view.pose,dir}, viewAspect(view), params);
  if (!view.confirmed) {
    const byId = new Map(suggestions.map(r=>[r.id,r]));
    for (const r of kept) {
      const next = byId.get(r.id);
      if (!next || next.pts.length !== r.pts.length || (r.confirmed && !r.measured)) continue;
      r.pts = r.pts.map((pt,i)=>r.measured?.includes(i) ? pt : next.pts[i]);
    }
  }
  view.regions = [...kept,...suggestions.filter(r=>!ids.has(r.id))];
  if (view.registration?.generated && view.registration.status !== "checked" &&
      !(view.lines?.length || view.doors?.length || view.windows?.length)) {
    const wall = view.regions.find(r=>r.kind==="wall" && r.side===view.registration.side);
    if (wall) view.registration.corners = wall.pts.map(p=>[...p]);
    else delete view.registration;
  }
}

// Recompute from observations, not the last optimizer state. Removal is reversible.
export function refit(building, record) {
  const fit = refineModelFromConfirmed(building,record.views);
  record.model3d = fit.params;
  record.fit = {views:fit.viewCount, observations:fit.observations || 0, rmse:fit.rmse,
    corners:Object.keys(fit.params.tracks || {}).length};
  for (const [dir,v] of Object.entries(record.views)) {
    if (v?.regions && !v.confirmed) refreshRegions(building, v, dir, record.model3d);
  }
  return fit;
}

// Keep prior geometry linked to its own frame when the same compass slot is reused.
export function archiveView(record,dir) {
  const view = record.views?.[dir];
  if (!view || !(view.confirmed || view.regions?.some(r=>r.confirmed) ||
      view.lines?.length || view.doors?.length || view.windows?.length || view.registration?.status==="checked")) return;
  const {photo, ...geometry} = view;
  (record.revisions ??= []).push({dir, archivedAt:new Date().toISOString(), view:structuredClone(geometry)});
}

// Transfer only coplanar polygons. The user must align the same wall in each
// image; this also works for a video still without camera extrinsics.
export function transferAreas(views, targetDir) {
  const target = views[targetDir];
  const wall = target?.registration;
  const project = unrectify(wall?.corners);
  if (!project || target.occluded || (wall.generated && wall.status!=="checked")) return [];
  const existing = new Set((target.regions || []).map(r=>r.originId || r.id));
  const result = [];
  for (const [dir,view] of Object.entries(views)) {
    const source = view?.registration;
    if (dir===targetDir || !view?.confirmed || view.occluded || !source ||
        (source.generated && source.status!=="checked") || source.side!==wall.side ||
        (source.floor??0)!==(wall.floor??0) || (source.inset??0)!==(wall.inset??0) ||
        Math.abs(source.height-wall.height)>.01) continue;
    const uv = rectify(source.corners);
    if (!uv) continue;
    for (const r of view.regions || []) {
      if (r.kind!=="custom" || !r.confirmed || r.originId || existing.has(r.id) || !r.pts?.length) continue;
      const coords = r.pts.map(uv);
      if (coords.some(p=>!p)) continue;
      const pts = coords.map(project);
      if (pts.some(p=>!p || !p.every(v=>v>=0 && v<=1))) continue;
      existing.add(r.id);
      result.push({id:"copy_"+r.id, kind:"custom", label:r.label, pts,
        sourceDir:dir, originId:r.id, predicted:true, confirmed:false});
    }
  }
  return result;
}
