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

import json
import math
import pathlib
import re
from collections import Counter

import numpy as np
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

    dem = TerrariumDEM(RAW_DIR / "elevation_index.json")
    raw_z = np.zeros((len(ys), len(xs)), dtype=np.float64)
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            lat, lon = proj.to_latlon(float(x), float(y))
            raw_z[j, i] = dem.sample(lat, lon)

    smooth_z = gaussian_smooth_2d(raw_z, float(cfg["elevation"]["smooth_sigma"]))
    # Reference height at campus minimum (so terrain sits cleanly above Z=0 with good floating point precision)
    ref_z = float(np.percentile(smooth_z, 5))
    rel_z = (smooth_z - ref_z) * float(cfg["elevation"]["vertical_exaggeration"])

    def sample_rel_z(x: float, y: float) -> float:
        fx = (x - gx0) / step
        fy = (y - gy0) / step
        fx = max(0.0, min(len(xs) - 1.001, fx))
        fy = max(0.0, min(len(ys) - 1.001, fy))
        i0, j0 = int(fx), int(fy)
        ax, ay = fx - i0, fy - j0
        v00, v10 = rel_z[j0, i0], rel_z[j0, i0 + 1]
        v01, v11 = rel_z[j0 + 1, i0], rel_z[j0 + 1, i0 + 1]
        return float((v00 * (1 - ax) + v10 * ax) * (1 - ay) + (v01 * (1 - ax) + v11 * ax) * ay)

    # Load OSM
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
    t_vals = (arr - mean_xy) @ axis
    t_min, t_max = float(t_vals.min()), float(t_vals.max())
    spine_start = mean_xy + axis * t_min
    spine_end = mean_xy + axis * t_max
    spine_line = LineString([tuple(spine_start), tuple(spine_end)])
    bridge_len = float(spine_line.length)

    # Sample terrain under the bridge spine to establish a realistic gently-sloping or level viaduct profile
    samples_t = np.linspace(0.0, bridge_len, max(40, int(bridge_len // 15)))
    spine_terrain_z = []
    for s in samples_t:
        px, py = spine_start + axis * s
        spine_terrain_z.append(sample_rel_z(float(px), float(py)))
    # Ponte Bucci bridges the valleys above ground: compute smooth high deck profile
    max_ground = float(max(spine_terrain_z))
    end_south_z = float(spine_terrain_z[0])
    end_north_z = float(spine_terrain_z[-1])
    min_clear = float(cfg["campus"]["bridge_min_clearance_m"])
    # Ensure deck stays smoothly elevated above the whole valley while meeting hills cleanly
    deck_base_south = max(end_south_z + 1.5, max_ground - 4.0)
    deck_base_north = max(end_north_z + 1.5, max_ground - 8.0)
    # Keep a subtle architectural profile (flat middle with gentle ramps if needed)
    profile_z = []
    for idx, s in enumerate(samples_t):
        u = s / bridge_len
        linear_z = deck_base_south * (1.0 - u) + deck_base_north * u
        needed_z = spine_terrain_z[idx] + min_clear
        profile_z.append(max(linear_z, needed_z))
    # Smooth deck profile heavily so bridge deck feels like a real viaduct, not a roller coaster
    deck_z_arr = gaussian_smooth_2d(np.array([[v] for v in profile_z], dtype=np.float64), 2.5)[:, 0]
    # Keep deck slightly above max bump everywhere
    for idx in range(len(deck_z_arr)):
        deck_z_arr[idx] = max(deck_z_arr[idx], spine_terrain_z[idx] + 2.2)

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
    bridge_clear_corridor = spine_line.buffer(bridge_half_w + 1.1, cap_style=1)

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

        # Keep the full 1.35 km Ponte Pietro Bucci walkway strictly unobstructed
        if poly.intersects(bridge_clear_corridor):
            clipped = poly.difference(bridge_clear_corridor)
            poly = clean_polygon(clipped)
            if poly is None or poly.area < 25.0:
                return

        dist_bridge = float(poly.distance(spine_line))
        levels = parse_float(tags.get("building:levels"))
        explicit_h = parse_float(tags.get("height"))
        floor_h = float(cfg["campus"]["default_floor_height_m"])

        landmark_kind = is_landmark_candidate(tags, poly)
        is_cubo = is_cubo_candidate(tags, poly, dist_bridge)

        if is_cubo:
            category = "cubo"
            if levels is None:
                levels = float(cfg["campus"]["cubo_default_levels"])
            height = explicit_h if explicit_h else max(14.0, levels * 3.8)
        elif landmark_kind and landmark_kind != "piazza":
            category = "landmark"
            if levels is None:
                levels = 3.0 if landmark_kind == "aula_magna" else 2.0
            height = explicit_h if explicit_h else levels * 4.2
        else:
            category = "context"
            if levels is None:
                levels = 3.0 if btag in ("university", "apartments", "dormitory", "residential") else 2.0
            height = explicit_h if explicit_h else max(4.5, levels * floor_h)

        # Ground elevations around perimeter
        ext_coords = list(poly.exterior.coords)[:-1]
        if len(ext_coords) < 3:
            return
        perim_zs = [sample_rel_z(px, py) for px, py in ext_coords]
        ground_min = min(perim_zs)
        ground_max = max(perim_zs)
        ground_avg = sum(perim_zs) / len(perim_zs)

        # Ensure Cubi flanking Ponte Bucci reach slightly above bridge deck cleanly
        base_z = ground_min
        top_z = ground_max + height
        if category == "cubo":
            bridge_z_here = sample_deck_z(cx, cy)
            # Grounded cleanly just below the lowest hillside corner (no absurd -12m underground box!)
            # Real UniCal Cubi sit on the valley floor (~5-6m below bridge) and rise ~12.5m above the bridge deck.
            top_z = max(bridge_z_here + 12.5, ground_avg + height)
            base_z = ground_min - 1.5

        # Ensure CCW winding for clean outward normals
        if poly.exterior.is_ccw is False:
            ext_coords = list(reversed(ext_coords))

        category_counts[category] += 1
        buildings.append({
            "id": bid,
            "name": tags.get("name", tags.get("ref", "")),
            "ref": tags.get("ref", ""),
            "category": category,
            "landmark_kind": landmark_kind or "",
            "building_type": btag,
            "levels": round(float(levels), 1),
            "height": round(float(top_z - ground_avg), 2),
            "base_z": round(float(base_z), 2),
            "ground_min": round(float(ground_min), 2),
            "ground_max": round(float(ground_max), 2),
            "ground_avg": round(float(ground_avg), 2),
            "top_z": round(float(top_z), 2),
            "dist_to_bridge": round(dist_bridge, 2),
            "area_m2": round(float(poly.area), 1),
            "footprint": [[round(float(px), 2), round(float(py), 2)] for px, py in ext_coords],
            "roof_shape": tags.get("roof:shape", "flat"),
            "colour": tags.get("building:colour", ""),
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
        if hw in ROAD_WIDTHS and not is_closed:
            line = LineString(pts).intersection(terrain_box)
            if line.is_empty:
                continue
            sub_lines = [line] if line.geom_type == "LineString" else [g for g in getattr(line, "geoms", []) if g.geom_type == "LineString"]
            width = parse_float(tags.get("width"), ROAD_WIDTHS[hw]) or ROAD_WIDTHS[hw]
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
                    steps = max(1, int(math.ceil(seg_d / 14.0)))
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
                    "bridge": tags.get("bridge") == "yes",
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
                        "area_m2": round(float(poly.area), 1),
                        "avg_z": round(sample_rel_z(poly.centroid.x, poly.centroid.y), 2),
                        "polygon": coords,
                    })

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
                    "scale": round(float(rng.uniform(0.85, 1.35)), 2),
                    "kind": ["pine", "oak", "cypress"][int(rng.integers(0, 3))],
                })

    max_trees = int(cfg["campus"]["max_trees"])
    # Create union of building footprints (simplified) to avoid placing trees inside buildings
    bldg_union_polys = [Polygon(b["footprint"]).buffer(2.5) for b in buildings]
    bldg_guard = unary_union(bldg_union_polys) if bldg_union_polys else None
    bridge_guard = spine_line.buffer(16.0)

    green_areas = [a for a in areas if a["kind"] == "green" and a["area_m2"] > 120]
    if len(trees) < max_trees and green_areas:
        attempts = 0
        while len(trees) < max_trees and attempts < 4000:
            attempts += 1
            ga = green_areas[int(rng.integers(0, len(green_areas)))]
            poly = Polygon(ga["polygon"])
            minx, miny, maxx, maxy = poly.bounds
            tx = float(rng.uniform(minx, maxx))
            ty = float(rng.uniform(miny, maxy))
            p = Point(tx, ty)
            if not poly.contains(p):
                continue
            if bridge_guard.contains(p):
                continue
            if bldg_guard is not None and bldg_guard.contains(p):
                continue
            if any(math.hypot(tx - t["x"], ty - t["y"]) < 7.5 for t in trees[-120:]):
                continue
            trees.append({
                "x": round(tx, 2),
                "y": round(ty, 2),
                "z": round(sample_rel_z(tx, ty), 2),
                "scale": round(float(rng.uniform(0.75, 1.45)), 2),
                "kind": ["pine", "oak", "cypress", "oak"][int(rng.integers(0, 4))],
            })

    # Write processed JSON files
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    terrain_out = {
        "x_min": round(gx0, 2),
        "x_max": round(gx1, 2),
        "y_min": round(gy0, 2),
        "y_max": round(gy1, 2),
        "step_m": step,
        "nx": len(xs),
        "ny": len(ys),
        "ref_elevation_m": round(ref_z, 2),
        "z_min": round(float(rel_z.min()), 2),
        "z_max": round(float(rel_z.max()), 2),
        "heights": [[round(float(v), 2) for v in row] for row in rel_z],
    }
    bridge_out = {
        "name": "Ponte Pietro Bucci",
        "start": [round(float(spine_start[0]), 2), round(float(spine_start[1]), 2)],
        "end": [round(float(spine_end[0]), 2), round(float(spine_end[1]), 2)],
        "axis": [round(float(axis[0]), 6), round(float(axis[1]), 6)],
        "length_m": round(bridge_len, 2),
        "width_m": float(cfg["campus"]["bridge_width_m"]),
        "upper_clearance_m": float(cfg["campus"]["bridge_upper_deck_clearance_m"]),
        "lower_height_m": float(cfg["campus"]["bridge_lower_deck_height_m"]),
        "profile": bridge_profile,
        "anfiteatro": anfiteatro_poly,
    }
    summary = {
        "origin": cfg["origin"],
        "ref_elevation_m": round(ref_z, 2),
        "terrain_size_m": [round(gx1 - gx0, 1), round(gy1 - gy0, 1)],
        "terrain_relief_m": round(float(rel_z.max() - rel_z.min()), 2),
        "bridge_length_m": round(bridge_len, 1),
        "buildings_total": len(buildings),
        "buildings_by_category": dict(category_counts),
        "roads_total": len(roads),
        "areas_total": len(areas),
        "trees_total": len(trees),
    }

    (OUT_DIR / "terrain.json").write_text(json.dumps(terrain_out), encoding="utf-8")
    (OUT_DIR / "bridge.json").write_text(json.dumps(bridge_out, indent=2), encoding="utf-8")
    (OUT_DIR / "buildings.json").write_text(json.dumps(buildings), encoding="utf-8")
    (OUT_DIR / "roads.json").write_text(json.dumps(roads), encoding="utf-8")
    (OUT_DIR / "areas.json").write_text(json.dumps(areas), encoding="utf-8")
    (OUT_DIR / "trees.json").write_text(json.dumps(trees), encoding="utf-8")
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("[process] Summary:", json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
