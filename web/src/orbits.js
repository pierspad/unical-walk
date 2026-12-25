export const COMPASS = ["N","NE","E","SE","S","SW","W","NW"].map((dir, i) => ({dir, heading: i*45}));

// Direction is the camera's heading, not its position relative to the facade.
export function computePose(b, dir, heading) {
  const height = b.height_m || (b.levels || 3) * 3.6;
  const radius = Math.hypot(b.radius_m || 20, height / 2);
  // Frame the full building with generous margin so the base and adjacent cubes stay readable.
  const dist = Math.ceil(Math.max(85, radius * 1.75 / Math.sin(17.5 * Math.PI / 180)));
  const tilt = 60;
  const baseAsl = b.lidar?.dtm_m ?? b.ground_asl_m ?? 210;
  const alt = Math.round(baseAsl + Math.min(height * 0.35, 6));
  const earth_url = `https://earth.google.com/web/@${b.lat.toFixed(7)},${b.lon.toFixed(7)},${alt}a,${dist}d,35y,${heading}h,${tilt}t,0r`;
  return {dir, lat:b.lat, lon:b.lon, alt_m:alt, dist_m:dist, heading_deg:heading, tilt_deg:tilt, earth_url};
}

export function plan(buildings) {
  return buildings.flatMap(b => COMPASS.map(({dir, heading}) => ({
    id: b.id, name: b.name, ...computePose(b, dir, heading)
  })));
}
