#!/usr/bin/env python3
"""Project raw OSM + Terrarium DEM into clean, language-agnostic local ENU JSON.

Local coordinate frame (Blender Z-up):
  +X = East (metres)
  +Y = North (metres)
  +Z = Elevation above reference height (metres)

Because data/processed/ is plain JSON, a future Rust/C++ ETL can drop in for
huge Cosenza-scale regions without touching Blender or Three.js.
"""
from __future__ import annotations

import base64
import json
import gzip
import math
import pathlib
import re
from collections import Counter

import numpy as np
from terrain_mesh import sample
from PIL import Image
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import polygonize, unary_union
from shapely.validation import make_valid

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "project.json"
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "processed"

EARTH_R = 6378137.0


class LocalProjection:
    def __init__(self, origin_lat: float, origin_lon: float):
        self.lat0 = origin_lat
        self.lon0 = origin_lon
        self.cos_lat0 = math.cos(math.radians(origin_lat))

    def to_xy(self, lat: float, lon: float) -> tuple[float, float]:
        x = math.radians(lon - self.lon0) * EARTH_R * self.cos_lat0
        y = math.radians(lat - self.lat0) * EARTH_R
        return x, y

    def to_latlon(self, x: float, y: float) -> tuple[float, float]:
        lat = self.lat0 + math.degrees(y / EARTH_R)
        lon = self.lon0 + math.degrees(x / (EARTH_R * self.cos_lat0))
        return lat, lon


class TerrariumDEM:
    """Decode Mapzen/AWS Terrarium RGB PNG tiles into metres: (R*256 + G + B/256) - 32768."""

    def __init__(self, index_path: pathlib.Path):
        meta = json.loads(index_path.read_text(encoding="utf-8"))
        self.zoom = meta["zoom"]
        self.x_min = meta["x_min"]
        self.y_min = meta["y_min"]
        nx = meta["x_max"] - meta["x_min"] + 1
        ny = meta["y_max"] - meta["y_min"] + 1
        self.tile_size = 256
        mosaic = np.zeros((ny * self.tile_size, nx * self.tile_size), dtype=np.float64)
        for t in meta["tiles"]:
            img = np.asarray(Image.open(ROOT / t["file"]).convert("RGB"), dtype=np.float64)
            elev = (img[:, :, 0] * 256.0 + img[:, :, 1] + img[:, :, 2] / 256.0) - 32768.0
            ox = (t["x"] - self.x_min) * self.tile_size
            oy = (t["y"] - self.y_min) * self.tile_size
            mosaic[oy : oy + self.tile_size, ox : ox + self.tile_size] = elev
        self.mosaic = mosaic
        self.h, self.w = mosaic.shape

    def sample(self, lat: float, lon: float) -> float:
        n = 2.0 ** self.zoom
        lat_rad = math.radians(lat)
        tx = (lon + 180.0) / 360.0 * n
        ty = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
        px = (tx - self.x_min) * self.tile_size - 0.5
        py = (ty - self.y_min) * self.tile_size - 0.5
        px = max(0.0, min(self.w - 1.001, px))
        py = max(0.0, min(self.h - 1.001, py))
        x0, y0 = int(px), int(py)
        fx, fy = px - x0, py - y0
        v00 = self.mosaic[y0, x0]
        v10 = self.mosaic[y0, x0 + 1]
        v01 = self.mosaic[y0 + 1, x0]
        v11 = self.mosaic[y0 + 1, x0 + 1]
        return float(
            (v00 * (1 - fx) + v10 * fx) * (1 - fy)
            + (v01 * (1 - fx) + v11 * fx) * fy
        )


