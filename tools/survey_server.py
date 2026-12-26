#!/usr/bin/env python3
"""Local Studio API server (http://127.0.0.1:5174, launched alongside 0_start.sh).

Endpoints:
  GET    /api/health                  -> server status & local mode flag
  GET    /api/survey-data             -> annotations + per-building progress + local photo map
  GET    /api/campus-map              -> clickable buildings, bridge spine, POIs, conflicts
  GET    /api/annotations             -> raw data/ground_truth/annotations.json
  GET    /api/photo/<relpath>         -> safe local image serving (gitignored photos)
  POST   /api/annotations             -> save annotations.json & refresh static survey_data.json
  POST   /api/upload-building-view    -> auto-named 8-angle screenshot upload to photos_private/buildings/<id>/
  POST   /api/fetch-region            -> run standardized open-data fetcher (OSM/DEM/Wikimedia/Mapillary)
  DELETE /api/building-media?id=<id>  -> delete raw screenshots for a building after tracing
  POST   /api/cleanup-building        -> same as DELETE /api/building-media
"""
from __future__ import annotations

import base64
import json
import math
import mimetypes
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_survey_data  # noqa: E402
import fetch_region  # noqa: E402
import orbis_video  # noqa: E402

PRIVATE_PAGE = ROOT / "docs" / "privato" / "piano.html"
DIST_DIR = ROOT / "web" / "dist"
ANNOTATIONS_PATH = ROOT / "data" / "ground_truth" / "annotations.json"
PRIV_DIR = ROOT / "reference" / "photos_private"
PRIV_BUILDINGS_DIR = PRIV_DIR / "buildings"
PRIV_UPLOADS_DIR = PRIV_DIR / "uploads"
PHOTO_REVIEW_PATH = PRIV_DIR / "photo_review.json"
ALLOWED_PHOTO_ROOTS = [
    (ROOT / "reference" / "photos").resolve(),
    PRIV_DIR.resolve(),
    (ROOT / "renders").resolve(),
]
SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_-]+")
VALID_DIRS = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"}


def _safe_photo_path(rel_path: str) -> pathlib.Path | None:
    candidate = (ROOT / rel_path).resolve()
    for root in ALLOWED_PHOTO_ROOTS:
        try:
            candidate.relative_to(root)
            if candidate.is_file():
                return candidate
        except ValueError:
            continue
    return None


def _clean_id(raw: str) -> str:
    return SAFE_ID_RE.sub("_", str(raw or "").strip()).strip("_") or "building"


def _normalize_annotations(body: dict) -> dict:
    """Strip local-only photo paths, drop empty placeholders, and sort keys deterministically for GitHub."""
    out = dict(body)
    out["version"] = body.get("version") or "2.0.0"
    out["updated_at"] = datetime.now(timezone.utc).isoformat()

    raw_bldgs = body.get("buildings") if isinstance(body.get("buildings"), dict) else {}
    clean_bldgs: dict[str, dict] = {}
    for bid in sorted(raw_bldgs.keys()):
        bann = raw_bldgs[bid]
        if not isinstance(bann, dict):
            continue
        raw_views = bann.get("views") if isinstance(bann.get("views"), dict) else {}
        clean_views: dict[str, dict] = {}
        ordered_dirs = [d for d in DIR_NAMES if d in raw_views] + sorted(
            d for d in raw_views.keys() if d not in DIR_NAMES
        )
        for d in ordered_dirs:
            v = raw_views[d]
            if not isinstance(v, dict):
                continue
            v_clean = {k: val for k, val in v.items() if k != "photo"}
            has_data = bool(
                v_clean.get("lines")
                or v_clean.get("doors")
                or v_clean.get("windows")
                or v_clean.get("regions")
                or v_clean.get("registration")
                or v_clean.get("confirmed")
                or v_clean.get("occluded")
                or v_clean.get("hiddenRegions")
                or v_clean.get("unposed")
                or (v_clean.get("pose") or {}).get("frame")
                or (v_clean.get("pose") or {}).get("actual")
            )
            if has_data:
                clean_views[d] = v_clean

        has_meta = bool(
            clean_views
            or (bann.get("notes") or "").strip()
            or bann.get("levels") is not None
            or bann.get("levels_verified")
            or bann.get("height_override_m") is not None
            or bann.get("ignore_lidar")
            or bann.get("archetype")
            or bann.get("revisions")
            or bann.get("model3d")
        )
        if not has_meta:
            continue
        entry = {k: val for k, val in bann.items() if k != "views"}
        entry["views"] = clean_views
        clean_bldgs[bid] = entry
    out["buildings"] = clean_bldgs

    if isinstance(body.get("shapes"), list):
        out["shapes"] = [
            {k: val for k, val in s.items() if k != "photo"} if isinstance(s, dict) else s
            for s in body["shapes"]
        ]
    if isinstance(body.get("surfaces"), list):
        out["surfaces"] = body["surfaces"]
    if isinstance(body.get("map_markers"), list):
        out["map_markers"] = body["map_markers"]
    return out


