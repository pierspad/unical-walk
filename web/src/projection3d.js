// 3D Google Earth camera projection & progressive multi-view refinement.
// Building ENU convention matches campus_map.json: +X East, +Y North, +Z Up (metres).

const EARTH_R = 6378137.0;
const DEFAULT_PARAMS = { dx: 0, dy: 0, dz: 0, dh: 0, ox: 0, oy: 0.008, fovScale: 1.0 };

export function defaultModelParams() {
  return { ...DEFAULT_PARAMS };
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function cross(a, b) {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
}

function norm(v) {
  const len = Math.hypot(v[0], v[1], v[2]);
  return len > 1e-9 ? [v[0] / len, v[1] / len, v[2] / len] : [0, 0, 0];
}

export function buildingCenter(b) {
  const fp = b?.footprint_m || [];
  if (!fp.length) return [0, 0];
  let sx = 0, sy = 0;
  for (const [x, y] of fp) {
    sx += x;
    sy += y;
  }
  return [sx / fp.length, sy / fp.length];
}

function isCCW(ring) {
  let area = 0;
  for (let i = 0; i < ring.length; i++) {
    const [x1, y1] = ring[i];
    const [x2, y2] = ring[(i + 1) % ring.length];
    area += x1 * y2 - x2 * y1;
  }
  return area >= 0;
}

function hasActualPose(pose) {
  const a = pose?.actual;
  return Boolean(
    a &&
    Number.isFinite(a.lat) &&
    Number.isFinite(a.lon) &&
    Number.isFinite(a.alt_m) &&
    Number.isFinite(a.dist_m) &&
    Number.isFinite(a.heading_deg) &&
    Number.isFinite(a.tilt_deg)
  );
}

export function cameraBasis(b, pose, extraCamDz = 0) {
  const [cx, cy] = buildingCenter(b);
  const baseAsl = b?.lidar?.dtm_m ?? b?.ground_asl_m ?? 210;
  let T, dist, hRad, tRad, fovDeg;

  if (hasActualPose(pose)) {
    const a = pose.actual;
    const cosL = Math.cos(((b?.lat ?? a.lat) * Math.PI) / 180);
    const tx = cx + (((a.lon - (b?.lon ?? a.lon)) * Math.PI) / 180) * EARTH_R * cosL;
    const ty = cy + (((a.lat - (b?.lat ?? a.lat)) * Math.PI) / 180) * EARTH_R;
    const tz = a.alt_m - baseAsl;
    T = [tx, ty, tz];
    dist = Math.max(5, Number(a.dist_m));
    hRad = (a.heading_deg * Math.PI) / 180;
    tRad = (a.tilt_deg * Math.PI) / 180;
    fovDeg = Number.isFinite(a.fov_deg) && a.fov_deg > 5 ? a.fov_deg : 35;
  } else {
    const tz = (pose?.alt_m ?? baseAsl + 4) - baseAsl;
    T = [cx, cy, tz];
    dist = Math.max(10, Number(pose?.dist_m) || 90);
    hRad = ((pose?.heading_deg ?? 0) * Math.PI) / 180;
    tRad = ((pose?.tilt_deg ?? 60) * Math.PI) / 180;
    fovDeg = 35;
  }

  // Heading h is the direction the camera looks TOWARD (0 = looking North from South).
  const C = [
    T[0] - dist * Math.sin(tRad) * Math.sin(hRad),
    T[1] - dist * Math.sin(tRad) * Math.cos(hRad),
    T[2] + dist * Math.cos(tRad) + (extraCamDz || 0),
  ];
  const forward = norm([T[0] - C[0], T[1] - C[1], T[2] - C[2]]);
  const worldUp = [0, 0, 1];
  const right = norm(cross(forward, worldUp));
  const up = cross(right, forward);
  return { C, T, forward, right, up, fovDeg };
}

export function projectPoint3D(pt3, b, pose, aspect = 16 / 9, rawParams = DEFAULT_PARAMS) {
  const params = rawParams || DEFAULT_PARAMS;
  const legacyDz = !hasActualPose(pose) && pose?.dir ? Number(params.viewDz?.[pose.dir]) || 0 : 0;
  const { C, forward, right, up, fovDeg } = cameraBasis(b, pose, legacyDz);
  const P = [pt3[0] + (params.dx || 0), pt3[1] + (params.dy || 0), pt3[2] + (params.dz || 0)];
  const v = [P[0] - C[0], P[1] - C[1], P[2] - C[2]];
  const pz = dot(v, forward);
  if (pz <= 0.5) return null;
  const px = dot(v, right);
  const py = dot(v, up);
  const tanHalfV = Math.tan(((fovDeg || 35) * Math.PI) / 360) * (params.fovScale || 1.0);
  const tanHalfH = tanHalfV * (aspect || 16 / 9);
  const nx = 0.5 + (px / (pz * tanHalfH)) * 0.5 + (params.ox || 0);
  const ny = 0.5 - (py / (pz * tanHalfV)) * 0.5 + (params.oy || 0);
  return [Number(nx.toFixed(4)), Number(ny.toFixed(4))];
}

function anyVisible(pts) {
  return pts.some(([x, y]) => x >= -0.2 && x <= 1.2 && y >= -0.2 && y <= 1.2);
}

export function predictBuildingSurfaces(b, pose, aspect = 16 / 9, rawParams = null) {
  const fp = b?.footprint_m || [];
  if (fp.length < 3 || !pose) return [];
  const params = { ...DEFAULT_PARAMS, ...(rawParams || {}) };

  // Flat ground entities: parkings, plazas, or ultra-low slabs
  if (
    b.entity_type === "parking" ||
    b.entity_type === "plaza" ||
    (b.height_m != null && Number(b.height_m) < 0.8)
  ) {
    const groundPts = fp.map(([x, y]) => projectPoint3D([x, y, 0], b, pose, aspect, params));
    if (groundPts.every(Boolean) && anyVisible(groundPts)) {
      return [
        {
          id: "ground",
          kind: "ground",
          label: b.entity_type === "plaza" ? "Piazza" : "Perimetro parcheggio",
          pts: groundPts,
          confirmed: false,
          predicted: true,
        },
      ];
    }
    return [];
  }

  const baseH = b.height_m || (b.levels || 3) * 3.6;
  const H = Math.max(2, baseH + (params.dh || 0));
  const legacyDz = !hasActualPose(pose) && pose?.dir ? Number(params.viewDz?.[pose.dir]) || 0 : 0;
  const { C } = cameraBasis(b, pose, legacyDz);
  const ccw = isCCW(fp);
  const out = [];

  // 1. Roof polygon (top of footprint at z = H)
  const roofPts = fp.map(([x, y]) => projectPoint3D([x, y, H], b, pose, aspect, params));
  if (roofPts.every(Boolean) && anyVisible(roofPts)) {
    out.push({
      id: "roof",
      kind: "roof",
      label: "Tetto",
      pts: roofPts,
      confirmed: false,
      predicted: true,
    });
  }

  // 2. Front-facing vertical walls
  for (let i = 0; i < fp.length; i++) {
    const a = fp[i];
    const d = fp[(i + 1) % fp.length];
    const ex = d[0] - a[0];
    const ey = d[1] - a[1];
    const len = Math.hypot(ex, ey);
    if (len < 0.5) continue;
    // Outward normal for CCW ring is (ey, -ex); flip if CW
    const nrm = ccw ? [ey / len, -ex / len, 0] : [-ey / len, ex / len, 0];
    const mid = [(a[0] + d[0]) * 0.5 + params.dx, (a[1] + d[1]) * 0.5 + params.dy, H * 0.5 + params.dz];
    const toCam = norm([C[0] - mid[0], C[1] - mid[1], C[2] - mid[2]]);
    if (dot(nrm, toCam) <= 0.08) continue;

    const bl = projectPoint3D([a[0], a[1], 0], b, pose, aspect, params);
    const br = projectPoint3D([d[0], d[1], 0], b, pose, aspect, params);
    const tr = projectPoint3D([d[0], d[1], H], b, pose, aspect, params);
    const tl = projectPoint3D([a[0], a[1], H], b, pose, aspect, params);
    const wallPts = [bl, br, tr, tl];
    if (wallPts.every(Boolean) && anyVisible(wallPts)) {
      out.push({
        id: `wall_${i}`,
        kind: "wall",
        side: i,
        label: `Parete ${i + 1}`,
        pts: wallPts,
        confirmed: false,
        predicted: true,
      });
    }
  }

  return out;
}

const PARAM_BOUNDS = {
  dx: [-5, 5],
  dy: [-5, 5],
  dz: [-4, 4],
  dh: [-12, 20],
  ox: [-0.08, 0.08],
  oy: [-0.08, 0.08],
  fovScale: [0.85, 1.15],
};

const PARAM_STEPS = {
  dx: 0.8,
  dy: 0.8,
  dz: 0.6,
  dh: 1.0,
  ox: 0.015,
  oy: 0.015,
  fovScale: 0.04,
};

export function refineModelFromConfirmed(b, viewsMap, aspect = 16 / 9, initialParams = null) {
  const fp = b?.footprint_m || [];
  const isFlat = b?.entity_type === "parking" || b?.entity_type === "plaza" || (b?.height_m != null && Number(b.height_m) < 0.8);
  const baseH = isFlat ? 0.2 : (b?.height_m || (b?.levels || 3) * 3.6);
  const params = {
    ...DEFAULT_PARAMS,
    ...(initialParams || {}),
    viewDz: { ...(initialParams?.viewDz || {}) },
  };
  const obs = [];
  const dirs = new Set();
  const legacyDirs = new Set();

  for (const [dir, view] of Object.entries(viewsMap || {})) {
    if (!view || view.occluded === true) continue;
    const pose = view?.pose;
    if (!pose) continue;
    const poseWithDir = pose.dir ? pose : { ...pose, dir };
    const isLegacy = !hasActualPose(poseWithDir);
    for (const r of view.regions || []) {
      if (!r?.confirmed || !Array.isArray(r.pts)) continue;
      if (r.id === "roof" && r.pts.length === fp.length) {
        dirs.add(dir);
        if (isLegacy) legacyDirs.add(dir);
        for (let j = 0; j < fp.length; j++) {
          obs.push({ x: fp[j][0], y: fp[j][1], isTop: true, target: r.pts[j], pose: poseWithDir });
        }
      } else if (r.id === "ground" && r.pts.length === fp.length) {
        dirs.add(dir);
        if (isLegacy) legacyDirs.add(dir);
        for (let j = 0; j < fp.length; j++) {
          obs.push({ x: fp[j][0], y: fp[j][1], isTop: false, target: r.pts[j], pose: poseWithDir });
        }
      } else if (r.kind === "wall" && r.side != null && r.pts.length === 4) {
        const a = fp[r.side];
        const d = fp[(r.side + 1) % fp.length];
        if (!a || !d) continue;
        dirs.add(dir);
        if (isLegacy) legacyDirs.add(dir);
        obs.push({ x: a[0], y: a[1], isTop: false, target: r.pts[0], pose: poseWithDir });
        obs.push({ x: d[0], y: d[1], isTop: false, target: r.pts[1], pose: poseWithDir });
        obs.push({ x: d[0], y: d[1], isTop: true, target: r.pts[2], pose: poseWithDir });
        obs.push({ x: a[0], y: a[1], isTop: true, target: r.pts[3], pose: poseWithDir });
      }
    }
  }

  const viewCount = dirs.size;
  if (!obs.length || !viewCount) {
    return { params, rmse: null, viewCount: 0 };
  }

  for (const d of legacyDirs) {
    if (!Number.isFinite(params.viewDz[d])) params.viewDz[d] = 0;
  }

  // Regularization keeps under-constrained shifts sane and prioritizes per-view camera lift for legacy views
  const regWeights = {
    dx: 4e-5, dy: 4e-5, dz: 6e-5, dh: 1e-5, ox: 3e-4, oy: 3e-4, fovScale: 4e-4,
  };

  function evalError(p) {
    const H = isFlat ? 0 : Math.max(2, baseH + p.dh);
    let err = 0;
    for (let i = 0; i < obs.length; i++) {
      const o = obs[i];
      const pr = projectPoint3D([o.x, o.y, o.isTop ? H : 0], b, o.pose, aspect, p);
      if (!pr) return 1e9;
      const dx = pr[0] - o.target[0];
      const dy = pr[1] - o.target[1];
      err += dx * dx + dy * dy;
    }
    let reg = 0;
    for (const k of Object.keys(regWeights)) {
      const d = p[k] - DEFAULT_PARAMS[k];
      reg += regWeights[k] * d * d;
    }
    for (const d of legacyDirs) {
      const vdz = p.viewDz[d] || 0;
      reg += 2e-6 * vdz * vdz;
    }
    return err / obs.length + reg;
  }

  function evalRmse(p) {
    const H = isFlat ? 0 : Math.max(2, baseH + p.dh);
    let err = 0;
    for (let i = 0; i < obs.length; i++) {
      const o = obs[i];
      const pr = projectPoint3D([o.x, o.y, o.isTop ? H : 0], b, o.pose, aspect, p);
      if (!pr) return 1;
      const dx = pr[0] - o.target[0];
      const dy = pr[1] - o.target[1];
      err += dx * dx + dy * dy;
    }
    return Math.sqrt(err / obs.length);
  }

  const activeKeys = isFlat
    ? (viewCount === 1 ? ["ox", "oy", "fovScale"] : ["dx", "dy", "dz", "ox", "oy", "fovScale"])
    : (viewCount === 1 ? ["ox", "oy", "fovScale", "dh"] : ["dx", "dy", "dz", "dh", "ox", "oy", "fovScale"]);

  let bestLoss = evalError(params);
  for (let sweep = 0; sweep < 38; sweep++) {
    const decay = Math.pow(0.84, sweep);
    // Optimize per-view camera lift first for legacy screenshots without pose.actual
    for (const d of legacyDirs) {
      const step = 2.0 * decay;
      for (const sign of [1, -1]) {
        const cur = params.viewDz[d] || 0;
        const candVal = Math.min(22, Math.max(-2, cur + sign * step));
        if (candVal === cur) continue;
        params.viewDz[d] = candVal;
        const loss = evalError(params);
        if (loss < bestLoss) {
          bestLoss = loss;
        } else {
          params.viewDz[d] = cur;
        }
      }
    }
    for (const k of activeKeys) {
      const step = PARAM_STEPS[k] * decay;
      const [lo, hi] = PARAM_BOUNDS[k];
      for (const sign of [1, -1]) {
        const candVal = Math.min(hi, Math.max(lo, params[k] + sign * step));
        if (candVal === params[k]) continue;
        const prev = params[k];
        params[k] = candVal;
        const loss = evalError(params);
        if (loss < bestLoss) {
          bestLoss = loss;
        } else {
          params[k] = prev;
        }
      }
    }
  }

  for (const k of Object.keys(DEFAULT_PARAMS)) {
    params[k] = Number(params[k].toFixed(4));
  }
  const cleanViewDz = {};
  for (const [d, v] of Object.entries(params.viewDz || {})) {
    if (Math.abs(v) >= 0.05) cleanViewDz[d] = Number(v.toFixed(2));
  }
  if (Object.keys(cleanViewDz).length) {
    params.viewDz = cleanViewDz;
  } else {
    delete params.viewDz;
  }
  return { params, rmse: Number(evalRmse(params).toFixed(5)), viewCount };
}
