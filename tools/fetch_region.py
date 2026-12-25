#!/usr/bin/env python3
"""Standardized repeatable Open-Data region fetcher for UniCal Walk (and any bbox).

Downloads ONLY from open, sanctioned APIs (no Google Earth/Maps scraping):
  - OpenStreetMap (Overpass API): buildings, entrances, highways, parking, sidewalks, landuse, trees
  - AWS / Mapzen Terrarium DEM elevation tiles (z15 default, ~3.7 m/px)
  - Wikimedia Commons geosearch metadata (open geotagged photos)
  - Mapillary v4 image metadata (optional, if MAPILLARY_TOKEN is set in .env or env)

Outputs standardized folder: data/regions/<slug>/
  - region.json
  - osm.json
  - elevation_tiles/*.png
  - elevation_index.json
  - wikimedia.json
  - mapillary.json (when token present)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import re
import time
from datetime import datetime, timezone

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
REGIONS_ROOT = ROOT / "data" / "regions"
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "unical-walk/0.2 (open-data 3D region builder)"
SLUG_RE = re.compile(r"[^a-z0-9_-]+")


def _sanitize_slug(name: str) -> str:
    slug = SLUG_RE.sub("_", name.strip().lower()).strip("_")
    return slug or "region"


def _load_dotenv_token(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if val:
        return val
    env_path = ROOT / ".env"
    if not env_path.exists():
        return ""
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key:
            return v.strip().strip('"').strip("'")
    return ""


def latlon_to_tile(lat: float, lon: float, zoom: int) -> tuple[int, int]:
    lat_rad = math.radians(lat)
    n = 2.0 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return x, y


def fetch_osm(bbox: dict, out_path: pathlib.Path, force: bool = False) -> int:
    if out_path.exists() and not force and out_path.stat().st_size > 2_000:
        data = json.loads(out_path.read_text(encoding="utf-8"))
        return len(data.get("elements", []))

    s, w, n, e = bbox["south"], bbox["west"], bbox["north"], bbox["east"]
    query = f"""
