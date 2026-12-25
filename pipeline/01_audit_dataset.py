#!/usr/bin/env python3
"""01 — Read-only experimental dataset & temporal sync audit.

Analyzes existing datasets WITHOUT modifying any original file:
  - reference/photos/open_mapillary/  (dict-keyed metadata.json, sessions, GPS bbox, EXIF, sharpness)
  - reference/photos/01..12/          (curated reference sets)
  - reference/photos_private/         (counts only; paths kept local)
  - data/captures/<session>/          (Android videos, GPX/IMU/GPS CSV logs, clock sync checks)

Writes:
  data/pipeline_runs/dataset_audit.json
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "data" / "pipeline_runs" / "dataset_audit.json"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi"}


def laplacian_variance_np(img_path: Path, max_side: int = 800) -> float | None:
    try:
        with Image.open(img_path) as im:
            im = im.convert("L")
            w, h = im.size
            if max(w, h) > max_side:
                s = max_side / max(w, h)
                im = im.resize((max(16, int(w * s)), max(16, int(h * s))))
            arr = np.asarray(im, dtype=np.float32)
        if arr.shape[0] < 4 or arr.shape[1] < 4:
            return None
        lap = (
            arr[:-2, 1:-1]
            + arr[2:, 1:-1]
            + arr[1:-1, :-2]
            + arr[1:-1, 2:]
            - 4.0 * arr[1:-1, 1:-1]
        )
        return round(float(np.var(lap)), 2)
    except Exception:
        return None


def probe_exif_sample(paths: list[Path]) -> dict:
    if not paths or not shutil.which("exiftool"):
        return {"tool_available": bool(shutil.which("exiftool")), "sampled": 0, "with_camera_model": 0, "with_focal": 0, "with_gps": 0}
    sample = [str(p) for p in paths[:20]]
    try:
        r = subprocess.run(
            ["exiftool", "-j", "-Make", "-Model", "-FocalLength", "-GPSLatitude", "-GPSLongitude", "-ProjectionType", *sample],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        items = json.loads(r.stdout) if r.stdout.strip().startswith("[") else []
    except Exception:
        items = []
    return {
        "tool_available": True,
        "sampled": len(items),
        "with_camera_model": sum(1 for x in items if x.get("Make") or x.get("Model")),
        "with_focal": sum(1 for x in items if x.get("FocalLength")),
        "with_gps": sum(1 for x in items if x.get("GPSLatitude") is not None),
        "with_gpano_projection": sum(1 for x in items if x.get("ProjectionType")),
    }


def audit_mapillary() -> dict:
    mly_dir = ROOT / "reference" / "photos" / "open_mapillary"
    meta_path = mly_dir / "metadata.json"
    if not meta_path.exists():
        return {"present": False, "metadata_count": 0}

    raw = json.loads(meta_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        items = list(raw.values())
        meta_format = "dict_by_id"
    elif isinstance(raw, list):
        items = raw
        meta_format = "list"
    else:
        items = []
        meta_format = type(raw).__name__

    present_files: list[Path] = []
    lats, lons, timestamps = [], [], []
    panos = 0
    for it in items:
        fname = it.get("file")
        if fname:
            fp = mly_dir / fname
            if fp.is_file():
                present_files.append(fp)
        coords = (it.get("computed_geometry") or it.get("geometry") or {}).get("coordinates")
        if coords and len(coords) >= 2:
            lons.append(float(coords[0]))
            lats.append(float(coords[1]))
        ts = it.get("captured_at")
        if ts is not None:
            timestamps.append(int(ts))
        if it.get("is_pano"):
            panos += 1

    # Temporal session segmentation (gap > 10 minutes = new session)
    timestamps.sort()
    sessions = []
    if timestamps:
        cur = [timestamps[0]]
        for t in timestamps[1:]:
            if t - cur[-1] > 600_000:
                sessions.append(cur)
                cur = [t]
            else:
                cur.append(t)
        sessions.append(cur)

    session_summaries = []
    for idx, s in enumerate(sorted(sessions, key=len, reverse=True), start=1):
        t0 = dt.datetime.fromtimestamp(s[0] / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        dur_s = round((s[-1] - s[0]) / 1000.0, 1)
        dts = [(s[j + 1] - s[j]) / 1000.0 for j in range(len(s) - 1)]
        med_dt = round(sorted(dts)[len(dts) // 2], 2) if dts else 0.0
        session_summaries.append({
            "session": idx,
            "images": len(s),
            "start_utc": t0,
            "duration_s": dur_s,
            "median_dt_s": med_dt,
        })

    # Sample image resolutions and sharpness proxy
    res_counter: Counter[str] = Counter()
    sharp_vals: list[float] = []
    sample_step = max(1, len(present_files) // 40)
    sampled_paths = present_files[::sample_step][:40]
    for fp in sampled_paths:
        try:
            with Image.open(fp) as im:
                res_counter[f"{im.size[0]}x{im.size[1]}"] += 1
        except Exception:
            pass
        sv = laplacian_variance_np(fp)
        if sv is not None:
            sharp_vals.append(sv)

    exif_info = probe_exif_sample(sampled_paths)
    cov_path = mly_dir / "coverage.json"
    coverage = json.loads(cov_path.read_text(encoding="utf-8")) if cov_path.exists() else None

    findings = []
    if exif_info["sampled"] > 0 and exif_info["with_camera_model"] == 0:
        findings.append("EXIF stripped: Make/Model/FocalLength assenti nei JPG Mapillary — COLMAP dovrà stimare intrinseche (meno preciso di calibrazione OpenCV su video grezzo).")
    if panos == 0:
        findings.append("0 foto sferiche 360° (is_pano=false) nel dataset Mapillary attuale.")
    if session_summaries and session_summaries[0]["median_dt_s"] >= 2.0:
        findings.append("Campionamento sparso (~2.2–4.9 s tra fotogrammi): ottimo per copertura/texture di riferimento, insufficiente da solo per dense MVS continua lungo tutto il campus.")
    if coverage and coverage.get("zones", {}).get("bridge_north", 0) == 0:
        findings.append("Zona bridge_north ha 0 immagini Mapillary: priorità alta per acquisizione sul campo.")

    return {
        "present": True,
        "metadata_format": meta_format,
        "metadata_count": len(items),
        "files_on_disk": len(present_files),
        "panoramas_360": panos,
        "gps_bbox": {
            "south": round(min(lats), 6),
            "north": round(max(lats), 6),
            "west": round(min(lons), 6),
            "east": round(max(lons), 6),
        } if lats and lons else None,
        "sessions_total": len(session_summaries),
        "sessions": session_summaries,
        "sampled_resolutions": dict(res_counter.most_common(8)),
        "sampled_sharpness_laplacian_var": {
            "samples": len(sharp_vals),
            "min": round(min(sharp_vals), 1) if sharp_vals else None,
            "median": round(float(np.median(sharp_vals)), 1) if sharp_vals else None,
            "max": round(max(sharp_vals), 1) if sharp_vals else None,
        },
        "exif_sample": exif_info,
        "coverage_zones": coverage.get("zones") if coverage else None,
        "findings": findings,
    }


def audit_reference_folders() -> dict:
    ref_photos = ROOT / "reference" / "photos"
    folders = {}
    total = 0
    if ref_photos.exists():
        for d in sorted(ref_photos.iterdir()):
            if not d.is_dir() or d.name == "open_mapillary":
                continue
            cnt = sum(1 for f in d.rglob("*") if f.is_file() and f.suffix.lower() in IMAGE_EXTS)
            folders[d.name] = cnt
            total += cnt

    priv_dir = ROOT / "reference" / "photos_private"
    priv_total = 0
    priv_groups: dict[str, int] = {}
    if priv_dir.exists():
        for d in sorted(priv_dir.iterdir()):
            if d.is_dir():
                c = sum(1 for f in d.rglob("*") if f.is_file() and f.suffix.lower() in IMAGE_EXTS)
                priv_groups[d.name] = c
                priv_total += c

    gt_path = ROOT / "data" / "ground_truth" / "unical_measurements.json"
    gt = json.loads(gt_path.read_text(encoding="utf-8")) if gt_path.exists() else {}
    return {
        "public_reference_total": total,
        "public_reference_folders": folders,
        "private_local_total": priv_total,
        "private_local_groups": priv_groups,
        "ground_truth_probes_count": len(gt.get("probes_asl_m", {})),
        "lidar_coverage_at_unical": gt.get("lidar_status", {}).get("coverage_at_unical", False),
    }


def ffprobe_video(path: Path) -> dict:
    if not shutil.which("ffprobe"):
        return {"file": path.name, "size_mb": round(path.stat().st_size / (1024 * 1024), 2)}
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        info = json.loads(r.stdout)
        vstream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
        fmt = info.get("format", {})
        return {
            "file": path.name,
            "size_mb": round(path.stat().st_size / (1024 * 1024), 2),
            "duration_s": round(float(fmt.get("duration", 0) or 0), 2),
            "width": vstream.get("width"),
            "height": vstream.get("height"),
            "codec": vstream.get("codec_name"),
            "r_frame_rate": vstream.get("r_frame_rate"),
            "streams_count": len(info.get("streams", [])),
        }
    except Exception:
        return {"file": path.name, "size_mb": round(path.stat().st_size / (1024 * 1024), 2), "probe_error": True}


def inspect_csv_timestamps(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8", errors="ignore", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            rows = 0
            timestamps = []
            ts_idx = next((i for i, h in enumerate(header)
                           if any(k in h.lower() for k in ("time", "ts", "stamp", "epoch"))), None)
            unit = header[ts_idx].lower().strip() if ts_idx is not None else ""
            for row in reader:
                rows += 1
                if ts_idx is not None and ts_idx < len(row):
                    try:
                        value = int(row[ts_idx]) if unit.endswith("_ns") else float(row[ts_idx])
                        if math.isfinite(value):
                            timestamps.append(value)
                    except (ValueError, OverflowError):
                        pass
        rate_hz = span_s = max_gap_ms = None
        non_increasing = 0
        if len(timestamps) >= 2:
            first = timestamps[0]
            scale = next((v for suffix, v in (("_ns",1e9), ("_us",1e6), ("_ms",1e3), ("_s",1))
                          if unit.endswith(suffix)), 1e9 if first > 1e15 else 1e3 if first > 1e12 else 1)
            gaps = np.diff(timestamps) / scale
            non_increasing = int(np.sum(gaps <= 0))
            max_gap_ms = round(float(np.max(gaps))*1000, 3)
            span = (timestamps[-1] - first) / scale
            if span > 0:
                rate_hz = round((len(timestamps) - 1) / span, 2)
                span_s = round(span, 4)
        return {
            "file": path.name,
            "columns": header[:10],
            "rows": rows,
            "invalid_timestamps": rows - len(timestamps),
            "non_increasing": non_increasing,
            "max_gap_ms": max_gap_ms,
            "estimated_span_s": span_s,
            "estimated_rate_hz": rate_hz,
        }
    except Exception:
        return {"file": path.name, "error": True}


def audit_android_captures() -> dict:
    cap_dir = ROOT / "data" / "captures"
    if not cap_dir.exists():
        return {"present": False, "sessions": [], "hint": "Copia qui le acquisizioni Android in data/captures/<nome_sessione>/ (gitignored)."}

    sessions = []
    dirs = [d for d in cap_dir.iterdir() if d.is_dir() and not d.name.startswith(".")
            and d.name not in {"orbiscam_calib", "orbiscam_sessions"}]
    legacy = cap_dir / "orbiscam_sessions"
    if legacy.is_dir():
        dirs.extend(d for d in legacy.iterdir() if d.is_dir() and not d.name.startswith("."))
    for d in sorted(dirs):
        try:
            meta = json.loads((d/"session_meta.json").read_text())
            if not isinstance(meta, dict):
                meta = {}
        except (OSError, ValueError):
            meta = {}
        videos = [ffprobe_video(p) for p in sorted(d.rglob("*")) if p.is_file() and p.suffix.lower() in VIDEO_EXTS]
        gpx_files = [p.name for p in sorted(d.rglob("*.gpx"))]
        csv_logs = [inspect_csv_timestamps(p) for p in sorted(d.rglob("*.csv"))]
        images = sum(1 for p in d.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
        sessions.append({
            "name": d.name,
            "camera_clock": meta.get("camera_clock", "unknown"),
            "video_start_source": meta.get("video_start_source"),
            "camera_results": meta.get("camera_result_count"),
            "videos": videos,
            "gpx_files": gpx_files,
            "csv_logs": csv_logs,
            "images": images,
        })
    return {"present": True, "sessions_count": len(sessions), "sessions": sessions}


def main() -> int:
    mapillary = audit_mapillary()
    refs = audit_reference_folders()
    captures = audit_android_captures()

    report = {
        "schema_version": "1.0.0",
        "generated_at": datetime_now(),
        "classification": {
            "observed": "conteggi file, metadata, timestamp, risoluzioni, sharpness campionata, EXIF, probe video/CSV",
            "estimated": "session segmentation (gap > 10 min), stima frequenza Hz da colonne timestamp",
        },
        "mapillary": mapillary,
        "references": refs,
        "android_captures": captures,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== [01] Dataset & Sync Audit (read-only) ===")
    print(f"Mapillary : {mapillary.get('files_on_disk', 0)}/{mapillary.get('metadata_count', 0)} files | {mapillary.get('sessions_total', 0)} sessions | format={mapillary.get('metadata_format', 'n/a')}")
    print(f"EXIF      : {mapillary.get('exif_sample', {}).get('with_camera_model', 0)}/{mapillary.get('exif_sample', {}).get('sampled', 0)} with camera model")
    print(f"Refs pub  : {refs['public_reference_total']} images | Private local: {refs['private_local_total']} images | GT probes: {refs['ground_truth_probes_count']}")
    print(f"Captures  : {len(captures.get('sessions', []))} Android sessions in data/captures/")
    print(f"Saved     : {OUT_PATH.relative_to(ROOT)}")
    return 0


def datetime_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


if __name__ == "__main__":
    raise SystemExit(main())
