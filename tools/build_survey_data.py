#!/usr/bin/env python3
"""Generate lightweight static JSON for the UniCal Map & 8-Angle Building GUI.

Export mapped features and derived scene estimates into:
  - web/public/survey/survey_data.json  (annotations + per-building progress, NO private photos!)
  - web/public/survey/campus_map.json   (all buildings, roads, walkways, steps, areas, benches, venues, POIs)
"""
from __future__ import annotations

import json
import math
import pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
REF_DIR = ROOT / "reference"
OUT_DIR = ROOT / "web" / "public" / "survey"
ANNOTATIONS_PATH = ROOT / "data" / "ground_truth" / "annotations.json"
RAW_OSM_PATH = ROOT / "data" / "raw" / "osm_unical.json"
BUILDINGS_PATH = ROOT / "data" / "processed" / "buildings.json"
DIRECTORY_PATH = ROOT / "data" / "ground_truth" / "campus_directory.json"
LIDAR_PATH = ROOT / "data" / "ground_truth" / "lidar_heights.json"
ROADS_PATH = ROOT / "data" / "processed" / "roads.json"
AREAS_PATH = ROOT / "data" / "processed" / "areas.json"
BENCHES_PATH = ROOT / "data" / "processed" / "benches.json"
VENUES_PATH = ROOT / "data" / "processed" / "venues.json"
SUMMARY_PATH = ROOT / "data" / "processed" / "summary.json"
BRIDGE_PATH = ROOT / "data" / "processed" / "bridge.json"
MANIFEST_PATH = ROOT / "exports" / "manifest.json"
GEOJSON_PATH = ROOT / "exports" / "campus-review.geojson"
PRIV_BUILDINGS_DIR = REF_DIR / "photos_private" / "buildings"

DIRECTIONS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
EARTH_R = 6378137.0