[out:json][timeout:180][bbox:{s},{w},{n},{e}];
(
  way[~"^(building|building:part|highway|landuse|leisure|natural|waterway|amenity|man_made|barrier|area:highway|parking|sidewalk|footway)$"~"."];
  relation[type=multipolygon][~"^(building|building:part|landuse|leisure|natural|waterway|amenity)$"~"."];
  node[name][~"^(amenity|shop|office|tourism|leisure|public_transport|highway|craft|healthcare)$"~"."];
  node[entrance];
  node[natural=tree];
  node[amenity~"^(bench|fountain|bus_station|parking_entrance)$"];
  node[highway=street_lamp];
);
out body;
>;
out skel qt;
""".strip()

    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        for attempt in range(2):
            try:
                r = requests.post(
                    endpoint,
                    data={"data": query},
                    headers={"User-Agent": USER_AGENT},
                    timeout=180,
                )
                r.raise_for_status()
                payload = r.json()
                if "elements" not in payload:
                    raise RuntimeError("Missing elements in Overpass response")
                if "remark" in payload and "runtime error" in str(payload["remark"]).lower():
                    raise RuntimeError(f"Overpass remark: {payload['remark']}")
                out_path.write_text(json.dumps(payload), encoding="utf-8")
                return len(payload["elements"])
            except Exception as exc:
                last_err = exc
                time.sleep(2.5)
    raise RuntimeError(f"Failed to fetch OSM data: {last_err}")


def fetch_elevation_tiles(bbox: dict, region_dir: pathlib.Path, zoom: int = 15, force: bool = False) -> int:
    tiles_dir = region_dir / "elevation_tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    x0, y0 = latlon_to_tile(bbox["north"], bbox["west"], zoom)
    x1, y1 = latlon_to_tile(bbox["south"], bbox["east"], zoom)
    tiles = []
    for tx in range(x0 - 1, x1 + 2):
        for ty in range(y0 - 1, y1 + 2):
            path = tiles_dir / f"{zoom}_{tx}_{ty}.png"
            if not (path.exists() and not force and path.stat().st_size > 500):
                url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{tx}/{ty}.png"
                r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
                r.raise_for_status()
                path.write_bytes(r.content)
                time.sleep(0.1)
            tiles.append({"z": zoom, "x": tx, "y": ty, "file": str(path.relative_to(region_dir))})

    meta = {
        "provider": "aws_terrarium",
        "zoom": zoom,
        "x_min": x0 - 1,
        "x_max": x1 + 1,
        "y_min": y0 - 1,
        "y_max": y1 + 1,
        "tiles": tiles,
    }
    (region_dir / "elevation_index.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return len(tiles)


def fetch_wikimedia(bbox: dict, out_path: pathlib.Path, force: bool = False) -> int:
    if out_path.exists() and not force:
        try:
            data = json.loads(out_path.read_text(encoding="utf-8"))
            return len(data.get("images", []))
        except Exception:
            pass

    center_lat = (bbox["south"] + bbox["north"]) * 0.5
    center_lon = (bbox["west"] + bbox["east"]) * 0.5
    dlat_m = abs(bbox["north"] - bbox["south"]) * 111320.0
    dlon_m = abs(bbox["east"] - bbox["west"]) * 111320.0 * math.cos(math.radians(center_lat))
    radius = int(max(100, min(10000, math.hypot(dlat_m, dlon_m) * 0.55)))

    try:
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "list": "geosearch",
                "gsnamespace": 6,
                "gscoord": f"{center_lat:.6f}|{center_lon:.6f}",
                "gsradius": radius,
                "gslimit": 50,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=25,
        )
        r.raise_for_status()
        items = r.json().get("query", {}).get("geosearch", [])
        payload = {"provider": "wikimedia_commons", "radius_m": radius, "images": items}
    except Exception as exc:
        payload = {"provider": "wikimedia_commons", "radius_m": radius, "images": [], "error": str(exc)}

    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(payload["images"])


def fetch_mapillary(bbox: dict, out_path: pathlib.Path, force: bool = False) -> tuple[int, str]:
    token = _load_dotenv_token("MAPILLARY_TOKEN")
    if not token:
        return 0, "skipped_no_token"
    if out_path.exists() and not force:
        try:
            data = json.loads(out_path.read_text(encoding="utf-8"))
            return len(data.get("data", [])), "cached"
        except Exception:
            pass

    s, w, n, e = bbox["south"], bbox["west"], bbox["north"], bbox["east"]
    try:
        r = requests.get(
            "https://graph.mapillary.com/images",
            params={
                "fields": "id,computed_geometry,compass_angle,captured_at,is_pano",
                "bbox": f"{w:.6f},{s:.6f},{e:.6f},{n:.6f}",
                "limit": 500,
            },
            headers={"Authorization": f"OAuth {token}", "User-Agent": USER_AGENT},
            timeout=30,
        )
        r.raise_for_status()
        payload = r.json()
        out_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return len(payload.get("data", [])), "ok"
    except Exception as exc:
        out_path.write_text(json.dumps({"data": [], "error": str(exc)}), encoding="utf-8")
        return 0, f"error: {exc}"


def fetch_region(
    name: str,
    bbox: dict,
    zoom: int = 15,
    force: bool = False,
) -> dict:
    slug = _sanitize_slug(name)
    s, w, n, e = (float(bbox["south"]), float(bbox["west"]), float(bbox["north"]), float(bbox["east"]))
    if s >= n or w >= e:
        raise ValueError("Invalid bbox: require south < north and west < east")
    clean_bbox = {"south": round(s, 6), "west": round(w, 6), "north": round(n, 6), "east": round(e, 6)}
    origin = {"lat": round((s + n) * 0.5, 6), "lon": round((w + e) * 0.5, 6)}

    region_dir = REGIONS_ROOT / slug
    region_dir.mkdir(parents=True, exist_ok=True)

    osm_count = fetch_osm(clean_bbox, region_dir / "osm.json", force=force)
    dem_count = fetch_elevation_tiles(clean_bbox, region_dir, zoom=zoom, force=force)
    wiki_count = fetch_wikimedia(clean_bbox, region_dir / "wikimedia.json", force=force)
    mly_count, mly_status = fetch_mapillary(clean_bbox, region_dir / "mapillary.json", force=force)

    meta = {
        "name": name,
        "slug": slug,
        "bbox": clean_bbox,
        "origin": origin,
        "zoom": zoom,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "region_dir": str(region_dir.relative_to(ROOT)).replace("\\", "/"),
        "sources": {
            "osm_elements": osm_count,
            "dem_tiles": dem_count,
            "wikimedia_count": wiki_count,
            "mapillary_count": mly_count,
            "mapillary_status": mly_status,
        },
    }
    (region_dir / "region.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", default="", help="Region slug/name (e.g. rende_centro)")
    ap.add_argument("--config", default="", help="Optional project.json path to read name/bbox/zoom")
    ap.add_argument("--south", type=float, default=None)
    ap.add_argument("--west", type=float, default=None)
    ap.add_argument("--north", type=float, default=None)
    ap.add_argument("--east", type=float, default=None)
    ap.add_argument("--zoom", type=int, default=15)
    ap.add_argument("--force", action="store_true", help="Re-download cached files")
    args = ap.parse_args()

    if args.config:
        cfg = json.loads(pathlib.Path(args.config).read_text(encoding="utf-8"))
        name = args.name or cfg.get("name", "region")
        bbox = cfg["bbox"]
        zoom = int(cfg.get("elevation", {}).get("zoom", args.zoom))
    else:
        if None in (args.south, args.west, args.north, args.east):
            ap.error("Provide --config or all of --south, --west, --north, --east")
        name = args.name or "custom_region"
        bbox = {"south": args.south, "west": args.west, "north": args.north, "east": args.east}
        zoom = args.zoom

    result = fetch_region(name, bbox, zoom=zoom, force=args.force)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
