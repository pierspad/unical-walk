export const COMPASS = ["N","NE","E","SE","S","SW","W","NW"].map((dir, i) => ({dir, heading: i*45}));

function segIntersectT(ax, ay, bx, by, cx, cy, dx, dy) {
  const rx = bx - ax, ry = by - ay;
  const sx = dx - cx, sy = dy - cy;
  const denom = rx * sy - ry * sx;
  if (Math.abs(denom) < 1e-9) return null;
  const qpx = cx - ax, qpy = cy - ay;
  const t = (qpx * sy - qpy * sx) / denom;
  const u = (qpx * ry - qpy * rx) / denom;
  if (t > 0.04 && t < 0.99 && u >= 0 && u <= 1) return t;
  return null;
}

function pointInPoly(px, py, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1];
    const xj = poly[j][0], yj = poly[j][1];
    if ((yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi + 1e-12) + xi) {
      inside = !inside;
    }
  }
  return inside;
}

function findOccluder(b, cx, cy, targetZ, camX, camY, camZ, buildings) {
  const g0 = b.ground_m ?? 0;
  let best = null;
  let bestT = Infinity;

  for (const other of buildings) {
    if (!other || other.id === b.id || !Array.isArray(other.footprint_m) || other.footprint_m.length < 3) continue;
    const oh = Number(other.height_m || 0);
    if (oh <= 2) continue;
    const oTop = (other.ground_m ?? g0) + oh + 1.5;
    if (oTop <= Math.min(targetZ, camZ) - 0.1) continue;

    // Quick bounding-circle reject against camera ray segment
    const fp = other.footprint_m;
    let ox = 0, oy = 0;
    for (const [px, py] of fp) { ox += px; oy += py; }
    ox /= fp.length; oy /= fp.length;
    const orad = (other.radius_m || 22) + 2;
    const segDx = camX - cx, segDy = camY - cy;
    const segLen2 = segDx * segDx + segDy * segDy;
    const proj = segLen2 > 1e-6 ? Math.max(0, Math.min(1, ((ox - cx) * segDx + (oy - cy) * segDy) / segLen2)) : 0;
    const dist2 = Math.hypot(cx + proj * segDx - ox, cy + proj * segDy - oy);
    if (dist2 > orad) continue;

    // Check if camera itself is inside this taller building
    if (pointInPoly(camX, camY, fp) && camZ < oTop) {
      return { name: other.name || other.id, t: 0.99 };
    }

    for (let i = 0; i < fp.length; i++) {
      const a = fp[i];
      const d = fp[(i + 1) % fp.length];
      const t = segIntersectT(cx, cy, camX, camY, a[0], a[1], d[0], d[1]);
      if (t !== null && t < bestT) {
        const rayZ = targetZ + t * (camZ - targetZ);
        if (rayZ < oTop) {
          bestT = t;
          best = { name: other.name || other.id, t };
        }
      }
    }
  }
  return best;
}

// Direction is the camera's heading, not its position relative to the facade.
export function computePose(b, dir, heading, options = {}) {
  const entityType = b.entity_type || "building";
  const isFlat = entityType === "parking" || entityType === "plaza";
  const isVenue = entityType === "venue";
  const height = isFlat ? 0.2 : (b.height_m || (b.levels || 3) * 3.6);
  const radius = isFlat ? (b.radius_m || 25) : Math.hypot(b.radius_m || 20, height / 2);

  let defaultTilt = 60;
  let defaultDist;
  if (isFlat) {
    defaultTilt = 22;
    defaultDist = Math.ceil(Math.max(65, radius * 1.45 / Math.sin(17.5 * Math.PI / 180)));
  } else if (isVenue) {
    defaultTilt = 52;
    defaultDist = 65;
  } else {
    defaultTilt = 60;
    defaultDist = Math.ceil(Math.max(85, radius * 1.75 / Math.sin(17.5 * Math.PI / 180)));
  }

  const explicitDist = Number(options?.dist_m);
  const dist = Number.isFinite(explicitDist) && explicitDist >= 20 ? Math.round(explicitDist) : defaultDist;

  const explicitTilt = options?.tilt_deg !== null && options?.tilt_deg !== undefined && options?.tilt_deg !== ""
    ? Number(options.tilt_deg)
    : NaN;

  let tilt = defaultTilt;
  let adjusted_from = null;
  let occluded_by = null;

  if (Number.isFinite(explicitTilt) && explicitTilt >= 0 && explicitTilt <= 85) {
    tilt = Math.round(explicitTilt);
  } else if (
    !isFlat &&
    Array.isArray(options?.buildings) &&
    Array.isArray(b.footprint_m) &&
    b.footprint_m.length >= 3
  ) {
    let cx = 0, cy = 0;
    for (const [px, py] of b.footprint_m) { cx += px; cy += py; }
    cx /= b.footprint_m.length;
    cy /= b.footprint_m.length;
    const g0 = b.ground_m ?? 0;
    const targetZ = g0 + height * 0.45;
    const hRad = (heading * Math.PI) / 180;
    const candidates = [defaultTilt, 46, 34, 24];
    let firstBlocker = null;

    for (const candTilt of candidates) {
      const tRad = (candTilt * Math.PI) / 180;
      const camX = cx - dist * Math.sin(tRad) * Math.sin(hRad);
      const camY = cy - dist * Math.sin(tRad) * Math.cos(hRad);
      const camZ = targetZ + dist * Math.cos(tRad);
      const occ = findOccluder(b, cx, cy, targetZ, camX, camY, camZ, options.buildings);
      if (!occ) {
        tilt = candTilt;
        if (candTilt !== defaultTilt) {
          adjusted_from = defaultTilt;
          occluded_by = firstBlocker;
        }
        break;
      }
      if (!firstBlocker) firstBlocker = occ.name;
      tilt = candTilt;
      if (candTilt !== defaultTilt) {
        adjusted_from = defaultTilt;
        occluded_by = firstBlocker;
      }
    }
  }

  const baseAsl = b.lidar?.dtm_m ?? b.ground_asl_m ?? 210;
  const alt = Math.round(baseAsl + (isFlat ? 0 : Math.min(height * 0.35, 6)));
  const earth_url = `https://earth.google.com/web/@${b.lat.toFixed(7)},${b.lon.toFixed(7)},${alt}a,${dist}d,35y,${heading}h,${tilt}t,0r`;
  return {
    dir,
    lat: b.lat,
    lon: b.lon,
    alt_m: alt,
    dist_m: dist,
    heading_deg: heading,
    tilt_deg: tilt,
    earth_url,
    ...(adjusted_from != null ? { adjusted_from, occluded_by } : {}),
  };
}

export function plan(buildings, options = {}) {
  return buildings.flatMap(b => COMPASS.map(({dir, heading}) => ({
    id: b.id, name: b.name, ...computePose(b, dir, heading, options)
  })));
}
