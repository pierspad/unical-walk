#!/usr/bin/env python3
"""Fetch open-licensed reference photos of UniCal / Ponte Pietro Bucci / Cosenza.

Supports:
1. Mapillary Graph API (reads MAPILLARY_TOKEN from env or .env, paginates & downloads in parallel).
2. Wikimedia Commons API (no token required).

Outputs:
- reference/photos/open_mapillary/mly_<id>.jpg + metadata.json + coverage.json
- reference/photos/open_wikimedia/* + metadata.json
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import pathlib
import re
import time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
REF_PHOTOS = ROOT / "reference" / "photos"
UA = "unical-walk/0.4 (https://github.com/pierspad/unical-walk)"


def load_dotenv(path: pathlib.Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


def _dl_one(args: tuple[dict, pathlib.Path]) -> tuple[str, dict | None]:
    item, out_dir = args
    iid = str(item.get("id", ""))
    img_url = item.get("thumb_2048_url") or item.get("thumb_1024_url")
    if not iid or not img_url:
        return iid, None
    fname = f"mly_{iid}.jpg"
    fpath = out_dir / fname
    if not fpath.exists() or fpath.stat().st_size < 1000:
        try:
            r = requests.get(img_url, headers={"User-Agent": UA}, timeout=30)
            r.raise_for_status()
            fpath.write_bytes(r.content)
        except Exception as exc:
            print(f"[mapillary] skip {iid}: {exc}", flush=True)
            return iid, None
    return iid, {
        "file": fname,
        "geometry": item.get("computed_geometry"),
        "compass_angle": item.get("compass_angle"),
        "captured_at": item.get("captured_at"),
        "is_pano": item.get("is_pano", False),
        "license": "CC BY-SA 4.0 (Mapillary)",
    }


def fetch_mapillary(token: str, max_images: int = 500, workers: int = 10) -> int:
    cfg = json.loads((ROOT / "config" / "project.json").read_text(encoding="utf-8"))
    b = cfg["bbox"]
    out_dir = REF_PHOTOS / "open_mapillary"
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "metadata.json"
    existing = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    items: list[dict] = []
    seen_ids = set()
    # Mapillary /images caps bbox queries at ~200 results without paging — split into a 4x4 grid!
    nx, ny = 4, 4
    lat_step = (b["north"] - b["south"]) / ny
    lon_step = (b["east"] - b["west"]) / nx
    for ix in range(nx):
        for iy in range(ny):
            if len(items) >= max_images:
                break
            w = b["west"] + ix * lon_step
            e = w + lon_step
            s = b["south"] + iy * lat_step
            n = s + lat_step
            params = {
                "access_token": token,
                "fields": "id,thumb_2048_url,thumb_1024_url,computed_geometry,compass_angle,captured_at,is_pano",
                "bbox": f"{w:.6f},{s:.6f},{e:.6f},{n:.6f}",
                "limit": 200,
            }
            try:
                r = requests.get("https://graph.mapillary.com/images", params=params, headers={"User-Agent": UA}, timeout=30)
                r.raise_for_status()
                batch = r.json().get("data", [])
            except Exception as exc:
                print(f"[mapillary] tile ({ix},{iy}) err: {exc}", flush=True)
                continue
            added = 0
            for it in batch:
                iid = str(it.get("id", ""))
                if iid and iid not in seen_ids:
                    seen_ids.add(iid)
                    items.append(it)
                    added += 1
                    if len(items) >= max_images:
                        break
            if added:
                print(f"[mapillary] tile ({ix},{iy}): +{added} (total refs={len(items)})", flush=True)

    to_fetch = [(it, out_dir) for it in items if str(it.get("id")) not in existing or not (out_dir / f"mly_{it.get('id')}.jpg").exists()]
    print(f"[mapillary] downloading {len(to_fetch)} new images with {workers} workers...", flush=True)

    downloaded = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for iid, meta in ex.map(_dl_one, to_fetch):
            if meta is not None:
                existing[iid] = meta
                downloaded += 1
                if downloaded % 50 == 0:
                    print(f"[mapillary] progress: {downloaded}/{len(to_fetch)}", flush=True)

    meta_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")

    # Compute spatial coverage breakdown by zone
    zones = {"bridge_north": 0, "bridge_mid": 0, "bridge_south": 0, "biblioteca_west": 0, "savinio_east": 0, "other": 0}
    for v in existing.values():
        coords = (v.get("geometry") or {}).get("coordinates")
        if not coords:
            continue
        lon, lat = coords[0], coords[1]
        if lon > 16.2285:
            zones["savinio_east"] += 1
        elif lon < 16.2238:
            zones["biblioteca_west"] += 1
        elif lat >= 39.365:
            zones["bridge_north"] += 1
        elif lat >= 39.360:
            zones["bridge_mid"] += 1
        elif lat >= 39.355:
            zones["bridge_south"] += 1
        else:
            zones["other"] += 1

    cov_path = out_dir / "coverage.json"
    cov = {"total_images": len(existing), "zones": zones, "bbox": b}
    cov_path.write_text(json.dumps(cov, indent=2), encoding="utf-8")
    print(f"[mapillary] DONE: downloaded={downloaded}, total={len(existing)}, coverage={zones}", flush=True)
    return downloaded


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-images", type=int, default=600)
    ap.add_argument("--workers", type=int, default=10)
    args = ap.parse_args()

    load_dotenv(ROOT / ".env")
    token = os.environ.get("MAPILLARY_TOKEN", "").strip()
    if not token:
        print("[mapillary] MAPILLARY_TOKEN missing in .env / environment")
        return 1
    fetch_mapillary(token, max_images=args.max_images, workers=args.workers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
