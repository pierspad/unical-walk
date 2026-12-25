#!/usr/bin/env python3
"""Download real CC0 1K PBR texture sets (Diffuse, Roughness, Normal) from Poly Haven.

All assets from Poly Haven are CC0 (public domain) and require no API key.
Cached in data/raw/polyhaven/ and copied into data/processed/textures_cc0/.
"""
from __future__ import annotations

import json
import pathlib
import time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "raw" / "polyhaven"
OUT_DIR = ROOT / "data" / "processed" / "textures_cc0"
UA = "unical-walk/0.3 (https://github.com/pierspad/unical-walk)"

# Curated CC0 Poly Haven texture IDs matching UniCal materials
TEXTURE_SLOTS = {
    "concrete": ["concrete_wall_008", "concrete_wall_006", "raw_plank_wall"],
    "asphalt": ["asphalt_02", "asphalt_04", "asphalt_track"],
    "terracotta": ["roof_tiles_14", "clay_roof_tiles_02", "terracotta_tiles"],
    "paving": ["concrete_pavers", "square_concrete_pavers", "paving_stones_01"],
    "grass": ["aerial_grass_rock", "leafy_grass", "forest_ground_01"],
    "stucco_warm": ["plastered_wall_04", "stucco_01", "painted_plaster_wall"],
}


def pick_url(files_json: dict, channel: str, res: str = "1k") -> str | None:
    node = files_json.get(channel, {})
    res_node = node.get(res, {})
    for fmt in ("jpg", "png"):
        if fmt in res_node and "url" in res_node[fmt]:
            return res_node[fmt]["url"]
    return None


def download_file(url: str, dst: pathlib.Path) -> bool:
    if dst.exists() and dst.stat().st_size > 2000:
        return True
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
        r.raise_for_status()
        dst.write_bytes(r.content)
        return True
    except Exception as exc:
        print(f"[polyhaven] download failed {url}: {exc}")
        return False


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Fetch live list of available CC0 textures so fallback works cleanly
    idx_resp = requests.get("https://api.polyhaven.com/assets?t=textures", headers={"User-Agent": UA}, timeout=20)
    idx_resp.raise_for_status()
    all_assets = set(idx_resp.json().keys())

    manifest = {}
    for slot, candidates in TEXTURE_SLOTS.items():
        chosen = next((c for c in candidates if c in all_assets), None)
        if not chosen:
            print(f"[polyhaven] skip slot {slot} (no candidate found)")
            continue

        f_resp = requests.get(f"https://api.polyhaven.com/files/{chosen}", headers={"User-Agent": UA}, timeout=20)
        if f_resp.status_code != 200:
            continue
        files_json = f_resp.json()

        d_url = pick_url(files_json, "Diffuse", "1k")
        r_url = pick_url(files_json, "Rough", "1k")
        n_url = pick_url(files_json, "nor_gl", "1k")
        if not (d_url and r_url and n_url):
            print(f"[polyhaven] incomplete maps for {chosen}")
            continue

        d_path = OUT_DIR / f"{slot}_albedo.jpg"
        r_path = OUT_DIR / f"{slot}_rough.jpg"
        n_path = OUT_DIR / f"{slot}_normal.jpg"
        ok = download_file(d_url, d_path) and download_file(r_url, r_path) and download_file(n_url, n_path)
        if ok:
            manifest[slot] = {
                "polyhaven_id": chosen,
                "license": "CC0",
                "res": "1k",
                "albedo": str(d_path.relative_to(ROOT)),
                "rough": str(r_path.relative_to(ROOT)),
                "normal": str(n_path.relative_to(ROOT)),
            }
            print(f"[polyhaven] OK {slot:12s} <- {chosen} (1K CC0)")
        time.sleep(0.15)

    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[polyhaven] Ready: {len(manifest)} CC0 1K PBR material sets in {OUT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
