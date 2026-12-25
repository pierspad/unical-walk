#!/usr/bin/env python3
"""Fetch real OpenStreetMap and AWS Terrarium elevation tiles for UniCal.

Idempotent: cached files in data/raw/ are reused unless --force is passed.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "project.json"
RAW_DIR = ROOT / "data" / "raw"
TILES_DIR = RAW_DIR / "elevation_tiles"

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "unical-walk/0.1 (open-data 3D campus builder)"


def latlon_to_tile(lat: float, lon: float, zoom: int) -> tuple[int, int]:
    lat_rad = math.radians(lat)
    n = 2.0 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return x, y


def fetch_osm(bbox: dict, force: bool = False) -> pathlib.Path:
    out_path = RAW_DIR / "osm_unical.json"
    bounds_path = RAW_DIR / "osm_bounds.json"
    if bounds_path.exists() and json.loads(bounds_path.read_text()) == bbox and out_path.exists() and not force and out_path.stat().st_size > 10_000:
        print(f"[fetch] Using cached OSM data: {out_path} ({out_path.stat().st_size // 1024} KB)")
        return out_path

    s, w, n, e = bbox["south"], bbox["west"], bbox["north"], bbox["east"]
    query = f"""
[out:json][timeout:180][bbox:{s},{w},{n},{e}];
(
  way[~"^(building|building:part|highway|landuse|leisure|natural|waterway|amenity|man_made|barrier|area:highway|parking)$"~"."];
  relation[type=multipolygon][~"^(building|building:part|landuse|leisure|natural|waterway|amenity)$"~"."];
  node[name][~"^(amenity|shop|office|tourism|leisure|public_transport|highway|craft|healthcare)$"~"."];
  node[natural=tree];
  node[amenity~"^(bench|fountain|bus_station)$"];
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
                print(f"[fetch] Querying {endpoint} (attempt {attempt + 1})...")
                r = requests.post(
                    endpoint,
                    data={"data": query},
                    headers={"User-Agent": USER_AGENT},
                    timeout=180,
                )
                r.raise_for_status()
                payload = r.json()
                if "elements" not in payload or not payload["elements"]:
                    raise RuntimeError("Empty Overpass response")
                if "remark" in payload and "runtime error" in payload["remark"].lower():
                    raise RuntimeError(f"Overpass remark: {payload['remark']}")
                RAW_DIR.mkdir(parents=True, exist_ok=True)
                out_path.write_text(json.dumps(payload), encoding="utf-8")
                bounds_path.write_text(json.dumps(bbox))
                print(
                    f"[fetch] Saved {len(payload['elements'])} OSM elements "
                    f"({out_path.stat().st_size // 1024} KB) -> {out_path}"
                )
                return out_path
            except Exception as exc:
                last_err = exc
                print(f"[fetch] Warning: {exc}")
                time.sleep(3)
    raise RuntimeError(f"Failed to fetch OSM data: {last_err}")


def fetch_elevation_tiles(bbox: dict, zoom: int, force: bool = False) -> dict:
    TILES_DIR.mkdir(parents=True, exist_ok=True)
    # Pad by 1 tile on each side so bilinear interpolation near edges never clips
    x0, y0 = latlon_to_tile(bbox["north"], bbox["west"], zoom)
    x1, y1 = latlon_to_tile(bbox["south"], bbox["east"], zoom)
    tiles = []
    for tx in range(x0 - 1, x1 + 2):
        for ty in range(y0 - 1, y1 + 2):
            path = TILES_DIR / f"{zoom}_{tx}_{ty}.png"
            if path.exists() and not force and path.stat().st_size > 1000:
                print(f"[fetch] Cached DEM tile {zoom}/{tx}/{ty}")
            else:
                url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{tx}/{ty}.png"
                print(f"[fetch] Downloading DEM tile {url}")
                r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
                r.raise_for_status()
                path.write_bytes(r.content)
                time.sleep(0.15)
            tiles.append({"z": zoom, "x": tx, "y": ty, "file": str(path.relative_to(ROOT))})

    index_path = RAW_DIR / "elevation_index.json"
    meta = {
        "provider": "aws_terrarium",
        "zoom": zoom,
        "x_min": x0 - 1,
        "x_max": x1 + 1,
        "y_min": y0 - 1,
        "y_max": y1 + 1,
        "tiles": tiles,
    }
    index_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[fetch] Elevation index written ({len(tiles)} tiles) -> {index_path}")
    return meta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="Re-download cached files")
    args = ap.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    fetch_osm(cfg["bbox"], force=args.force)
    fetch_elevation_tiles(cfg["bbox"], cfg["elevation"]["zoom"], force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