MAP_PHOTOS_DIR = ROOT / "reference" / "photos" / "open_mapillary"
MAP_META_PATH = MAP_PHOTOS_DIR / "metadata.json"
DIR_NAMES = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def _bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial compass bearing from point 1 to point 2 (0=N, 90=E, 180=S, 270=W)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6378137.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp * 0.5) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl * 0.5) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def _match_open_mapillary_views(building_id: str, lat: float, lon: float, radius_m: float = 20.0) -> dict:
    if not MAP_META_PATH.exists():
        return {"ok": True, "matched": {}, "count": 0, "note": "no local mapillary cache"}
    meta = json.loads(MAP_META_PATH.read_text(encoding="utf-8"))
    if isinstance(meta, list):
        items = meta
    else:
        items = list(meta.values())

    max_dist = max(70.0, radius_m + 55.0)
    best_per_dir: dict[str, tuple[float, dict]] = {}

    for it in items:
        fname = it.get("file") or ""
        if not fname:
            continue
        img_path = MAP_PHOTOS_DIR / fname
        if not img_path.is_file():
            continue
        coords = (it.get("geometry") or {}).get("coordinates")
        if not coords or len(coords) < 2:
            continue
        cam_lon, cam_lat = float(coords[0]), float(coords[1])
        dist_m = _haversine_m(lat, lon, cam_lat, cam_lon)
        if dist_m > max_dist or dist_m < 3.0:
            continue
        az_from_bldg = _bearing_deg(lat, lon, cam_lat, cam_lon)
        bucket_idx = int(((az_from_bldg + 180.0 + 22.5) % 360.0) // 45.0)
        direction = DIR_NAMES[bucket_idx]
        az_cam_to_bldg = (az_from_bldg + 180.0) % 360.0
        is_pano = bool(it.get("is_pano"))
        compass = it.get("compass_angle")
        if is_pano or compass is None:
            continue
        diff = abs(((float(compass) - az_cam_to_bldg + 540.0) % 360.0) - 180.0)
        if diff > 30.0:
            continue
        # Favor close photos aimed straight at the building (ideal ~14..55m)
        dist_pen = dist_m if dist_m >= 12.0 else (dist_m + (12.0 - dist_m) * 1.5)
        score = dist_pen + diff * 0.4
        rel = str(img_path.relative_to(ROOT)).replace("\\", "/")
        prev = best_per_dir.get(direction)
        if prev is None or score < prev[0]:
            best_per_dir[direction] = (score, {
                "path": rel,
                "name": fname,
                "dist_m": round(dist_m, 1),
                "compass_angle": round(float(compass), 1) if compass is not None else None,
                "is_pano": is_pano,
                "lat": round(cam_lat, 6),
                "lon": round(cam_lon, 6),
                "source": "mapillary_cc_by_sa",
            })

    matched = {d: info for d, (_s, info) in best_per_dir.items()}

    # The editor merges candidates with its unsaved changes before saving.
    return {"ok": True, "building_id": building_id, "matched": matched, "count": len(matched)}


def _atomic_write_json(path: pathlib.Path, obj: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _load_photo_review() -> dict:
    if not PHOTO_REVIEW_PATH.exists():
        return {"approved": {}, "deleted_ids": []}
    try:
        data = json.loads(PHOTO_REVIEW_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("invalid review state")
        data.setdefault("approved", {})
        data.setdefault("deleted_ids", [])
        return data
    except Exception:
        return {"approved": {}, "deleted_ids": []}


def _save_photo_review(data: dict) -> None:
    _atomic_write_json(PHOTO_REVIEW_PATH, data)


def _nearest_building(buildings: list[dict], lat: float | None, lon: float | None) -> dict | None:
    if lat is None or lon is None or not buildings:
        return None
    best = None
    best_d = 1e9
    for b in buildings:
        blat, blon = b.get("lat"), b.get("lon")
        if blat is None or blon is None:
            continue
        d = _haversine_m(lat, lon, float(blat), float(blon))
        if d < best_d:
            best_d = d
            best = {"id": b["id"], "name": b.get("name", b["id"]), "dist_m": round(d, 1)}
    return best if best and best_d <= 120.0 else None


def _is_within(path: pathlib.Path, root: pathlib.Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _list_local_photos() -> dict:
    review = _load_photo_review()
    approved_map = review.get("approved") or {}
    campus = build_survey_data.build_campus_map_json()
    buildings = campus.get("buildings") or []
    bldg_by_id = {b["id"]: b for b in buildings}
    items: list[dict] = []
    exts = {".jpg", ".jpeg", ".png", ".webp"}

    # 1. Open Mapillary cached photos
    if MAP_META_PATH.exists():
        try:
            raw_meta = json.loads(MAP_META_PATH.read_text(encoding="utf-8"))
        except Exception:
            raw_meta = {}
        pairs = (
            [(str(k), v) for k, v in raw_meta.items()]
            if isinstance(raw_meta, dict)
            else [(str(v.get("id") or v.get("file") or i), v) for i, v in enumerate(raw_meta)]
        )
        for key, it in pairs:
            if not isinstance(it, dict):
                continue
            fname = it.get("file") or ""
            if not fname:
                continue
            img_path = MAP_PHOTOS_DIR / fname
            if not img_path.is_file() or img_path.suffix.lower() not in exts:
                continue
            coords = (it.get("geometry") or {}).get("coordinates")
            cam_lon = float(coords[0]) if coords and len(coords) >= 2 else None
            cam_lat = float(coords[1]) if coords and len(coords) >= 2 else None
            item_id = f"mly:{key}"
            rel = str(img_path.relative_to(ROOT)).replace("\\", "/")
            items.append({
                "id": item_id,
                "scope": "mapillary",
                "path": rel,
                "filename": fname,
                "lat": round(cam_lat, 6) if cam_lat is not None else None,
                "lon": round(cam_lon, 6) if cam_lon is not None else None,
                "compass_angle": round(float(it["compass_angle"]), 1) if it.get("compass_angle") is not None else None,
                "is_pano": bool(it.get("is_pano")),
                "captured_at": it.get("captured_at"),
                "license": it.get("license") or "CC BY-SA 4.0 (Mapillary)",
                "nearest_building": _nearest_building(buildings, cam_lat, cam_lon),
                "status": "approved" if item_id in approved_map else "pending",
            })

    # 2. Private building view captures/uploads
    if PRIV_BUILDINGS_DIR.exists():
        for bdir in sorted(PRIV_BUILDINGS_DIR.iterdir()):
            if not bdir.is_dir():
                continue
            bid = bdir.name
            binfo = bldg_by_id.get(bid)
            for p in sorted(bdir.iterdir()):
                if not p.is_file() or p.suffix.lower() not in exts:
                    continue
                upper = p.stem.upper()
                direction = next((d for d in sorted(VALID_DIRS, key=len, reverse=True) if f"_{d}_" in upper or upper.endswith(f"_{d}")), "")
                item_id = f"bldg:{bid}:{direction}:{p.name}"
                rel = str(p.relative_to(ROOT)).replace("\\", "/")
                items.append({
                    "id": item_id,
                    "scope": "building",
                    "path": rel,
                    "filename": p.name,
                    "building_id": bid,
                    "building_name": (binfo or {}).get("name", bid),
                    "dir": direction,
                    "lat": (binfo or {}).get("lat"),
                    "lon": (binfo or {}).get("lon"),
                    "compass_angle": None,
                    "is_pano": False,
                    "captured_at": None,
                    "license": "Locale / privata",
                    "nearest_building": {"id": bid, "name": (binfo or {}).get("name", bid), "dist_m": 0.0} if binfo else None,
                    "status": "approved" if item_id in approved_map else "pending",
                })

    # 3. User-uploaded photos / 360° panoramas
    uploads_index = PRIV_UPLOADS_DIR / "index.json"
    if uploads_index.exists():
        try:
            u_items = json.loads(uploads_index.read_text(encoding="utf-8"))
        except Exception:
            u_items = []
        if isinstance(u_items, list):
            for it in u_items:
                if not isinstance(it, dict):
                    continue
                rel = str(it.get("path") or "")
                p = _safe_photo_path(rel)
                if p is None or not _is_within(p, PRIV_UPLOADS_DIR):
                    continue
                item_id = str(it.get("id") or f"upload:{p.name}")
                lat = float(it["lat"]) if it.get("lat") is not None else None
                lon = float(it["lon"]) if it.get("lon") is not None else None
                bid = it.get("building_id") or None
                binfo = bldg_by_id.get(bid) if bid else None
                items.append({
                    "id": item_id,
                    "scope": "upload",
                    "path": rel,
                    "filename": p.name,
                    "building_id": bid,
                    "building_name": (binfo or {}).get("name", bid) if bid else None,
                    "dir": it.get("dir") or "",
                    "lat": round(lat, 6) if lat is not None else (binfo or {}).get("lat"),
                    "lon": round(lon, 6) if lon is not None else (binfo or {}).get("lon"),
                    "compass_angle": round(float(it["compass_angle"]), 1) if it.get("compass_angle") is not None else None,
                    "is_pano": bool(it.get("is_pano")),
                    "captured_at": it.get("uploaded_at"),
                    "license": "Proprietaria / caricata localmente",
                    "notes": it.get("notes") or "",
                    "nearest_building": (
                        {"id": bid, "name": (binfo or {}).get("name", bid), "dist_m": 0.0}
                        if binfo else _nearest_building(buildings, lat, lon)
                    ),
                    "status": "approved" if item_id in approved_map else "pending",
                })

    counts = {
        "total": len(items),
        "pending": sum(1 for x in items if x["status"] == "pending"),
        "approved": sum(1 for x in items if x["status"] == "approved"),
        "mapillary": sum(1 for x in items if x["scope"] == "mapillary"),
        "building": sum(1 for x in items if x["scope"] == "building"),
        "upload": sum(1 for x in items if x["scope"] == "upload"),
    }
    return {"ok": True, "counts": counts, "items": items}


def _apply_photo_decision(body: dict) -> tuple[int, dict]:
    action = str(body.get("action") or "").strip().lower()
    item_id = str(body.get("id") or "").strip()
    rel_path = str(body.get("path") or "").strip()
    scope = str(body.get("scope") or "").strip().lower()
    if action not in {"approve", "unapprove", "delete"} or not item_id:
        return 400, {"ok": False, "error": "invalid action or id"}

    review = _load_photo_review()
    if action == "approve":
        review["approved"][item_id] = datetime.now(timezone.utc).isoformat()
        _save_photo_review(review)
        return 200, {"ok": True, "action": "approve", "id": item_id, "status": "approved"}

    if action == "unapprove":
        review["approved"].pop(item_id, None)
        _save_photo_review(review)
        return 200, {"ok": True, "action": "unapprove", "id": item_id, "status": "pending"}

    # action == "delete"
    target = _safe_photo_path(rel_path)
    if target is None:
        return 404, {"ok": False, "error": "photo not found"}
    if not (_is_within(target, MAP_PHOTOS_DIR) or _is_within(target, PRIV_DIR)):
        return 403, {"ok": False, "error": "deletion outside managed local photo folders is forbidden"}

    target.unlink(missing_ok=True)

    # Remove entry from Mapillary metadata.json if applicable
    if scope == "mapillary" and item_id.startswith("mly:") and MAP_META_PATH.exists():
        mkey = item_id[len("mly:"):]
        try:
            raw_meta = json.loads(MAP_META_PATH.read_text(encoding="utf-8"))
            if isinstance(raw_meta, dict) and mkey in raw_meta:
                raw_meta.pop(mkey, None)
                _atomic_write_json(MAP_META_PATH, raw_meta)
            elif isinstance(raw_meta, list):
                filtered = [v for v in raw_meta if not (isinstance(v, dict) and str(v.get("id") or v.get("file") or "") == mkey)]
                if len(filtered) != len(raw_meta):
                    _atomic_write_json(MAP_META_PATH, filtered)
        except Exception:
            pass

    # Remove entry from private uploads index.json if applicable
    uploads_index = PRIV_UPLOADS_DIR / "index.json"
    if scope == "upload" and uploads_index.exists():
        try:
            u_items = json.loads(uploads_index.read_text(encoding="utf-8"))
            if isinstance(u_items, list):
                filtered = [v for v in u_items if not (isinstance(v, dict) and (v.get("id") == item_id or v.get("path") == rel_path))]
                if len(filtered) != len(u_items):
                    _atomic_write_json(uploads_index, filtered)
        except Exception:
            pass

    # Detach photo reference from annotations.json while preserving traced lines and doors
    ann_changed = False
    if ANNOTATIONS_PATH.exists():
        try:
            ann = json.loads(ANNOTATIONS_PATH.read_text(encoding="utf-8"))
            for brec in (ann.get("buildings") or {}).values():
                if not isinstance(brec, dict):
                    continue
                for vrec in (brec.get("views") or {}).values():
                    if isinstance(vrec, dict) and vrec.get("photo") == rel_path:
                        vrec.pop("photo", None)
                        ann_changed = True
            if ann_changed:
                _atomic_write_json(ANNOTATIONS_PATH, ann)
                build_survey_data.main()
        except Exception:
            pass

    if scope == "building" and not ann_changed:
        build_survey_data.main()

    review["approved"].pop(item_id, None)
    if item_id not in review["deleted_ids"]:
        review["deleted_ids"].append(item_id)
    _save_photo_review(review)
    return 200, {"ok": True, "action": "delete", "id": item_id, "deleted_file": rel_path}


def _upload_local_photo(body: dict) -> tuple[int, dict]:
    data_url = str(body.get("data_url") or "")
    if "," not in data_url:
        return 400, {"ok": False, "error": "missing data_url"}
    header, b64 = data_url.split(",", 1)
    h_lc = header.lower()
    if "png" in h_lc:
        ext = ".png"
    elif "webp" in h_lc:
        ext = ".webp"
    else:
        ext = ".jpg"
    try:
        blob = base64.b64decode(b64)
    except Exception:
        return 400, {"ok": False, "error": "invalid base64 image"}
    if not blob:
        return 400, {"ok": False, "error": "empty image"}

    raw_name = str(body.get("filename") or "photo")
    stem = pathlib.Path(raw_name).stem
    safe_stem = SAFE_ID_RE.sub("_", stem).strip("_")[:48] or "photo"
    bid_raw = str(body.get("building_id") or "").strip()
    bid = _clean_id(bid_raw) if bid_raw else ""
    direction = str(body.get("dir") or "").upper()
    is_pano = bool(body.get("is_pano"))
    now_iso = datetime.now(timezone.utc).isoformat()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")

    if bid and direction in VALID_DIRS:
        target_dir = PRIV_BUILDINGS_DIR / bid
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{bid}_{direction}_manual{ext}"
        out_path = target_dir / filename
        tmp = out_path.with_suffix(".tmp")
        tmp.write_bytes(blob)
        tmp.replace(out_path)
        for old in target_dir.glob(f"{bid}_{direction}_*"):
            if old != out_path and old.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                old.unlink(missing_ok=True)
        rel = str(out_path.relative_to(ROOT)).replace("\\", "/")
        build_survey_data.main()
        item = {
            "id": f"bldg:{bid}:{direction}:{filename}",
            "scope": "building",
            "path": rel,
            "filename": filename,
            "building_id": bid,
            "dir": direction,
            "is_pano": is_pano,
            "license": "Locale / privata",
            "status": "pending",
        }
        return 200, {"ok": True, "path": rel, "item": item}

    PRIV_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    tag = "360" if is_pano else "img"
    filename = f"{stamp}_{tag}_{safe_stem}{ext}"
    out_path = PRIV_UPLOADS_DIR / filename
    tmp = out_path.with_suffix(".tmp")
    tmp.write_bytes(blob)
    tmp.replace(out_path)
    rel = str(out_path.relative_to(ROOT)).replace("\\", "/")

    def _opt_float(val):
        try:
            return round(float(val), 6) if val not in (None, "") else None
        except Exception:
            return None

    item_id = f"upload:{filename}"
    entry = {
        "id": item_id,
        "path": rel,
        "filename": filename,
        "is_pano": is_pano,
        "building_id": bid or None,
        "dir": direction if direction in VALID_DIRS else "",
        "lat": _opt_float(body.get("lat")),
        "lon": _opt_float(body.get("lon")),
        "compass_angle": _opt_float(body.get("compass_angle")),
        "notes": str(body.get("notes") or "")[:300],
        "uploaded_at": now_iso,
    }
    uploads_index = PRIV_UPLOADS_DIR / "index.json"
    existing = []
    if uploads_index.exists():
        try:
            loaded = json.loads(uploads_index.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = loaded
        except Exception:
            existing = []
    existing.append(entry)
    _atomic_write_json(uploads_index, existing)
    return 200, {
        "ok": True,
        "path": rel,
        "item": {
            **entry,
            "scope": "upload",
            "license": "Proprietaria / caricata localmente",
            "status": "pending",
        },
    }


def _delete_building_media(building_id: str, direction: str | None = None) -> dict:
    if not building_id or _clean_id(building_id) != building_id or (direction is not None and direction not in VALID_DIRS):
        return {"ok": False, "error": "invalid building or direction"}
    target = PRIV_BUILDINGS_DIR / building_id
    if target.is_symlink():
        return {"ok": False, "error": "invalid folder"}
    removed = 0
    directions = [direction] if direction else VALID_DIRS
    for d in directions:
        for path in target.glob(f"{building_id}_{d}_*"):
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                path.unlink()
                removed += 1
    # A Mapillary file can belong to several views. Only detach its reference.
    if ANNOTATIONS_PATH.exists():
        ann = json.loads(ANNOTATIONS_PATH.read_text())
        views = ann.get("buildings", {}).get(building_id, {}).get("views", {})
        for d in directions:
            if d in views:
                views[d].pop("photo", None)
        ANNOTATIONS_PATH.write_text(json.dumps(ann, ensure_ascii=False, indent=2))
    return {"ok": True, "building_id": building_id, "removed_files": removed}


class SurveyHandler(BaseHTTPRequestHandler):
    def _private_access(self) -> bool:
        # Only a browser running under the Studio user's Linux account.
        port = self.server.server_port
        if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return False
        if self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin"):
            return False
        if not PRIVATE_PAGE.is_file() or self.client_address[0] != "127.0.0.1":
            return False
        pair = [f"0100007F:{p:04X}" for p in (self.client_address[1], port)]
        try:
            with open("/proc/net/tcp") as table:
                return any(row[1:3] == pair and row[3] == "01" and row[7] == str(os.getuid())
                           for row in map(str.split, table))
        except OSError:
            return False

    def _private_html(self, data: bytes, standalone=False) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if standalone:
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _local_origin(self) -> bool:
        origin = self.headers.get("Origin")
        return origin is None or bool(re.fullmatch(r"http://(?:localhost|127\.0\.0\.1)(?::[0-9]+)?", origin))

    def _cors(self) -> None:
        if self._local_origin() and self.headers.get("Origin"):
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, obj: dict, status: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: pathlib.Path, content_type: str | None = None) -> None:
        ctype = content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path

        if route == "/api/health":
            self._send_json({"ok": True, "mode": "local", "port": 5174})
            return

        if route == "/api/survey-data":
            self._send_json(build_survey_data.generate(include_local_photos=True))
            return

        if route == "/api/campus-map":
            self._send_json(build_survey_data.build_campus_map_json())
            return

        if route == "/api/annotations":
            if ANNOTATIONS_PATH.exists():
                self._send_json(json.loads(ANNOTATIONS_PATH.read_text(encoding="utf-8")))
            else:
                self._send_json({"version": "2.0.0", "buildings": {}, "shapes": [], "map_markers": []})
            return

        if route == "/api/local-photos":
            if not self._local_origin():
                self.send_error(403)
                return
            self._send_json(_list_local_photos())
            return

        if route.startswith("/api/photo/"):
            rel = urllib.parse.unquote(route[len("/api/photo/"):])
            p = _safe_photo_path(rel)
            if p is None:
                self._send_json({"error": "photo not found"}, status=404)
                return
            self._send_file(p)
            return

        if route == "/piano":
            if self._private_access():
                self._private_html(PRIVATE_PAGE.read_bytes(), standalone=True)
            else:
                self.send_error(404)
            return

        if route in ("/", "/survey", "/survey.html"):
            target = DIST_DIR / "survey.html"
            if target.exists():
                if self._private_access():
                    tag = b'<span class="brand">UniCal</span>'
                    link = b'<a href="/piano" target="_blank" rel="noopener" class="icon-btn">Piano locale</a>'
                    self._private_html(target.read_bytes().replace(tag, link, 1))
                else:
                    self._send_file(target, "text/html; charset=utf-8")
                return
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:5173/unical-walk/survey.html?api=http://127.0.0.1:5174")
            self.end_headers()
            return

        rel_asset = route.lstrip("/")
        if rel_asset.startswith("unical-walk/"):
            rel_asset = rel_asset[len("unical-walk/"):]
        asset_path = (DIST_DIR / rel_asset).resolve()
        try:
            asset_path.relative_to(DIST_DIR.resolve())
            if asset_path.is_file():
                self._send_file(asset_path)
                return
        except ValueError:
            pass

        self._send_json({"error": "not found"}, status=404)

    def do_DELETE(self) -> None:
        if not self._local_origin():
            self.send_error(403)
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/building-media":
            qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            bid = (qs.get("id") or [""])[0]
            res = _delete_building_media(bid, qs.get("dir", [None])[0])
            build_survey_data.main()
            self._send_json(res, status=200 if res.get("ok") else 400)
            return
        self._send_json({"error": "unknown endpoint"}, status=404)

    def do_POST(self) -> None:
        if not self._local_origin():
            self.send_error(403)
            return
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path

        try:
            body = self._read_json()
        except Exception:
            self._send_json({"error": "invalid json"}, status=400)
            return

        if route == "/api/orbis-video":
            if self.headers.get_content_type() != "application/json":
                self._send_json({"error": "Richiesto JSON"}, status=400)
                return
            try:
                result = orbis_video.request(body)
            except ImportError:
                self._send_json({"error": "Installa OpenCV e NumPy per analizzare i video"}, status=503)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
            except Exception:
                self._send_json({"error": "Controlla video e CSV della sessione OrbisCam"}, status=400)
            else:
                self._send_json(result)
            return

        if route == "/api/annotations":
            clean_body = _normalize_annotations(body)
            ANNOTATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
            ANNOTATIONS_PATH.write_text(json.dumps(clean_body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            build_survey_data.main()
            b_count = len(clean_body.get("buildings", {}))
            l_count = sum(
                len(v.get("lines", [])) + len(v.get("doors", [])) + len(v.get("windows", []))
                for b in clean_body.get("buildings", {}).values()
                for v in (b.get("views") or {}).values()
            )
            self._send_json({
                "ok": True,
                "saved": str(ANNOTATIONS_PATH.relative_to(ROOT)),
                "buildings": b_count,
                "lines": l_count,
            })
            return

        if route == "/api/capture-earth-views":
            bid = _clean_id(body.get("building_id", ""))
            raw_views = body.get("views")
            if not isinstance(raw_views, list) or not (1 <= len(raw_views) <= 8):
                self._send_json({"ok": False, "error": "views must be a list of 1..8 items"}, status=400)
                return
            try:
                delay_ms = max(0, min(15000, int(body.get("delay_ms", 2000))))
            except Exception:
                delay_ms = 2000

            clean_views = []
            for item in raw_views:
                if not isinstance(item, dict):
                    continue
                direction = str(item.get("dir", "")).upper()
                url = str(item.get("earth_url", ""))
                if direction not in VALID_DIRS or not url.startswith("https://earth.google.com/web/@"):
                    self._send_json({"ok": False, "error": f"invalid view entry for {direction}"}, status=400)
                    return
                clean_views.append({
                    "dir": direction,
                    "heading_deg": round(float(item.get("heading_deg", 0)), 1),
                    "tilt_deg": round(float(item.get("tilt_deg", 60)), 1),
                    "earth_url": url,
                })

            worker = ROOT / "web" / "tools" / "capture_earth.mjs"
            if not worker.is_file():
                self._send_json({"ok": False, "error": "capture_earth.mjs not found"}, status=500)
                return

            out_dir = PRIV_BUILDINGS_DIR / bid
            profile_dir = PRIV_DIR / ".earth_profile"
            out_dir.mkdir(parents=True, exist_ok=True)
            profile_dir.mkdir(parents=True, exist_ok=True)

            job = {
                "outDir": str(out_dir),
                "profileDir": str(profile_dir),
                "buildingId": bid,
                "delayMs": delay_ms,
                "views": clean_views,
            }

            try:
                proc = subprocess.Popen(
                    ["node", str(worker)],
                    cwd=str(ROOT),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )
            except Exception as exc:
                self._send_json({"ok": False, "error": f"failed to launch worker: {exc}"}, status=500)
                return

            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            captured = 0
            worker_error = None
            disconnected = False

            try:
                if proc.stdin is not None:
                    proc.stdin.write(json.dumps(job))
                    proc.stdin.close()
                if proc.stdout is not None:
                    for raw_line in proc.stdout:
                        line = raw_line.strip()
                        if not line:
                            continue
                        try:
                            ev = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if ev.get("event") == "captured" and ev.get("filename"):
                            rel_path = str((out_dir / ev["filename"]).relative_to(ROOT)).replace("\\", "/")
                            ev["path"] = rel_path
                            captured += 1
                        elif ev.get("event") == "error":
                            worker_error = ev.get("error") or "capture failed"
                        self.wfile.write((json.dumps(ev) + "\n").encode("utf-8"))
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                disconnected = True
                try:
                    proc.terminate()
                except Exception:
                    pass
            finally:
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                        proc.wait(timeout=5)
                    except Exception:
                        pass

            stderr_out = ""
            if proc.stderr is not None:
                try:
                    stderr_out = proc.stderr.read().strip()
                except Exception:
                    pass

            if captured > 0:
                try:
                    build_survey_data.main()
                except Exception as exc:
                    sys.stderr.write(f"[studio-api] build_survey_data error: {exc}\n")

            if not disconnected:
                try:
                    if proc.returncode == 0 and not worker_error:
                        final = {"event": "done", "ok": True, "captured": captured}
                    else:
                        msg = worker_error or stderr_out or f"worker exited with code {proc.returncode}"
                        final = {"event": "error", "ok": False, "captured": captured, "error": msg[:400]}
                    self.wfile.write((json.dumps(final) + "\n").encode("utf-8"))
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            return

        if route == "/api/upload-building-view":
            bid = _clean_id(body.get("building_id", ""))
            direction = str(body.get("dir", "N")).upper()
            if direction not in VALID_DIRS:
                self._send_json({"error": f"invalid direction {direction}"}, status=400)
                return
            heading = int(round(float(body.get("heading_deg", 0))))
            tilt = int(round(float(body.get("tilt_deg", 60))))
            dist_m = round(float(body.get("dist_m", 80)), 1)
            alt_m = round(float(body.get("alt_m", 210)), 1)
            lat = round(float(body.get("lat", 0)), 6)
            lon = round(float(body.get("lon", 0)), 6)
            data_url = str(body.get("data_url", ""))
            if "," not in data_url:
                self._send_json({"error": "missing data_url"}, status=400)
                return
            header, b64 = data_url.split(",", 1)
            ext = ".jpg" if "jpeg" in header.lower() or "jpg" in header.lower() else ".png"
            blob = base64.b64decode(b64)

            target_dir = PRIV_BUILDINGS_DIR / bid
            target_dir.mkdir(parents=True, exist_ok=True)
            if body.get("only_empty") and any(target_dir.glob(f"{bid}_{direction}_*")):
                self._send_json({"error": "Vista già occupata"}, status=409)
                return
            filename = f"{bid}_{direction}_h{heading}_t{tilt}{ext}"
            out_path = target_dir / filename
            temp = out_path.with_suffix(".tmp")
            temp.write_bytes(blob)
            temp.replace(out_path)
            for old in target_dir.glob(f"{bid}_{direction}_*"):
                if old != out_path and old.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                    old.unlink(missing_ok=True)
            rel = str(out_path.relative_to(ROOT)).replace("\\", "/")
            build_survey_data.main()
            self._send_json({
                "ok": True,
                "path": rel,
                "name": filename,
                "size_kb": round(len(blob) / 1024, 1),
                "pose": {
                    "lat": lat,
                    "lon": lon,
                    "alt_m": alt_m,
                    "dist_m": dist_m,
                    "heading_deg": heading,
                    "tilt_deg": tilt,
                },
            })
            return

        if route == "/api/cleanup-building":
            bid = str(body.get("building_id", ""))
            res = _delete_building_media(bid)
            build_survey_data.main()
            self._send_json(res, status=200 if res.get("ok") else 400)
            return

        if route == "/api/auto-acquire-views":
            bid = _clean_id(body.get("building_id", ""))
            try:
                lat = float(body["lat"])
                lon = float(body["lon"])
                radius_m = float(body.get("radius_m", 20.0))
            except Exception:
                self._send_json({"ok": False, "error": "invalid lat/lon"}, status=400)
                return
            res = _match_open_mapillary_views(bid, lat, lon, radius_m)
            self._send_json(res)
            return

        if route == "/api/local-photos/decision":
            status, res = _apply_photo_decision(body)
            self._send_json(res, status=status)
            return

        if route == "/api/local-photos/upload":
            status, res = _upload_local_photo(body)
            self._send_json(res, status=status)
            return

        if route == "/api/fetch-region":
            name = str(body.get("name") or "custom_region").strip()
            bbox = body.get("bbox") or {}
            try:
                s, w, n, e = float(bbox["south"]), float(bbox["west"]), float(bbox["north"]), float(bbox["east"])
            except Exception:
                self._send_json({"error": "invalid bbox fields"}, status=400)
                return
            if s >= n or w >= e:
                self._send_json({"error": "bbox must satisfy south < north and west < east"}, status=400)
                return
            if (n - s) > 0.15 or (e - w) > 0.15:
                self._send_json({"error": "bbox too large (max 0.15 deg span)"}, status=400)
                return
            try:
                res = fetch_region.fetch_region(name, {"south": s, "west": w, "north": n, "east": e})
                self._send_json({"ok": True, **res})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=500)
            return

        self._send_json({"error": "unknown endpoint"}, status=404)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[studio-api] {fmt % args}\n")


def main() -> int:
    port = 5174
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass
    build_survey_data.main()
    server = ThreadingHTTPServer(("127.0.0.1", port), SurveyHandler)
    print(f"[studio-api] Ready at http://127.0.0.1:{port} (local read/write enabled)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[studio-api] Stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
