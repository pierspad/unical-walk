#!/usr/bin/env python3
"""Fetch open-licensed reference photos of UniCal / Ponte Pietro Bucci / Cosenza.

Sources:
1. Wikimedia Commons API (no token required, CC/PD licenses).
2. Mapillary Graph API (requires MAPILLARY_TOKEN=MLY|... from mapillary.com/dashboard/developers).

Saves downloaded images into reference/photos/open_wikimedia/ and
reference/photos/open_mapillary/ with metadata JSON for traceability.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import time
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
REF_PHOTOS = ROOT / "reference" / "photos"
UA = "unical-walk/0.2 (https://github.com/pierspad/unical-walk)"


def safe_name(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", s)[:80].strip("_")


def fetch_wikimedia(limit: int = 24) -> int:
    out_dir = REF_PHOTOS / "open_wikimedia"
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "metadata.json"
    existing = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    queries = [
        "Università della Calabria",
        "Ponte Pietro Bucci",
        "Unical Arcavacata",
    ]
    downloaded = 0
    seen_titles = set(existing.keys())

    for q in queries:
        if downloaded >= limit:
            break
        params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": f"filetype:bitmap {q}",
            "gsrnamespace": 6,
            "gsrlimit": 15,
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": 1600,
        }
        try:
            r = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers={"User-Agent": UA}, timeout=25)
            r.raise_for_status()
            pages = r.json().get("query", {}).get("pages", {})
        except Exception as exc:
            print(f"[wikimedia] query '{q}' failed: {exc}")
            continue

        for page in pages.values():
            if downloaded >= limit:
                break
            title = page.get("title", "")
            if not title or title in seen_titles:
                continue
            ii = (page.get("imageinfo") or [{}])[0]
            mime = ii.get("mime", "")
            if mime not in ("image/jpeg", "image/png"):
                continue
            url = ii.get("thumburl") or ii.get("url")
            if not url:
                continue
            w, h = ii.get("width", 0), ii.get("height", 0)
            if w < 640 or h < 420:
                continue
            ext = ".jpg" if mime == "image/jpeg" else ".png"
            fname = safe_name(title.replace("File:", "")) + ext
            fpath = out_dir / fname
            if not fpath.exists():
                try:
                    img_r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
                    img_r.raise_for_status()
                    fpath.write_bytes(img_r.content)
                    time.sleep(0.25)
                except Exception as exc:
                    print(f"[wikimedia] skip {title}: {exc}")
                    continue
            extmeta = ii.get("extmetadata", {})
            existing[title] = {
                "file": fname,
                "url": ii.get("descriptionurl", url),
                "license": (extmeta.get("LicenseShortName") or {}).get("value", "unknown"),
                "artist": (extmeta.get("Artist") or {}).get("value", ""),
                "width": w,
                "height": h,
            }
            seen_titles.add(title)
            downloaded += 1
            print(f"[wikimedia] saved {fname} ({existing[title]['license']})")

    meta_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[wikimedia] total catalogued: {len(existing)}")
    return downloaded


def fetch_mapillary(token: str, limit: int = 40) -> int:
    """Download open street-level photos around UniCal/Ponte Bucci via official Mapillary Graph API."""
    cfg = json.loads((ROOT / "config" / "project.json").read_text(encoding="utf-8"))
    b = cfg["bbox"]
    out_dir = REF_PHOTOS / "open_mapillary"
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "metadata.json"
    existing = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    bbox_str = f"{b['west']},{b['south']},{b['east']},{b['north']}"
    url = "https://graph.mapillary.com/images"
    params = {
        "access_token": token,
        "fields": "id,thumb_2048_url,computed_geometry,compass_angle,captured_at,is_pano",
        "bbox": bbox_str,
        "limit": limit,
    }
    r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    items = r.json().get("data", [])
    print(f"[mapillary] found {len(items)} images in UniCal bbox")
    downloaded = 0
    for item in items:
        iid = str(item.get("id", ""))
        img_url = item.get("thumb_2048_url")
        if not iid or not img_url or iid in existing:
            continue
        fname = f"mly_{iid}.jpg"
        fpath = out_dir / fname
        try:
            ir = requests.get(img_url, headers={"User-Agent": UA}, timeout=30)
            ir.raise_for_status()
            fpath.write_bytes(ir.content)
        except Exception as exc:
            print(f"[mapillary] skip {iid}: {exc}")
            continue
        existing[iid] = {
            "file": fname,
            "geometry": item.get("computed_geometry"),
            "compass_angle": item.get("compass_angle"),
            "captured_at": item.get("captured_at"),
            "is_pano": item.get("is_pano", False),
            "license": "CC BY-SA 4.0 (Mapillary)",
        }
        downloaded += 1
    meta_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    print(f"[mapillary] downloaded {downloaded} new images (total {len(existing)})")
    return downloaded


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


def main() -> int:
    load_dotenv(ROOT / ".env")
    fetch_wikimedia(limit=24)
    token = os.environ.get("MAPILLARY_TOKEN", "").strip()
    if token:
        fetch_mapillary(token, limit=50)
    else:
        print("[mapillary] skipped (set MAPILLARY_TOKEN='MLY|...' to download high-res Mapillary photos automatically)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
