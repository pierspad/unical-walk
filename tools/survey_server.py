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
import pathlib
import re
import shutil
import sys
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_survey_data  # noqa: E402
import fetch_region  # noqa: E402

DIST_DIR = ROOT / "web" / "dist"
ANNOTATIONS_PATH = ROOT / "data" / "ground_truth" / "annotations.json"
PRIV_BUILDINGS_DIR = ROOT / "reference" / "photos_private" / "buildings"
ALLOWED_PHOTO_ROOTS = [
    (ROOT / "reference" / "photos").resolve(),
    (ROOT / "reference" / "photos_private").resolve(),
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
        bucket_idx = int(((az_from_bldg + 22.5) % 360.0) // 45.0)
        direction = DIR_NAMES[bucket_idx]
        az_cam_to_bldg = (az_from_bldg + 180.0) % 360.0
        is_pano = bool(it.get("is_pano"))
        compass = it.get("compass_angle")
        if is_pano or compass is None:
            diff = 0.0
        else:
            diff = abs(((float(compass) - az_cam_to_bldg + 540.0) % 360.0) - 180.0)
            if diff > 65.0:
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

    # Persist matched open photos into annotations.json without overwriting user-pasted private photos!
    if ANNOTATIONS_PATH.exists():
        ann = json.loads(ANNOTATIONS_PATH.read_text(encoding="utf-8"))
    else:
        ann = {"version": "2.0.0", "buildings": {}, "shapes": [], "map_markers": []}
    ann.setdefault("buildings", {})
    b_rec = ann["buildings"].setdefault(building_id, {"views": {}, "levels": None, "notes": ""})
    b_rec.setdefault("views", {})
    for d, info in matched.items():
        existing = b_rec["views"].get(d) or {}
        existing_photo = str(existing.get("photo") or "")
        if existing_photo and "photos_private" in existing_photo:
            continue  # Keep user's Google Earth screenshot!
        b_rec["views"][d] = {
            **existing,
            "photo": info["path"],
            "source": info["source"],
            "pose": {
                **(existing.get("pose") or {}),
                "cam_lat": info["lat"],
                "cam_lon": info["lon"],
                "compass_angle": info["compass_angle"],
                "dist_m": info["dist_m"],
            },
            "lines": existing.get("lines") or [],
            "doors": existing.get("doors") or [],
        }
    ann["updated_at"] = datetime.now(timezone.utc).isoformat()
    ANNOTATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    ANNOTATIONS_PATH.write_text(json.dumps(ann, ensure_ascii=False, indent=2), encoding="utf-8")
    build_survey_data.main()
    return {"ok": True, "building_id": building_id, "matched": matched, "count": len(matched)}


def _delete_building_media(building_id: str) -> dict:
    bid = _clean_id(building_id)
    target = (PRIV_BUILDINGS_DIR / bid).resolve()
    try:
        target.relative_to(PRIV_BUILDINGS_DIR.resolve())
    except ValueError:
        return {"ok": False, "error": "invalid building id"}
    removed = 0
    if target.exists() and target.is_dir():
        removed = sum(1 for p in target.iterdir() if p.is_file())
        shutil.rmtree(target)
    return {"ok": True, "building_id": bid, "removed_files": removed}


class SurveyHandler(BaseHTTPRequestHandler):
    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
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

        if route.startswith("/api/photo/"):
            rel = urllib.parse.unquote(route[len("/api/photo/"):])
            p = _safe_photo_path(rel)
            if p is None:
                self._send_json({"error": "photo not found"}, status=404)
                return
            self._send_file(p)
            return

        if route in ("/", "/survey", "/survey.html"):
            target = DIST_DIR / "survey.html"
            if target.exists():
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
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/building-media":
            qs = urllib.parse.parse_qs(parsed.query)
            bid = (qs.get("id") or [""])[0]
            res = _delete_building_media(bid)
            build_survey_data.main()
            self._send_json(res, status=200 if res.get("ok") else 400)
            return
        self._send_json({"error": "unknown endpoint"}, status=404)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path

        try:
            body = self._read_json()
        except Exception:
            self._send_json({"error": "invalid json"}, status=400)
            return

        if route == "/api/annotations":
            body["updated_at"] = datetime.now(timezone.utc).isoformat()
            ANNOTATIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
            ANNOTATIONS_PATH.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
            build_survey_data.main()
            b_count = len(body.get("buildings", {}))
            l_count = sum(
                len(v.get("lines", [])) + len(v.get("doors", []))
                for b in body.get("buildings", {}).values()
                for v in (b.get("views") or {}).values()
            )
            self._send_json({
                "ok": True,
                "saved": str(ANNOTATIONS_PATH.relative_to(ROOT)),
                "buildings": b_count,
                "lines": l_count,
            })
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
            # Remove previous image for same direction so folder stays clean
            for old in target_dir.glob(f"{bid}_{direction}_*"):
                old.unlink(missing_ok=True)
            filename = f"{bid}_{direction}_h{heading}_t{tilt}{ext}"
            out_path = target_dir / filename
            out_path.write_bytes(blob)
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