def gaussian_smooth_2d(arr: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0:
        return arr
    radius = max(1, int(math.ceil(sigma * 3)))
    xs = np.arange(-radius, radius + 1, dtype=np.float64)
    kernel = np.exp(-0.5 * (xs / sigma) ** 2)
    kernel /= kernel.sum()
    tmp = np.apply_along_axis(lambda m: np.convolve(np.pad(m, radius, mode="edge"), kernel, mode="valid"), 1, arr)
    out = np.apply_along_axis(lambda m: np.convolve(np.pad(m, radius, mode="edge"), kernel, mode="valid"), 0, tmp)
    return out


def parse_float(val: str | None, default: float | None = None) -> float | None:
    if val is None:
        return default
    m = re.search(r"-?\d+(?:\.\d+)?", str(val).replace(",", "."))
    return float(m.group(0)) if m else default


def clean_polygon(geom) -> Polygon | None:
    if geom.is_empty:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    if isinstance(geom, Polygon):
        poly = geom
    elif isinstance(geom, MultiPolygon):
        poly = max(geom.geoms, key=lambda g: g.area)
    else:
        polys = [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]
        if not polys:
            return None
        poly = max(polys, key=lambda g: g.area)
    if poly.area < 4.0:
        return None
    # Remove tiny duplicate vertices for cleaner Blender bmesh topology
    poly = poly.simplify(0.25, preserve_topology=True)
    if not isinstance(poly, Polygon) or poly.area < 4.0:
        return None
    return poly


def is_cubo_candidate(tags: dict, poly: Polygon, dist_to_bridge: float) -> bool:
    name = (tags.get("name") or "").lower()
    ref = (tags.get("ref") or "").lower()
    if "cubo" in name or re.match(r"^\d{1,2}[a-d]$", ref.strip()):
        return True
    if "cubo" in (tags.get("description") or "").lower():
        return True
    # Heuristic for unlabelled university cubes directly flanking Ponte Pietro Bucci
    if dist_to_bridge < 55.0 and tags.get("building") in ("university", "yes", "college", "school", "public", "commercial"):
        mrr = poly.minimum_rotated_rectangle
        coords = list(mrr.exterior.coords)
        d1 = math.dist(coords[0], coords[1])
        d2 = math.dist(coords[1], coords[2])
        if min(d1, d2) >= 14.0 and max(d1, d2) <= 55.0:
            ratio = max(d1, d2) / max(1e-3, min(d1, d2))
            if ratio < 2.2 and 250.0 <= poly.area <= 2800.0:
                return True
    return False


def is_landmark_candidate(tags: dict, poly: Polygon) -> str | None:
    name = (tags.get("name") or "").lower()
    if "aula magna" in name:
        return "aula_magna"
    if "mensa" in name:
        return "mensa"
    if "biblioteca" in name:
        return "biblioteca"
    if "teatro" in name or "tau" in name:
        return "teatro"
    if "centro sanitario" in name:
        return "centro_sanitario"
    if "piazza" in name and poly.area > 500:
        return "piazza"
    return None


def main() -> int:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    proj = LocalProjection(cfg["origin"]["lat"], cfg["origin"]["lon"])
    bbox = cfg["bbox"]

    x_min, y_min = proj.to_xy(bbox["south"], bbox["west"])
    x_max, y_max = proj.to_xy(bbox["north"], bbox["east"])
    # Round bounds to clean grid multiples
    step = float(cfg["elevation"]["grid_step_m"])
    gx0 = math.floor(x_min / step) * step
    gy0 = math.floor(y_min / step) * step
    gx1 = math.ceil(x_max / step) * step
    gy1 = math.ceil(y_max / step) * step
    xs = np.arange(gx0, gx1 + 0.01, step)
    ys = np.arange(gy0, gy1 + 0.01, step)

    print(f"[process] Local metric bounds: X=[{gx0:.1f}, {gx1:.1f}] Y=[{gy0:.1f}, {gy1:.1f}] ({len(xs)}x{len(ys)} grid)")

    raw_z = np.full((len(ys), len(xs)), np.nan)
    measured_centers = None

    # Overlay real MASE 1x1m bare-earth DTM (CC BY 4.0) if available
    lidar_grid_path = ROOT / "data" / "ground_truth" / "lidar_dtm_grid.json.gz"
    use_lidar_dtm = False
    terrain_source = "aws_terrarium"
    chm_arr = None
    chm_meta = None
    if lidar_grid_path.exists():
        lg = json.loads(gzip.decompress(lidar_grid_path.read_bytes()).decode("utf-8"))
        lg_orig = lg.get("origin") or {}
        same_origin = (
            abs(float(lg_orig.get("lat", 999.0)) - float(cfg["origin"]["lat"])) < 1e-5
            and abs(float(lg_orig.get("lon", 999.0)) - float(cfg["origin"]["lon"])) < 1e-5
        )
        dtm_meta = lg.get("dtm") or {}
        same_grid = (
            same_origin
            and dtm_meta.get("nx") == len(xs)
            and dtm_meta.get("ny") == len(ys)
            and abs(float(dtm_meta.get("x_min", 1e9)) - gx0) < 0.05
            and abs(float(dtm_meta.get("y_min", 1e9)) - gy0) < 0.05
            and abs(float(dtm_meta.get("step_m", 0.0)) - step) < 0.01
        )
        if same_grid:
            measured = np.asarray(dtm_meta["values_cm"], dtype=float) / 100
            if measured.shape != raw_z.shape:
                raise ValueError("Invalid DTM grid dimensions")
            covered_cells = np.isfinite(measured).sum()
            total_cells = measured.size
            if covered_cells / total_cells >= 0.80:
                raw_z = measured
                use_lidar_dtm = True
                terrain_source = "lidar_mase_dtm_1m"
                if "centers_cm" in dtm_meta:
                    measured_centers = np.asarray(dtm_meta["centers_cm"], dtype=float) / 100
                print(f"[process] Using MASE 1x1m bare-earth DTM ({covered_cells}/{total_cells} cells, {100.0 * covered_cells / total_cells:.1f}%)")
        if same_origin and lg.get("chm"):
            chm_meta = lg["chm"]
            chm_u8 = np.frombuffer(base64.b64decode(chm_meta["data_b64"]), dtype=np.uint8).reshape(
                (int(chm_meta["ny"]), int(chm_meta["nx"]))
            )
            chm_arr = chm_u8.astype(np.float64) * float(chm_meta.get("scale_m", 0.25))

    if not np.isfinite(raw_z).all():
        dem = TerrariumDEM(RAW_DIR / "elevation_index.json")
        for j, i in np.argwhere(~np.isfinite(raw_z)):
            raw_z[j, i] = dem.sample(*proj.to_latlon(float(xs[i]), float(ys[j])))
        if use_lidar_dtm:
            terrain_source += "_with_terrarium_fallback"

    smooth_sigma = min(0.42, float(cfg["elevation"]["smooth_sigma"])) if use_lidar_dtm else float(cfg["elevation"]["smooth_sigma"])
    smooth_z = gaussian_smooth_2d(raw_z, smooth_sigma)
    # Reference height at campus minimum (so terrain sits cleanly above Z=0 with good floating point precision)
    ref_z = float(cfg["elevation"].get("ref_elevation_m", np.percentile(smooth_z, 5)))
    rel_z = (smooth_z - ref_z) * float(cfg["elevation"]["vertical_exaggeration"])

    # Load ground-truth metric archive if available
    gt_path = ROOT / "data" / "ground_truth" / "unical_measurements.json"
    gt_spec = {}
    if gt_path.exists():
        gt_spec = json.loads(gt_path.read_text(encoding="utf-8")).get("architectural_spec_m", {})
        print(f"[process] Loaded ground-truth spec from {gt_path.relative_to(ROOT)}: {gt_spec}")

    # Load optional derived MASE LiDAR building heights (produced by tools/ingest_lidar.py)
    lidar_path = ROOT / "data" / "ground_truth" / "lidar_heights.json"
    lidar_heights = {}
    if lidar_path.exists():
        lidar_heights = json.loads(lidar_path.read_text(encoding="utf-8")).get("buildings", {})
        print(f"[process] Loaded LiDAR heights for {len(lidar_heights)} buildings from {lidar_path.relative_to(ROOT)}")

    # Load OSM early so we can carve the DEM valley bulge under Ponte Pietro Bucci
    # and grade flat pads for Pensiline & Piazza Ingresso Sud!
    osm = json.loads((RAW_DIR / "osm_unical.json").read_text(encoding="utf-8"))
    nodes: dict[int, tuple[float, float]] = {}
    node_tags: dict[int, dict] = {}
    ways: dict[int, dict] = {}
    rels: list[dict] = []

    for el in osm["elements"]:
        t = el["type"]
        if t == "node":
            nodes[el["id"]] = proj.to_xy(el["lat"], el["lon"])
            if "tags" in el:
                node_tags[el["id"]] = el["tags"]
        elif t == "way":
            ways[el["id"]] = el
        elif t == "relation":
            rels.append(el)

    print(f"[process] Loaded {len(nodes)} nodes, {len(ways)} ways, {len(rels)} relations")

    # 1. Extract Ponte Pietro Bucci centerline (include abbreviated "Ponte P. Bucci" ways!)
    bridge_segments = []
    for wid, w in ways.items():
        tags = w.get("tags", {})
        name = (tags.get("name") or "").lower()
        if ("ponte pietro bucci" in name or "ponte p. bucci" in name) and tags.get("highway"):
            pts = [nodes[n] for n in w["nodes"] if n in nodes]
            if len(pts) >= 2:
                bridge_segments.append((wid, tags, pts))

    bridge_all_pts = [p for _, _, pts in bridge_segments for p in pts]
    if not bridge_all_pts:
        raise RuntimeError("Could not find Ponte Pietro Bucci ways in OSM data!")

    # Fit straight spine via PCA for the real bridge deck axis (south -> north)
    arr = np.array(bridge_all_pts, dtype=np.float64)
    mean_xy = arr.mean(axis=0)
    cov = np.cov((arr - mean_xy).T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    axis = eigvecs[:, int(np.argmax(eigvals))]
    if axis[1] < 0:
        axis = -axis
    right_vec = np.array([axis[1], -axis[0]], dtype=np.float64)
    t_vals = (arr - mean_xy) @ axis
    t_min, t_max = float(t_vals.min()), float(t_vals.max())
    spine_start = mean_xy + axis * t_min
    spine_end = mean_xy + axis * t_max
    spine_line = LineString([tuple(spine_start), tuple(spine_end)])
    bridge_len = float(spine_line.length)

    # --- Terrain Calibration (Carve DEM building-roof bulge + Grade flat pads!) ---
    carve_max = float(gt_spec.get("valley_dem_carve_max_m", 8.8))

    def _c2_smoothstep(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    # A. Carve AWS Terrarium's building-roof bulge along the central campus viaduct valley
    # (Skip when using bare-earth MASE 1x1m LiDAR DTM, which has no roof bulge.)
    if not use_lidar_dtm:
        for j, y in enumerate(ys):
            for i, x in enumerate(xs):
                dxy = np.array([float(x), float(y)]) - spine_start
                s_val = float(np.dot(dxy, axis))
                d_perp = abs(float(np.dot(dxy, right_vec)))
                if d_perp < 105.0 and 35.0 < s_val < bridge_len - 35.0:
                    if d_perp <= 55.0:
                        w_perp = 1.0
                    else:
                        w_perp = math.cos(((d_perp - 55.0) / 50.0) * (math.pi * 0.5)) ** 2
                    if s_val < 110.0:
                        w_s = _c2_smoothstep((s_val - 35.0) / 75.0)
                    elif s_val > bridge_len - 110.0:
                        w_s = _c2_smoothstep((bridge_len - 35.0 - s_val) / 75.0)
                    else:
                        w_s = 1.0
                    rel_z[j, i] -= carve_max * w_perp * w_s

    # Longitudinal stations measured from the southern end of the OSM spine.
    # Interpolate design grades between spot heights, not between DEM rooftops.
    # The upper deck enters at plaza level. Ground falls away on its sides.
    stations = [0, 18, 60, 110, 320, 500, 720, 780, 1100, 1250, bridge_len]
    deck_asl = [220, 220.4, 222.4, 223, 223, 223, 223, 223, 223, 224, 225]
    ground_asl = [219.7, 217.85, 216.75, 211.5, 211, 212, 211, 211, 211, 212, 219]
    xx, yy = np.meshgrid(xs - spine_start[0], ys - spine_start[1])
    station = xx * axis[0] + yy * axis[1]
    across = xx * right_vec[0] + yy * right_vec[1]
    engineered = np.zeros_like(rel_z, dtype=bool)

    def blend_pad(target, distance, margin):
        t = np.clip(distance / margin, 0, 1)
        engineered[:] |= t < 1
        rel_z[:] += (target - ref_z - rel_z) * (1 - t*t*(3 - 2*t))

    # Keep service crossings below the lower deck. Blend to unmodified hillsides.
    half_width = np.interp(station, [110, 180, bridge_len-250, bridge_len-150], [35, 12, 12, 35]) if use_lidar_dtm else 35
    # Preserve the existing crossing approaches and Vermicelli underpass at the ends.
    margin = np.interp(station, [110, 180, bridge_len-250, bridge_len-150], [48, 36, 36, 48]) if use_lidar_dtm else 48
    blend_pad(np.interp(station, stations, ground_asl),
              np.maximum.reduce([abs(across)-half_width, -station-36, station-bridge_len]), margin)
    # The return path runs below the forecourt along the face of the ramp.
    blend_pad(218.72, np.maximum.reduce([5-across, across-26, -station-5, station-4]), 10)
    blend_pad(219.78, np.maximum.reduce([across+5, -across-26, -station-25, station+3]), 8)
    # Terrace outside 1B, two descending flights to the 2B service court.
    terrace = np.interp(station, [43, 73, 78, 88, 104], [217.65,216.9,215.95,214.8,212])
    blend_pad(terrace, np.maximum.reduce([23-across, across-55, 42-station, station-104]), 12)
    # East bus apron and plaza are distinct terraces.
    blend_pad(218.72, np.maximum.reduce([20-across, across-51, -station-34, station-9]), 10)
    # DeMaCS: underpass at 211 m, rising towards the car park to the east.
    court = 211 + np.interp(across, [24, 60, 76, 110], [0, 2, 3.8, 3.8])
    blend_pad(court, np.maximum.reduce([-across-52, across-107, 720-station, station-856]), 38)

    # Add a center only where the two original triangles miss the bare earth.
    # No edge subdivisions, so neighbouring cells always share the same edge.
    rel_z = rel_z.round(2)
    centers = np.full((len(ys)-1, len(xs)-1), np.nan)
    if measured_centers is not None:
        design = engineered[:-1,:-1] | engineered[1:,:-1] | engineered[:-1,1:] | engineered[1:,1:]
        actual = (measured_centers - ref_z) * float(cfg["elevation"]["vertical_exaggeration"])
        error = abs(actual - (rel_z[:-1,:-1]+rel_z[1:,1:])/2)
        candidates = np.flatnonzero(~design & np.isfinite(error) & (error > .45))
        chosen = candidates[np.argsort(-error.flat[candidates], kind="stable")[:5000]]
        centers.flat[chosen] = actual.flat[chosen].round(2)
        print(f"[process] Refined {len(chosen)} terrain cells")
    center_rows = np.where(np.isfinite(centers), centers, None).tolist()

    def sample_rel_z(x, y):
        return sample(rel_z, center_rows, (x-gx0)/step, (y-gy0)/step)

    # Sample calibrated terrain under the bridge spine
    samples_t = np.linspace(0.0, bridge_len, max(40, int(bridge_len // 15)))
    spine_terrain_z = []
    for s in samples_t:
        px, py = spine_start + axis * s
        spine_terrain_z.append(sample_rel_z(float(px), float(py)))

    deck_z_arr = np.interp(samples_t, stations, deck_asl) - ref_z

    bridge_profile = [
        {
            "s": round(float(samples_t[i]), 2),
            "x": round(float((spine_start + axis * samples_t[i])[0]), 2),
            "y": round(float((spine_start + axis * samples_t[i])[1]), 2),
            "ground_z": round(float(spine_terrain_z[i]), 2),
            "deck_z": round(float(deck_z_arr[i]), 2),
        }
        for i in range(len(samples_t))
    ]

    def sample_deck_z(x: float, y: float) -> float:
        s = float(np.dot(np.array([x, y]) - spine_start, axis))
        s = max(0.0, min(bridge_len, s))
        return float(np.interp(s, samples_t, deck_z_arr))

    # Build strict terrain clipping box and bridge clearance corridor
    terrain_box = Polygon([
        (gx0 + 4.0, gy0 + 4.0),
        (gx1 - 4.0, gy0 + 4.0),
        (gx1 - 4.0, gy1 - 4.0),
        (gx0 + 4.0, gy1 - 4.0),
    ])
    bridge_half_w = float(cfg["campus"]["bridge_width_m"]) * 0.5
    bridge_clear_corridor = spine_line.buffer(max(8.35, bridge_half_w + 1.1), cap_style=1)

    # 2. Extract buildings (ways + multipolygon relations)
    def build_area(el: dict) -> Polygon | None:
        if el["type"] == "way":
            pts = [nodes[n] for n in el["nodes"] if n in nodes]
            if len(pts) < 4 or el["nodes"][0] != el["nodes"][-1]:
                return None
            return clean_polygon(Polygon(pts))
        # multipolygon relation
        outers = []
        for m in el.get("members", []):
            if m["type"] == "way" and m.get("role", "outer") in ("outer", "") and m["ref"] in ways:
                pts = [nodes[n] for n in ways[m["ref"]]["nodes"] if n in nodes]
                if len(pts) >= 2:
                    outers.append(LineString(pts))
        if not outers:
            return None
        polys = list(polygonize(outers))
        if not polys:
            # try closing direct rings
            for ls in outers:
                if len(ls.coords) >= 4 and ls.coords[0] == ls.coords[-1]:
                    polys.append(Polygon(ls.coords))
        if not polys:
            return None
        return clean_polygon(unary_union(polys))

    # Only explicit floor counts from the survey override inferred heights.
    survey_path = ROOT / "data/ground_truth/annotations.json"
    surveyed = json.loads(survey_path.read_text()).get("buildings", {}) if survey_path.exists() else {}
    buildings = []
    anfiteatro_poly = None
    seen_bldg_ids = set()
    category_counts = Counter()

    def process_building(bid: str, tags: dict, poly: Polygon):
        nonlocal anfiteatro_poly
        if bid in seen_bldg_ids:
            return
        seen_bldg_ids.add(bid)

        # Clip to simulation bbox with small margin
        cx, cy = poly.centroid.x, poly.centroid.y
        if not (gx0 - 5 <= cx <= gx1 + 5 and gy0 - 5 <= cy <= gy1 + 5):
            return

        # Skip tiny sheds or non-building roofs that overlap badly
        btag = tags.get("building", tags.get("building:part", "yes"))
        if btag in ("roof", "carport") and poly.area < 40:
            return

        # Capture Anfiteatro UniCal as dedicated stepped open-air landmark instead of discarding it!
        name_lc = (tags.get("name") or "").lower()
        if "anfiteatro" in name_lc:
            anfiteatro_poly = {
                "id": bid,
                "name": tags.get("name", "Anfiteatro UniCal"),
                "center": [round(float(cx), 2), round(float(cy), 2)],
                "avg_z": round(sample_rel_z(cx, cy), 2),
                "footprint": [[round(float(px), 2), round(float(py), 2)] for px, py in list(poly.exterior.coords)[:-1]],
            }
            return

        # Skip pure bridge polygons
        if "ponte pietro bucci" in name_lc or "ponte p. bucci" in name_lc:
            return

        # Skip Consorzio Autolinee ticket kiosk (built precisely inside south_entrance.py)
        if bid == "w1171539697":
            return

        # Keep the full 1.35 km Ponte Pietro Bucci walkway strictly unobstructed
        if poly.intersects(bridge_clear_corridor):
            clipped = poly.difference(bridge_clear_corridor)
            poly = clean_polygon(clipped)
            if poly is None or poly.area < 25.0:
                return

        dist_bridge = float(poly.distance(spine_line))
        levels = parse_float(tags.get("building:levels"))
        survey_rec = surveyed.get(bid, {})
        observed = survey_rec.get("levels")
        levels_verified = bool(survey_rec.get("levels_verified")) and type(observed) is int and 1 <= observed <= 100
        if type(observed) is int and 1 <= observed <= 100:
            levels = observed
        explicit_h = parse_float(tags.get("height"))
        ignore_lidar = bool(survey_rec.get("ignore_lidar"))
        height_override = parse_float(survey_rec.get("height_override_m"))
        if height_override is not None and not (1.0 <= height_override <= 150.0):
            height_override = None
        lidar_rec = lidar_heights.get(bid) or {}
        if ignore_lidar:
            lidar_q = None
            lidar_h = None
            lidar_dsm = None
            lidar_src = "estimated"
        else:
            lidar_q = lidar_rec.get("quality")
            lidar_h = parse_float(lidar_rec.get("height_m")) if lidar_q in ("high", "stepped") else None
            lidar_dsm = parse_float(lidar_rec.get("dsm_median_m")) if lidar_q in ("high", "stepped") else None
            lidar_src = "lidar_mase" if lidar_q == "high" else "lidar_mase_stepped"
            if lidar_h is not None and not (2.5 <= lidar_h <= 45.0):
                lidar_h = None
                lidar_dsm = None
        floor_h = float(cfg["campus"]["default_floor_height_m"])

        landmark_kind = is_landmark_candidate(tags, poly)
        is_cubo = is_cubo_candidate(tags, poly, dist_bridge)
        height_source = "estimated"

        if is_cubo:
            category = "cubo"
            if levels is None:
                levels = float(cfg["campus"]["cubo_default_levels"])
            if explicit_h:
                height = explicit_h
                height_source = "osm"
            else:
                height = max(14.0, levels * 3.8)
                height_source = "survey" if levels_verified else "estimated"
        elif landmark_kind and landmark_kind != "piazza":
            category = "landmark"
            if levels is None:
                levels = 3.0 if landmark_kind == "aula_magna" else 2.0
            if explicit_h:
                height = explicit_h
                height_source = "osm"
            elif not levels_verified and lidar_h is not None:
                height = lidar_h
                height_source = lidar_src
            else:
                height = levels * 4.2
                height_source = "survey" if levels_verified else "estimated"
        else:
            category = "context"
            if levels is None:
                levels = 3.0 if btag in ("university", "apartments", "dormitory", "residential") else 2.0
            if explicit_h:
                height = explicit_h
                height_source = "osm"
            elif not levels_verified and lidar_h is not None:
                height = lidar_h
                height_source = lidar_src
            else:
                height = max(4.5, levels * floor_h)
                height_source = "survey" if levels_verified else "estimated"

        # Ground elevations around perimeter
        ext_coords = list(poly.exterior.coords)[:-1]
        if len(ext_coords) < 3:
            return
        perim_zs = [sample_rel_z(px, py) for px, py in ext_coords]
        ground_min = min(perim_zs)
        ground_max = max(perim_zs)
        ground_avg = sum(perim_zs) / len(perim_zs)

        b_name = (tags.get("name") or tags.get("ref") or "").strip()
        m_ref = re.match(r"^(\d+)([A-Da-d])$", b_name)
        ref_letter = m_ref.group(2).upper() if m_ref else ""

        base_z = ground_min
        top_z = ground_max + height
        if (
            category in ("landmark", "context")
            and height_source in ("lidar_mase", "lidar_mase_stepped")
            and use_lidar_dtm
            and lidar_dsm is not None
            and lidar_dsm > 100.0
        ):
            top_z = max(ground_min + 3.0, ground_max + 2.5, lidar_dsm - ref_z)
            if parse_float(tags.get("building:levels")) is None and not levels_verified:
                levels = max(1.0, round((top_z - ground_avg) / floor_h))
        cubo_role = ""
        bridge_z_here = round(sample_deck_z(cx, cy), 2)

        if category == "cubo":
            base_z = ground_min - 1.5
            tower_above_deck = float(gt_spec.get("cubo_tower_above_deck", 11.2))
            annex_h = float(gt_spec.get("cubo_annex_AD_height", 8.4))
            if ref_letter in ("A", "D") or dist_bridge > 22.0:
                cubo_role = "annex"
                if not explicit_h and not levels_verified and lidar_q == "high" and lidar_h is not None and 4.5 <= lidar_h <= 18.0:
                    top_z = max(ground_max + 4.5, ground_avg + lidar_h)
                    height_source = "lidar_mase"
                    levels = max(2.0, round((top_z - ground_avg) / 3.6))
                else:
                    levels = 2.0
                    top_z = ground_avg + annex_h
            elif ref_letter in ("B", "C") and dist_bridge <= 15.0 and np.ptp(np.array(ext_coords) @ axis) < 20.5:
                cubo_role = "bridge_wing"
                levels = 3.0
                if not explicit_h and not levels_verified and lidar_q == "high" and lidar_dsm is not None and lidar_dsm > 150.0:
                    lidar_top = lidar_dsm - ref_z - 0.55
                    top_z = max(bridge_z_here + 6.5, min(bridge_z_here + 18.0, lidar_top))
                    height_source = "lidar_mase"
                else:
                    top_z = bridge_z_here + tower_above_deck
            else:
                cubo_role = "tower"
                if not explicit_h and not levels_verified and lidar_q in ("high", "stepped") and lidar_dsm is not None and lidar_dsm > 150.0 and lidar_h is not None and lidar_h >= 5.0:
                    lidar_top = lidar_dsm - ref_z - 0.55
                    top_z = max(bridge_z_here + 5.6, ground_avg + 6.0, min(bridge_z_here + 28.0, lidar_top))
                    height_source = lidar_src
                    levels = max(2.0, round((top_z - ground_avg) / 3.8))
                else:
                    levels = 4.0
                    top_z = max(bridge_z_here + tower_above_deck, ground_avg + 16.0)

        if height_override is not None:
            height = height_override
            top_z = ground_avg + height_override
            height_source = "survey"

        osm_roof = tags.get("roof:shape")
        roof_hint = lidar_rec.get("roof_hint")
        roof_shape = osm_roof or (
            "flat" if roof_hint == "flat"
            else "pitched" if roof_hint == "pitched"
            else "flat" if category in ("cubo", "landmark")
            else "hipped"
        )

        # Ensure CCW winding for clean outward normals
        if poly.exterior.is_ccw is False:
            ext_coords = list(reversed(ext_coords))

        category_counts[category] += 1
        south_blind_wall = (category == "cubo" and b_name.upper() in ("0B", "0C"))
        buildings.append({
            "id": bid,
            "name": tags.get("name", tags.get("ref", "")),
            "ref": tags.get("ref", ""),
            "category": category,
            "cubo_role": cubo_role,
            "bridge_deck_z": bridge_z_here,
            "landmark_kind": landmark_kind or "",
            "building_type": btag,
            "layer": parse_float(tags.get("layer"), 0),
            "levels": round(float(levels), 1),
            "height": round(float(top_z - ground_avg), 2),
            "height_source": height_source,
            "base_z": round(float(base_z), 2),
            "ground_min": round(float(ground_min), 2),
            "ground_max": round(float(ground_max), 2),
            "ground_avg": round(float(ground_avg), 2),
            "top_z": round(float(top_z), 2),
            "dist_to_bridge": round(dist_bridge, 2),
            "area_m2": round(float(poly.area), 1),
            "footprint": [[round(float(px), 2), round(float(py), 2)] for px, py in ext_coords],
            "roof_shape": roof_shape,
            "colour": tags.get("building:colour", ""),
            "south_blind_wall": south_blind_wall,
        })

    for wid, w in ways.items():
        tags = w.get("tags", {})
        if "building" in tags or "building:part" in tags:
            poly = build_area(w)
            if poly is not None:
                process_building(f"w{wid}", tags, poly)

    for rel in rels:
        tags = rel.get("tags", {})
        if "building" in tags or "building:part" in tags:
            poly = build_area(rel)
            if poly is not None:
                process_building(f"r{rel['id']}", tags, poly)

    # 3. Extract roads, paths, plazas, parking, green areas, waterways
    ROAD_WIDTHS = {
        "motorway": 10.5, "trunk": 9.0, "motorway_link": 5.0, "trunk_link": 5.0,
        "primary_link": 5.0, "secondary_link": 5.0, "tertiary_link": 5.0,
        "living_street": 4.5, "track": 3.2,
        "primary": 10.0,
        "secondary": 9.0,
        "tertiary": 8.0,
        "unclassified": 6.5,
        "residential": 6.0,
        "service": 5.0,
        "pedestrian": 5.5,
        "footway": 2.4,
        "path": 2.0,
        "cycleway": 2.5,
        "steps": 3.0,
    }
    roads = []
    areas = []
    for wid, w in ways.items():
        tags = w.get("tags", {})
        pts = [nodes[n] for n in w["nodes"] if n in nodes]
        if len(pts) < 2:
            continue
        is_closed = len(pts) >= 4 and w["nodes"][0] == w["nodes"][-1]
        name = (tags.get("name") or "").lower()

        # Skip Ponte Pietro Bucci segments (built procedurally with full structure!)
        if "ponte pietro bucci" in name or "ponte p. bucci" in name:
            continue

        hw = tags.get("highway")
        if hw in ROAD_WIDTHS and tags.get("area") != "yes" and wid != 1182515501:
            line = LineString(pts).intersection(terrain_box)
            if line.is_empty:
                continue
            sub_lines = [line] if line.geom_type == "LineString" else [g for g in getattr(line, "geoms", []) if g.geom_type == "LineString"]
            width = parse_float(tags.get("width"))
            width_source = "osm"
            if width is None or not 0.5 <= width <= 45:
                lanes = parse_float(tags.get("lanes"))
                width = ROAD_WIDTHS[hw]
                width_source = "class"
                if lanes and 1 <= lanes <= 8 and hw in {"motorway", "trunk", "primary", "secondary", "tertiary"}:
                    width = lanes * 3.25 + 0.5
                    width_source = "lanes"
            kind = "foot" if hw in ("footway", "path", "steps", "cycleway", "pedestrian") else "road"
            for s_idx, sl in enumerate(sub_lines):
                if sl.length < 1.5:
                    continue
                # Densify long segments so roads hug rolling hills smoothly
                coords_2d = list(sl.coords)
                dense_pts = [coords_2d[0]]
                for k in range(len(coords_2d) - 1):
                    p0, p1 = coords_2d[k], coords_2d[k + 1]
                    seg_d = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                    steps = max(1, int(math.ceil(seg_d / 6.0)))
                    for s_i in range(1, steps + 1):
                        u = s_i / steps
                        dense_pts.append((p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u))
                coords3d = [
                    [round(float(px), 2), round(float(py), 2), round(sample_rel_z(px, py), 2)]
                    for px, py in dense_pts
                ]
                roads.append({
                    "id": f"w{wid}_{s_idx}",
                    "name": tags.get("name", ""),
                    "highway": hw,
                    "kind": kind,
                    "width": round(float(width), 2),
                    "width_source": width_source,
                    "surface": tags.get("surface"),
                    "sidewalk": tags.get("sidewalk"),
                    "bridge": tags.get("bridge") == "yes",
                    "layer": parse_float(tags.get("layer"), 0),
                    "tunnel": tags.get("tunnel") in ("yes", "building_passage"),
                    "points": coords3d,
                })
        elif is_closed:
            kind = None
            if tags.get("amenity") == "parking" or tags.get("parking"):
                kind = "parking"
            elif tags.get("leisure") in ("park", "garden", "pitch", "stadium") or tags.get("landuse") in ("grass", "forest", "meadow", "recreation_ground", "orchard"):
                kind = "green"
            elif tags.get("natural") in ("wood", "scrub", "grassland"):
                kind = "green"
            elif tags.get("natural") == "water" or tags.get("waterway"):
                kind = "water"
            elif tags.get("highway") == "pedestrian" or tags.get("place") == "square":
                kind = "plaza"
            if kind:
                poly = clean_polygon(Polygon(pts).intersection(terrain_box))
                if poly is not None and poly.area >= 12.0:
                    coords = [[round(float(px), 2), round(float(py), 2)] for px, py in list(poly.exterior.coords)[:-1]]
                    areas.append({
                        "id": f"w{wid}",
                        "name": tags.get("name", ""),
                        "kind": kind,
                        "sports": tags.get("leisure") in ("pitch", "stadium"),
                        "area_m2": round(float(poly.area), 1),
                        "avg_z": round(sample_rel_z(poly.centroid.x, poly.centroid.y), 2),
                        "polygon": coords,
                    })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    from campus_surfaces import build_surfaces, open_passages
    open_passages(buildings, roads)
    surfaces, paved = build_surfaces(roads, areas, buildings, spine_start, axis, right_vec,
                                     gx0, gy0, step, rel_z, centers)
    (OUT_DIR / "surfaces.json").write_text(json.dumps(surfaces), encoding="utf-8")

    # 4. Extract OSM trees & scatter natural Mediterranean trees on green polygons
    rng = np.random.default_rng(42)
    trees = []
    for nid, tags in node_tags.items():
        if tags.get("natural") == "tree" and nid in nodes:
            tx, ty = nodes[nid]
            if gx0 <= tx <= gx1 and gy0 <= ty <= gy1:
                trees.append({
                    "x": round(tx, 2),
                    "y": round(ty, 2),
                    "z": round(sample_rel_z(tx, ty), 2),
                    "source": "osm",
                    "scale": round(float(rng.uniform(0.85, 1.35)), 2),
                    "kind": ["pine", "oak", "cypress"][int(rng.integers(0, 3))],
                })

    max_trees = int(cfg["campus"]["max_trees"])
    # Create union of building footprints (simplified) to avoid placing trees inside buildings
    bldg_union_polys = [Polygon(b["footprint"]).buffer(2.5) for b in buildings]
    bldg_guard = unary_union(bldg_union_polys) if bldg_union_polys else None
    bridge_guard = spine_line.buffer(16.0)

    green_areas = [a for a in areas if a["kind"] == "green" and a["area_m2"] > 120 and not a.get("sports")]
    if len(trees) < max_trees and green_areas:
        from collections import defaultdict
        cells = defaultdict(list)
        def cell(x, y):
            return math.floor(x / 7.5), math.floor(y / 7.5)
        for t in trees:
            cells[cell(t["x"], t["y"])].append((t["x"], t["y"]))
        polygons = [Polygon(a["polygon"]) for a in green_areas]
        weights = np.array([p.area for p in polygons])
        for index in rng.choice(len(polygons), size=max_trees * 15, p=weights / weights.sum()):
            if len(trees) >= max_trees:
                break
            poly = polygons[index]
            minx, miny, maxx, maxy = poly.bounds
            tx = float(rng.uniform(minx, maxx))
            ty = float(rng.uniform(miny, maxy))
            p = Point(tx, ty)
            if not poly.contains(p):
                continue
            if bridge_guard.contains(p) or paved.contains(p):
                continue
            if bldg_guard is not None and bldg_guard.contains(p):
                continue
            i, j = cell(tx, ty)
            if any(math.hypot(tx - x, ty - y) < 7.5
                   for a in range(i-1, i+2) for b in range(j-1, j+2)
                   for x, y in cells.get((a, b), ())):
                continue
            cells[i, j].append((tx, ty))
            trees.append({
                "x": round(tx, 2),
                "y": round(ty, 2),
                "z": round(sample_rel_z(tx, ty), 2),
                "scale": round(float(rng.uniform(0.75, 1.45)), 2),
                "kind": ["pine", "oak", "cypress", "oak"][int(rng.integers(0, 4))],
            })

    # Sample additional vegetation in satellite tree-cover patches. These are
    # representative canopy positions, never surveyed individual trunks.
    cover_file = ROOT / "data/worldcover-2021.json.gz"
    if cover_file.exists():
        cover = json.loads(gzip.decompress(cover_file.read_bytes()))
        if cover["bbox"] == bbox:
            from shapely.strtree import STRtree
            existing = STRtree([Point(t["x"], t["y"]) for t in trees])
            excluded = unary_union([Polygon(a["polygon"]).buffer(2) for a in areas if a.get("sports")] +
                                   [LineString([p[:2] for p in r["points"]]).buffer(r["width"]/2+3) for r in roads])
            import shapely
            shapely.prepare(excluded)
            patches = cover["tree_cover_cells"]
            initial = len(trees)
            for k in rng.permutation(len(patches)):
                if len(trees)-initial >= cfg["campus"].get("extra_canopy_trees",0):
                    break
                lon, lat = patches[k]
                tx, ty = proj.to_xy(lat,lon)
                p = Point(tx,ty)
                if (excluded.contains(p) or bridge_guard.contains(p) or paved.contains(p)
                        or bldg_guard is not None and bldg_guard.contains(p)
                        or len(existing.query(p,predicate="dwithin",distance=8))):
                    continue
                trees.append({"source":"worldcover","x":round(tx,2),"y":round(ty,2),
                              "z":round(sample_rel_z(tx,ty),2),"scale":round(float(rng.uniform(.85,1.4)),2),
                              "kind":str(rng.choice(["pine","oak","oak"]))})
            print(f"[process] Added {len(trees)-initial} WorldCover canopy instances")

    # Scale trees using real MASE LiDAR 5m Canopy Height Model (DSM First - DTM) when available
    lidar_scaled_trees = 0
    if chm_arr is not None and chm_meta is not None:
        chm_x0 = float(chm_meta["x_min"])
        chm_y0 = float(chm_meta["y_min"])
        chm_step = float(chm_meta["step_m"])
        chm_nx = int(chm_meta["nx"])
        chm_ny = int(chm_meta["ny"])
        nominal_h = {"oak": 8.0, "pine": 11.0, "cypress": 11.5}

        def _sample_chm(tx: float, ty: float) -> float | None:
            ci = int(round((tx - chm_x0) / chm_step))
            cj = int(round((ty - chm_y0) / chm_step))
            if 0 <= ci < chm_nx and 0 <= cj < chm_ny:
                return float(chm_arr[cj, ci])
            return None

        for t in trees:
            h = _sample_chm(float(t["x"]), float(t["y"]))
            if h is not None and 2.5 <= h <= 28.0:
                nom = nominal_h.get(t.get("kind", "oak"), 8.0)
                t["scale"] = round(max(0.55, min(2.15, h / nom)), 2)
                t["height_source"] = "lidar_mase"
                lidar_scaled_trees += 1
        print(f"[process] Scaled {lidar_scaled_trees}/{len(trees)} trees using MASE LiDAR canopy height model")

    # Write processed JSON files
    terrain_out = {
        "x_min": round(gx0, 2),
        "x_max": round(gx1, 2),
        "y_min": round(gy0, 2),
        "y_max": round(gy1, 2),
        "step_m": step,
        "nx": len(xs),
        "ny": len(ys),
        "ref_elevation_m": round(ref_z, 2),
        "terrain_source": terrain_source,
        "z_min": round(float(rel_z.min()), 2),
        "z_max": round(float(rel_z.max()), 2),
        "centers": center_rows,
        "heights": [[round(float(v), 2) for v in row] for row in rel_z],
    }
    # Extract exact OSM South Entrance & Pensiline features for dedicated builder
    def _extract_poly_feature(wid: int) -> dict | None:
        w = ways.get(wid)
        if not w:
            return None
        pts = [nodes[n] for n in w["nodes"] if n in nodes]
        if len(pts) < 3:
            return None
        if pts[0] == pts[-1]:
            pts = pts[:-1]
        cx, cy = Polygon(pts).centroid.coords[0]
        return {
            "id": f"w{wid}",
            "polygon": [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in pts],
            "center": [round(float(cx), 2), round(float(cy), 2)],
            "ground_z": round(sample_rel_z(cx, cy), 2),
        }

    def _extract_line_feature(wid: int) -> dict | None:
        w = ways.get(wid)
        if not w:
            return None
        pts = [nodes[n] for n in w["nodes"] if n in nodes]
        if len(pts) < 2:
            return None
        return {
            "id": f"w{wid}",
            "points": [[round(float(p[0]), 2), round(float(p[1]), 2), round(sample_rel_z(p[0], p[1]), 2)] for p in pts],
        }

    south_entrance = {
        "plaza": _extract_poly_feature(1182515501),
        "island": _extract_poly_feature(440912259),
        "pensilina_platform": _extract_poly_feature(120516827),
        "bus_lanes": [f for wid in (120516823, 120516822, 120516824) if (f := _extract_line_feature(wid)) is not None],
        "ticket_kiosk": _extract_poly_feature(1171539697),
        "court_stairs": [
            dict(feature, count=int(ways[wid]["tags"]["step_count"]))
            for wid in (1159680955, 1174294889)
            if (feature := _extract_line_feature(wid)) and ways[wid]["tags"].get("step_count")
        ],
        "side_path": _extract_line_feature(217911670),
        "plaza_steps": _extract_line_feature(1171539694),
        "unical_lawn": _extract_poly_feature(1279323527),
    }

    # Position inferred piers clear of mapped paths. Keep the deck stations
    # unchanged: moving a deck sample would also move the ramps and trusses.
    routes = unary_union([LineString([pt[:2] for pt in r["points"]]).buffer(r["width"]/2)
                          for r in roads if not r["bridge"] and r["layer"] <= 0])
    if anfiteatro_poly:
        # The OSM footprint encloses a path. Avoid speculative scenery on it.
        def clear_of_routes(angle, radius, width):
            a = math.radians(angle)
            c = np.array(anfiteatro_poly["center"]) + right_vec * (abs(radius)*math.sin(a)) + axis * (radius*math.cos(a))
            return routes.distance(LineString([c-right_vec*width/2, c+right_vec*width/2])) > .8
        anfiteatro_poly["walls"] = [k for k in range(5) if clear_of_routes(-50+k*25, 9, 4.4)]
        anfiteatro_poly["seats"] = [[k for k in range(-3,4) if clear_of_routes(k*18, -11.5-row*2.3, 3)] for row in range(6)]
    pier_offsets = {}
    for i in range(0, len(bridge_profile), 2):
        row = bridge_profile[i]
        if row["s"] < 74:
            continue
        center = np.array([row["x"], row["y"]])
        def fits(shift):
            return all(routes.distance(Point(center + shift*axis + side*right_vec*cfg["campus"]["bridge_width_m"]*.34)) > 1.25
                       for side in (-1, 1))
        choices = [0] + [sign*distance for distance in range(1,9) for sign in (1,-1)]
        offset = next((shift for shift in choices if 0 <= row["s"]+shift <= bridge_profile[-1]["s"] and fits(shift)), None)
        if offset != 0:
            pier_offsets[str(i)] = offset

    bridge_out = {
        "pier_offsets": pier_offsets,
        "name": "Ponte Pietro Bucci",
        "start": [round(float(spine_start[0]), 2), round(float(spine_start[1]), 2)],
        "end": [round(float(spine_end[0]), 2), round(float(spine_end[1]), 2)],
        "axis": [round(float(axis[0]), 6), round(float(axis[1]), 6)],
        "length_m": round(bridge_len, 2),
        "width_m": float(cfg["campus"]["bridge_width_m"]),
        "upper_clearance_m": float(cfg["campus"]["bridge_upper_deck_clearance_m"]),
        "lower_height_m": float(cfg["campus"]["bridge_lower_deck_height_m"]),
        "profile": bridge_profile,
        "crossings": [round(float((np.mean(b["footprint"], axis=0)-spine_start) @ axis), 2)
                      for b in buildings if b["cubo_role"] == "bridge_wing" and b["name"].endswith("B")],
        "anfiteatro": anfiteatro_poly,
        "south_entrance": south_entrance,
    }
    # Extract real OSM benches & named venues (from osm_unical.json + cached osm_venues.json, zero invented items)
    venue_nodes_by_id: dict[int, dict] = {}
    bench_nodes_by_id: dict[int, dict] = {}

    def _collect_node_el(el: dict) -> None:
        if el.get("type") != "node":
            return
        t = el.get("tags") or {}
        if not t:
            return
        nid = int(el["id"])
        lat_n, lon_n = float(el["lat"]), float(el["lon"])
        if t.get("amenity") == "bench":
            bench_nodes_by_id[nid] = {"id": nid, "lat": lat_n, "lon": lon_n, "tags": t}
        if t.get("name") and any(k in t for k in ("amenity", "shop", "office", "tourism", "leisure", "public_transport", "highway", "craft", "healthcare")):
            venue_nodes_by_id[nid] = {"id": nid, "lat": lat_n, "lon": lon_n, "tags": t}

    for el in osm.get("elements", []):
        _collect_node_el(el)
    venues_raw_path = RAW_DIR / "osm_venues.json"
    if venues_raw_path.exists():
        vraw = json.loads(venues_raw_path.read_text(encoding="utf-8"))
        for el in vraw.get("elements", []):
            _collect_node_el(el)

    benches_out = []
    for nid, item in sorted(bench_nodes_by_id.items()):
        bx, by = proj.to_xy(item["lat"], item["lon"])
        if gx0 <= bx <= gx1 and gy0 <= by <= gy1:
            benches_out.append({
                "id": f"n{nid}",
                "x": round(float(bx), 2),
                "y": round(float(by), 2),
                "z": round(sample_rel_z(bx, by), 2),
                "lat": round(item["lat"], 6),
                "lon": round(item["lon"], 6),
            })

    venues_out = []
    for nid, item in sorted(venue_nodes_by_id.items()):
        vx, vy = proj.to_xy(item["lat"], item["lon"])
        if gx0 <= vx <= gx1 and gy0 <= vy <= gy1:
            t = item["tags"]
            kind = (
                t.get("amenity") or t.get("shop") or t.get("office")
                or t.get("public_transport") or t.get("leisure") or t.get("tourism")
                or t.get("highway") or "place"
            )
            venues_out.append({
                "id": f"n{nid}",
                "name": str(t["name"]).strip(),
                "kind": str(kind),
                "x": round(float(vx), 2),
                "y": round(float(vy), 2),
                "z": round(sample_rel_z(vx, vy), 2),
                "lat": round(item["lat"], 6),
                "lon": round(item["lon"], 6),
            })

    summary = {
        "origin": cfg["origin"],
        "ref_elevation_m": round(ref_z, 2),
        "terrain_source": terrain_source,
        "terrain_size_m": [round(gx1 - gx0, 1), round(gy1 - gy0, 1)],
        "terrain_relief_m": round(float(rel_z.max() - rel_z.min()), 2),
        "bridge_length_m": round(bridge_len, 1),
        "buildings_total": len(buildings),
        "buildings_by_category": dict(category_counts),
        "roads_total": len(roads),
        "areas_total": len(areas),
        "trees_total": len(trees),
        "lidar_scaled_trees": lidar_scaled_trees,
        "benches_total": len(benches_out),
        "venues_total": len(venues_out),
    }

    (OUT_DIR / "terrain.json").write_text(json.dumps(terrain_out), encoding="utf-8")
    (OUT_DIR / "bridge.json").write_text(json.dumps(bridge_out, indent=2), encoding="utf-8")
    (OUT_DIR / "buildings.json").write_text(json.dumps(buildings), encoding="utf-8")
    (OUT_DIR / "roads.json").write_text(json.dumps(roads), encoding="utf-8")
    (OUT_DIR / "areas.json").write_text(json.dumps(areas), encoding="utf-8")
    (OUT_DIR / "trees.json").write_text(json.dumps(trees), encoding="utf-8")
    (OUT_DIR / "benches.json").write_text(json.dumps(benches_out, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "venues.json").write_text(json.dumps(venues_out, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("[process] Summary:", json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