def load_json(path: pathlib.Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _to_latlon(x: float, y: float, lat0: float, lon0: float) -> tuple[float, float]:
    cos_l = math.cos(math.radians(lat0))
    return (
        lat0 + math.degrees(y / EARTH_R),
        lon0 + math.degrees(x / (EARTH_R * cos_l)),
    )


def _short_label(b: dict) -> str:
    name = (b.get("name") or b.get("ref") or "").strip()
    if name:
        return name
    cat = b.get("category", "")
    if cat == "cubo":
        return f"Cubo ({b.get('id', '')})"
    if cat == "landmark":
        return b.get("landmark_kind", "Landmark").replace("_", " ").title()
    return b.get("id", "Edificio")


def _road_layer_kind(hw: str) -> str:
    if hw == "steps":
        return "steps"
    if hw in ("footway", "path", "cycleway", "pedestrian"):
        return "footway"
    if hw == "service":
        return "service"
    return "road"


def build_campus_map_json() -> dict:
    summary = load_json(SUMMARY_PATH, {})
    origin = summary.get("origin", {"lat": 39.3622, "lon": 16.2260})
    lat0, lon0 = float(origin["lat"]), float(origin["lon"])
    ref_elev = float(summary.get("ref_elevation_m", 193.0))

    buildings_out: list[dict] = []
    seen_bldg_ids: set[str] = set()
    min_lat = 999.0
    max_lat = -999.0
    min_lon = 999.0
    max_lon = -999.0

    def _track_bounds(lo: float, la: float) -> None:
        nonlocal min_lat, max_lat, min_lon, max_lon
        if la < min_lat:
            min_lat = la
        if la > max_lat:
            max_lat = la
        if lo < min_lon:
            min_lon = lo
        if lo > max_lon:
            max_lon = lo

    directory = load_json(DIRECTORY_PATH, {"departments": [], "places": []})
    lidar_raw = load_json(LIDAR_PATH, {})
    lidar_map = lidar_raw.get("buildings", {})

    def _compact_lidar(bid: str) -> dict | None:
        lr = lidar_map.get(bid)
        if not lr:
            return None
        return {
            "dtm_m": lr.get("dtm_median_m"),
            "dsm_m": lr.get("dsm_median_m"),
            "height_m": lr.get("height_m"),
            "iqr_m": lr.get("dsm_iqr_m"),
            "quality": lr.get("quality"),
            "roof": lr.get("roof_hint"),
        }

    cubo_to_dept: dict[str, dict] = {}
    for dept in directory.get("departments", []):
        for code in dept.get("cubi", []):
            cubo_to_dept[str(code).strip().upper()] = {
                "code": dept.get("code", ""),
                "name": dept.get("name", ""),
                "aliases": dept.get("aliases", []),
            }

    raw_osm = load_json(RAW_OSM_PATH, None)
    tags_by_id = {e["type"][0]+str(e["id"]):e.get("tags", {}) for e in (raw_osm or {}).get("elements", [])
                  if e["type"] in ("way", "relation")}
    raw_bldgs = load_json(BUILDINGS_PATH, [])
    for b in raw_bldgs:
        fp = b.get("footprint") or []
        if len(fp) < 3:
            continue
        cx = sum(float(p[0]) for p in fp) / len(fp)
        cy = sum(float(p[1]) for p in fp) / len(fp)
        radius_m = max(math.hypot(float(p[0]) - cx, float(p[1]) - cy) for p in fp)
        clat, clon = _to_latlon(cx, cy, lat0, lon0)
        ring = []
        for p in fp:
            la, lo = _to_latlon(float(p[0]), float(p[1]), lat0, lon0)
            la_r, lo_r = round(la, 5), round(lo, 5)
            _track_bounds(lo_r, la_r)
            ring.append([lo_r, la_r])
        seen_bldg_ids.add(b["id"])
        tags = tags_by_id.get(b["id"], {})
        label = _short_label(b)
        dept_info = cubo_to_dept.get(label.strip().upper())
        rec = {
            "id": b["id"],
            "name": label,
            "category": b.get("category", "context"),
            "role": b.get("cubo_role", ""),
            "department": dept_info["code"] if dept_info else None,
            "dept_full": dept_info["name"] if dept_info else None,
            "lat": round(clat, 6),
            "lon": round(clon, 6),
            "ground_asl_m": round(ref_elev + float(b.get("ground_avg", b.get("base_z", 20.0))), 1),
            "footprint_m": fp,
            "ground_m": b["ground_avg"],
            "height_m": round(float(b.get("height", 0)), 1),
            "height_source": b.get("height_source", "estimated"),
            "levels": round(float(b.get("levels", 2)), 1),
            "osm_levels": tags.get("building:levels"),
            "osm_height": tags.get("height"),
            "radius_m": round(float(radius_m), 1),
            "area_m2": round(float(b.get("area_m2", 0.0)), 1),
            "ring": ring,
        }
        lidar_info = _compact_lidar(b["id"])
        if lidar_info is not None:
            rec["lidar"] = lidar_info
        buildings_out.append(rec)

    # Include any valid non-bridge OSM building way missing from buildings.json (e.g. Residenze Rocchi, Anfiteatro, Consorzio Autolinee)
    if raw_osm:
        osm_nodes = {
            int(e["id"]): (float(e["lon"]), float(e["lat"]))
            for e in raw_osm.get("elements", [])
            if e.get("type") == "node" and "lat" in e and "lon" in e
        }
        for e in raw_osm.get("elements", []):
            if e.get("type") != "way":
                continue
            tags = e.get("tags") or {}
            if "building" not in tags and "building:part" not in tags:
                continue
            bid = f"w{e['id']}"
            if bid in seen_bldg_ids:
                continue
            name_lc = (tags.get("name") or "").lower()
            if "ponte pietro bucci" in name_lc or "ponte p. bucci" in name_lc:
                continue
            coords = [osm_nodes[nid] for nid in e.get("nodes", []) if nid in osm_nodes]
            if len(coords) < 3:
                continue
            if coords[0] == coords[-1]:
                coords = coords[:-1]
            if len(coords) < 3:
                continue
            clon = sum(p[0] for p in coords) / len(coords)
            clat = sum(p[1] for p in coords) / len(coords)
            ring = [[round(p[0], 6), round(p[1], 6)] for p in coords]
            xy = [(math.radians(x-clon)*EARTH_R*math.cos(math.radians(clat)),
                   math.radians(y-clat)*EARTH_R) for x,y in coords]
            area = abs(sum(x*v-y*u for (x,y),(u,v) in zip(xy,xy[1:]+xy[:1])))/2
            for lo, la in ring:
                _track_bounds(lo, la)
            seen_bldg_ids.add(bid)
            rec = {
                "id": bid,
                "name": (tags.get("name") or tags.get("ref") or bid).strip(),
                "category": "landmark" if "anfiteatro" in name_lc or "autolinee" in name_lc else "context",
                "role": "",
                "lat": round(clat, 6),
                "lon": round(clon, 6),
                "ground_asl_m": None,
                "levels": None,
                "height_source": "osm" if tags.get("height") else "estimated",
                "osm_levels": tags.get("building:levels"),
                "osm_height": tags.get("height"),
                "radius_m": round(max(math.hypot((lo-clon)*math.cos(math.radians(clat)), la-clat)
                                     for lo, la in coords) * math.pi * EARTH_R / 180, 1),
                "area_m2": round(area,1),
                "ring": ring,
                "extra_osm": True,
            }
            lidar_info = _compact_lidar(bid)
            if lidar_info is not None:
                rec["lidar"] = lidar_info
            buildings_out.append(rec)

    # ALL real OSM roads, service roads, footways, paths & steps (zero invented items!)
    roads_out: list[dict] = []
    for r in load_json(ROADS_PATH, []):
        pts = r.get("points") or []
        if len(pts) < 2:
            continue
        line_ll = []
        for p in pts:
            la, lo = _to_latlon(float(p[0]), float(p[1]), lat0, lon0)
            line_ll.append([round(lo, 7), round(la, 7)])
        if len(line_ll) < 2:
            continue
        roads_out.append({
            "kind": _road_layer_kind(r.get("highway", "")),
            "name": r.get("name", ""),
            "line": line_ll,
            "id": r["id"], "width": r["width"], "width_source": r.get("width_source"),
            "surface": r.get("surface"), "sidewalk": r.get("sidewalk"),
        })

    # Helper to convert lat/lon -> ENU (x East, y North)
    cos_l0 = math.cos(math.radians(lat0))

    def _to_enu(la: float, lo: float) -> tuple[float, float]:
        return (
            math.radians(lo - lon0) * EARTH_R * cos_l0,
            math.radians(la - lat0) * EARTH_R,
        )

    def _nearest_bldg(la: float, lo: float) -> tuple[dict | None, float]:
        best_b = None
        best_d = 1e9
        vx, vy = _to_enu(la, lo)
        for b in buildings_out:
            bx, by = _to_enu(b["lat"], b["lon"])
            d = math.hypot(vx - bx, vy - by)
            if d < best_d:
                best_d = d
                best_b = b
        return best_b, best_d

    # ALL real OSM areas (parking & plaza are clickable/traceable entities!)
    areas_out: list[dict] = []
    for idx, a in enumerate(load_json(AREAS_PATH, [])):
        poly = a.get("polygon") or []
        if len(poly) < 3:
            continue
        kind = a.get("kind", "green")
        step = 1 if len(poly) <= 24 else max(1, math.ceil(len(poly) / 24))
        dec = [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in poly[::step]]
        if len(dec) < 3:
            continue
        ring = []
        for p in dec:
            la, lo = _to_latlon(float(p[0]), float(p[1]), lat0, lon0)
            ring.append([round(lo, 6), round(la, 6)])

        if kind in ("parking", "plaza"):
            cx = sum(p[0] for p in dec) / len(dec)
            cy = sum(p[1] for p in dec) / len(dec)
            clat, clon = _to_latlon(cx, cy, lat0, lon0)
            radius_m = max(math.hypot(p[0] - cx, p[1] - cy) for p in dec)
            area_m2 = float(a.get("area_m2") or 0.0)
            if area_m2 <= 0:
                area_m2 = abs(sum(x * v - y * u for (x, y), (u, v) in zip(dec, dec[1:] + dec[:1]))) * 0.5
            ground_m = round(float(a.get("avg_z", 18.0)), 2)
            raw_name = str(a.get("name") or "").strip()
            if not raw_name:
                nb, _ = _nearest_bldg(clat, clon)
                prefix = "Piazza" if kind == "plaza" else "Parcheggio"
                raw_name = f"{prefix} presso {nb['name']}" if nb else f"{prefix} {idx + 1}"
            areas_out.append({
                "id": str(a.get("id") or f"{kind}_{idx}"),
                "name": raw_name,
                "kind": kind,
                "entity_type": kind,
                "lat": round(clat, 6),
                "lon": round(clon, 6),
                "ground_m": ground_m,
                "ground_asl_m": round(ref_elev + ground_m, 1),
                "height_m": 0.2,
                "radius_m": round(radius_m, 1),
                "area_m2": round(area_m2, 1),
                "footprint_m": dec,
                "ring": ring,
            })
        else:
            areas_out.append({"kind": kind, "ring": ring})

    # ALL real OSM benches
    benches_out = [
        [round(float(b["lon"]), 6), round(float(b["lat"]), 6)]
        for b in load_json(BENCHES_PATH, [])
    ]

    # ALL real OSM named venues + notable named buildings (cafés, mensas, libraries, offices, etc.)
    venues_out: list[dict] = []
    seen_names: set[str] = set()

    def _make_venue(vid: str, nm: str, kind: str, vlat: float, vlon: float) -> dict:
        traceable = kind != "motorway_junction"
        vx, vy = _to_enu(vlat, vlon)
        nb, dist = _nearest_bldg(vlat, vlon)
        host = nb if (nb and dist <= float(nb.get("radius_m") or 20) + 6.0) else None
        ground_asl = (host or nb or {}).get("ground_asl_m") if (host or nb) else round(ref_elev + 18.0, 1)
        if ground_asl is None:
            ground_asl = round(ref_elev + 18.0, 1)
        ground_m = round(float((host or nb or {}).get("ground_m") or 18.0), 2)
        hs = 6.0  # 12x12m reference box for framing/projection
        rec = {
            "id": vid,
            "name": nm,
            "kind": kind,
            "entity_type": "venue",
            "traceable": traceable,
            "lat": round(vlat, 6),
            "lon": round(vlon, 6),
            "ground_m": ground_m,
            "ground_asl_m": ground_asl,
            "height_m": 6.0,
            "radius_m": 14.0,
            "area_m2": 144.0,
            "footprint_m": [
                [round(vx - hs, 2), round(vy - hs, 2)],
                [round(vx + hs, 2), round(vy - hs, 2)],
                [round(vx + hs, 2), round(vy + hs, 2)],
                [round(vx - hs, 2), round(vy + hs, 2)],
            ],
        }
        if host:
            rec["building_id"] = host["id"]
            rec["building_name"] = host["name"]
        return rec

    for v in load_json(VENUES_PATH, []):
        nm = str(v.get("name", "")).strip()
        if not nm or v.get("kind") in ("platform", "stop_position"):
            continue
        seen_names.add(nm.lower())
        venues_out.append(_make_venue(v["id"], nm, v.get("kind", "place"), float(v["lat"]), float(v["lon"])))
    for b in buildings_out:
        nm = str(b.get("name", "")).strip()
        nm_lc = nm.lower()
        if not nm or nm_lc in seen_names:
            continue
        if any(k in nm_lc for k in ("caf", "bar", "mensa", "ristor", "biblioteca", "aula ", "teatro", "centro sanitario", "farmacia", "residenza", "autolinee", "anfiteatro", "polifunzionale")):
            seen_names.add(nm_lc)
            venues_out.append(_make_venue(b["id"], nm, "building", float(b["lat"]), float(b["lon"])))

    conflicts = []
    gj = load_json(GEOJSON_PATH, None)
    if gj:
        for f in gj.get("features", []):
            props = f.get("properties") or {}
            geom = f.get("geometry") or {}
            if props.get("review") and geom.get("type") == "LineString":
                conflicts.append({
                    "id": props.get("osm", ""),
                    "review": props.get("review", ""),
                    "line": [[round(pt[0], 5), round(pt[1], 5)] for pt in geom["coordinates"]],
                })

    bridge_spine = []
    bdata = load_json(BRIDGE_PATH, None)
    if bdata:
        for row in bdata.get("profile", [])[::3]:
            la, lo = _to_latlon(float(row["x"]), float(row["y"]), lat0, lon0)
            bridge_spine.append([round(lo, 5), round(la, 5)])

    pois_out = []
    manifest = load_json(MANIFEST_PATH, None)
    if manifest:
        for p in manifest.get("pois", []):
            px, _py, pz = p["pos"]
            la, lo = _to_latlon(float(px), float(-pz), lat0, lon0)
            pois_out.append({
                "id": p["id"],
                "label": p["label"],
                "short": p["short"],
                "category": p.get("category", "landmark"),
                "lat": round(la, 6),
                "lon": round(lo, 6),
            })

    return {
        "origin": {"lat": lat0, "lon": lon0},
        "bounds": [
            round(min_lat if min_lat < 900 else 39.3527, 6),
            round(min_lon if min_lon < 900 else 16.2185, 6),
            round(max_lat if max_lat > -900 else 39.3695, 6),
            round(max_lon if max_lon > -900 else 16.2333, 6),
        ],
        "trees": [
            [round(lo, 6), round(la, 6), t.get("source") == "osm", t.get("source","scatter")]
            for t in load_json(ROOT / "data/processed/trees.json", [])
            for la, lo in [_to_latlon(t["x"], t["y"], lat0, lon0)]
        ],
        "buildings": buildings_out,
        "roads": roads_out,
        "areas": areas_out,
        "benches": benches_out,
        "venues": venues_out,
        "bridge": bridge_spine,
        "pois": pois_out,
        "conflicts": conflicts,
        "directory": directory.get("departments", []),
        "lidar_meta": {
            "source": lidar_raw.get("source", "MASE Geoportale Nazionale PST LiDAR"),
            "license": lidar_raw.get("license", "CC BY 4.0"),
            "totals": lidar_raw.get("totals"),
        } if lidar_raw.get("totals") else None,
    }


def _scan_private_building_views() -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    if not PRIV_BUILDINGS_DIR.exists():
        return result
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    for bdir in sorted(PRIV_BUILDINGS_DIR.iterdir()):
        if not bdir.is_dir():
            continue
        bid = bdir.name
        views: dict[str, str] = {}
        for p in sorted(bdir.iterdir()):
            if not p.is_file() or p.suffix.lower() not in exts:
                continue
            name_upper = p.stem.upper()
            matched_dir = None
            for d in sorted(DIRECTIONS, key=len, reverse=True):
                if f"_{d}_" in name_upper or name_upper.endswith(f"_{d}"):
                    matched_dir = d
                    break
            if matched_dir:
                views[matched_dir] = str(p.relative_to(ROOT)).replace("\\", "/")
        if views:
            result[bid] = views
    return result


def generate(include_local_photos: bool = False) -> dict:
    annotations = load_json(ANNOTATIONS_PATH, {"version": "2.0.0", "buildings": {}, "shapes": [], "map_markers": []})
    if "buildings" not in annotations or not isinstance(annotations["buildings"], dict):
        annotations["buildings"] = {}

    local_views = _scan_private_building_views() if include_local_photos else {}
    campus_map = build_campus_map_json()

    progress: dict[str, dict] = {}
    partial_count = 0
    complete_count = 0
    total_lines = 0

    all_ids = set(annotations["buildings"].keys()) | set(local_views.keys())
    for bid in sorted(all_ids):
        bann = annotations["buildings"].get(bid, {})
        views_map = bann.get("views", {}) if isinstance(bann, dict) else {}
        local_map = local_views.get(bid, {})
        views_photo = sorted(set(local_map.keys()) | {d for d, v in views_map.items() if v.get("photo")})
        views_traced = sorted(
            d for d, v in views_map.items()
            if (v.get("lines") and len(v["lines"]) > 0) or (v.get("doors") and len(v["doors"]) > 0)
        )
        lines_n = sum(len(v.get("lines", [])) + len(v.get("doors", [])) for v in views_map.values())
        total_lines += lines_n
        checked = [d for d in views_traced if views_map[d].get("registration", {}).get("status") == "checked"]
        if len(checked) >= 4:
            status = "complete"
            complete_count += 1
        elif views_photo or views_traced or lines_n > 0:
            status = "partial"
            partial_count += 1
        else:
            status = "empty"
        progress[bid] = {
            "views_photo": views_photo,
            "views_traced": views_traced,
            "views_checked": checked,
            "lines_count": lines_n,
            "status": status,
        }

    # Ensure private file paths never leak into static public JSON
    safe_annotations = annotations
    if not include_local_photos:
        safe_buildings = {}
        for bid, bann in annotations.get("buildings", {}).items():
            if not isinstance(bann, dict):
                continue
            safe_views = {}
            for d, v in (bann.get("views") or {}).items():
                if not isinstance(v, dict):
                    continue
                safe_views[d] = {k: val for k, val in v.items() if k != "photo"}
            safe_buildings[bid] = {**bann, "views": safe_views}
        safe_annotations = {
            "version": annotations.get("version", "2.0.0"),
            "updated_at": annotations.get("updated_at", ""),
            "buildings": safe_buildings,
            "surfaces": annotations.get("surfaces", []),
            "shapes": [{k: val for k, val in s.items() if k != "photo"} for s in annotations.get("shapes", [])],
            "map_markers": annotations.get("map_markers", []),
        }

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "local" if include_local_photos else "static",
        "totals": {
            "buildings": len(campus_map["buildings"]),
            "roads": len(campus_map["roads"]),
            "areas": len(campus_map["areas"]),
            "benches": len(campus_map["benches"]),
            "venues": len(campus_map["venues"]),
            "partial": partial_count,
            "complete": complete_count,
            "lines_total": total_lines,
            "pois": len(campus_map["pois"]),
            "conflicts": len(campus_map["conflicts"]),
        },
        "building_progress": progress,
        "annotations": safe_annotations,
    }
    if include_local_photos:
        payload["local_building_views"] = local_views
    return payload


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    static_payload = generate(include_local_photos=False)
    (OUT_DIR / "survey_data.json").write_text(
        json.dumps(static_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    campus_map = build_campus_map_json()
    (OUT_DIR / "campus_map.json").write_text(
        json.dumps(campus_map, ensure_ascii=False),
        encoding="utf-8",
    )
    size_kb = (OUT_DIR / "campus_map.json").stat().st_size / 1024
    print(
        f"[survey-data] campus_map.json {size_kb:.0f} KB "
        f"({len(campus_map['buildings'])} bldgs, {len(campus_map['roads'])} roads, "
        f"{len(campus_map['areas'])} areas, {len(campus_map['benches'])} benches, "
        f"{len(campus_map['venues'])} venues)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
