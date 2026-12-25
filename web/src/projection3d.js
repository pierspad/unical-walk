// 3D Google Earth camera projection & progressive multi-view refinement.
// Building ENU convention matches campus_map.json: +X East, +Y North, +Z Up (metres).

const DEFAULT_PARAMS = { dx: 0, dy: 0, dz: 0, dh: 0, ox: 0, oy: 0.02, fovScale: 1.0 };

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

export function cameraBasis(b, pose) {
  const [cx, cy] = buildingCenter(b);
  const baseAsl = b?.lidar?.dtm_m ?? b?.ground_asl_m ?? 210;
  const tz = (pose?.alt_m ?? baseAsl + 4) - baseAsl;
  const hRad = ((pose?.heading_deg ?? 0) * Math.PI) / 180;
  const tRad = ((pose?.tilt_deg ?? 60) * Math.PI) / 180;
  const dist = Math.max(10, Number(pose?.dist_m) || 90);

  // Heading h is the direction the camera looks TOWARD (0 = looking North from South).
  const C = [
    cx - dist * Math.sin(tRad) * Math.sin(hRad),
    cy - dist * Math.sin(tRad) * Math.cos(hRad),
    tz + dist * Math.cos(tRad),
  ];
  const T = [cx, cy, tz];
  const forward = norm([T[0] - C[0], T[1] - C[1], T[2] - C[2]]);
  const worldUp = [0, 0, 1];
  const right = norm(cross(forward, worldUp));
  const up = cross(right, forward);
  return { C, T, forward, right, up };
}

export function projectPoint3D(pt3, b, pose, aspect = 16 / 9, rawParams = DEFAULT_PARAMS) {
  const params = rawParams || DEFAULT_PARAMS;
  const { C, forward, right, up } = cameraBasis(b, pose);
  const P = [pt3[0] + (params.dx || 0), pt3[1] + (params.dy || 0), pt3[2] + (params.dz || 0)];
  const v = [P[0] - C[0], P[1] - C[1], P[2] - C[2]];
  const pz = dot(v, forward);
  if (pz <= 0.5) return null;
  const px = dot(v, right);
  const py = dot(v, up);
  // Google Earth URL specifies 35y vertical FOV
  const tanHalfV = Math.tan((35 * Math.PI) / 360) * (params.fovScale || 1.0);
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
  const baseH = b.height_m || (b.levels || 3) * 3.6;
  const H = Math.max(2, baseH + (params.dh || 0));
  const { C } = cameraBasis(b, pose);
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
  dx: [-20, 20],
  dy: [-20, 20],
  dz: [-12, 12],
  dh: [-15, 25],
  ox: [-0.25, 0.25],
  oy: [-0.25, 0.25],
  fovScale: [0.65, 1.45],
};

const PARAM_STEPS = {
  dx: 2.0,
  dy: 2.0,
  dz: 1.0,
  dh: 1.0,
  ox: 0.03,
  oy: 0.03,
  fovScale: 0.08,
};

export function refineModelFromConfirmed(b, viewsMap, aspect = 16 / 9, initialParams = null) {
  const fp = b?.footprint_m || [];
  const baseH = b?.height_m || (b?.levels || 3) * 3.6;
  const params = { ...DEFAULT_PARAMS, ...(initialParams || {}) };
  const obs = [];
  const dirs = new Set();

  for (const [dir, view] of Object.entries(viewsMap || {})) {
    const pose = view?.pose;
    if (!pose) continue;
    for (const r of view.regions || []) {
      if (!r?.confirmed || !Array.isArray(r.pts)) continue;
      if (r.id === "roof" && r.pts.length === fp.length) {
        dirs.add(dir);
        for (let j = 0; j < fp.length; j++) {
          obs.push({ x: fp[j][0], y: fp[j][1], isTop: true, target: r.pts[j], pose });
        }
      } else if (r.kind === "wall" && r.side != null && r.pts.length === 4) {
        const a = fp[r.side];
        const d = fp[(r.side + 1) % fp.length];
        if (!a || !d) continue;
        dirs.add(dir);
        obs.push({ x: a[0], y: a[1], isTop: false, target: r.pts[0], pose });
        obs.push({ x: d[0], y: d[1], isTop: false, target: r.pts[1], pose });
        obs.push({ x: d[0], y: d[1], isTop: true, target: r.pts[2], pose });
        obs.push({ x: a[0], y: a[1], isTop: true, target: r.pts[3], pose });
      }
    }
  }

  const viewCount = dirs.size;
  if (!obs.length || !viewCount) {
    return { params, rmse: null, viewCount: 0 };
  }

  // Mild regularization keeps under-constrained parameters sane
  const regWeights = {
    dx: 1e-6, dy: 1e-6, dz: 2e-6, dh: 1e-6, ox: 2e-4, oy: 2e-4, fovScale: 2e-4,
  };

  function evalError(p) {
    const H = Math.max(2, baseH + p.dh);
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
    return err / obs.length + reg;
  }

  function evalRmse(p) {
    const H = Math.max(2, baseH + p.dh);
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

  const activeKeys = viewCount === 1
    ? ["ox", "oy", "fovScale", "dh"]
    : ["dx", "dy", "dz", "dh", "ox", "oy", "fovScale"];

  let bestLoss = evalError(params);
  for (let sweep = 0; sweep < 35; sweep++) {
    const decay = Math.pow(0.84, sweep);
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

  for (const k of Object.keys(params)) {
    params[k] = Number(params[k].toFixed(4));
  }
  return { params, rmse: Number(evalRmse(params).toFixed(5)), viewCount };
}
