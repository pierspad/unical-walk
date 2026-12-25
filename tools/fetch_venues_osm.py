#!/usr/bin/env python3
"""Fetch real OpenStreetMap named venue nodes & benches into data/raw/osm_venues.json.

Idempotent: reuses cached file unless --force is passed.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "project.json"
OUT_PATH = ROOT / "data" / "raw" / "osm_venues.json"
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "unical-walk/0.2 (open-data 3D campus builder)"


def fetch_venues(bbox: dict, force: bool = False) -> pathlib.Path:
    if OUT_PATH.exists() and not force and OUT_PATH.stat().st_size > 200:
        data = json.loads(OUT_PATH.read_text(encoding="utf-8"))
        print(f"[venues] Using cached {OUT_PATH.relative_to(ROOT)} ({len(data.get('elements', []))} nodes)")
        return OUT_PATH

    s, w, n, e = bbox["south"], bbox["west"], bbox["north"], bbox["east"]
    query = f"""
[out:json][timeout:60][bbox:{s},{w},{n},{e}];
(
  node[name][~"^(amenity|shop|office|tourism|leisure|public_transport|highway|craft|healthcare)$"~"."];
  node[amenity=bench];
);
out body;
""".strip()

    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        for attempt in range(2):
            try:
                print(f"[venues] Querying {endpoint} (attempt {attempt + 1})...")
                r = requests.post(endpoint, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=60)
                r.raise_for_status()
                payload = r.json()
                if "elements" not in payload:
                    raise RuntimeError("Missing elements in Overpass response")
                OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
                OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[venues] Saved {len(payload['elements'])} nodes -> {OUT_PATH.relative_to(ROOT)}")
                return OUT_PATH
            except Exception as exc:
                last_err = exc
                print(f"[venues] Warning: {exc}")
                time.sleep(2.5)
    raise RuntimeError(f"Failed to fetch OSM venues: {last_err}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    fetch_venues(cfg["bbox"], force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
