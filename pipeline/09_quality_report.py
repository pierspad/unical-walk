#!/usr/bin/env python3
"""09 — Aggregate quantitative quality report (JSON + Markdown).

Combines:
  - data/pipeline_runs/hardware_report.json
  - data/pipeline_runs/dataset_audit.json
  - data/calibration/*.json
  - data/ground_truth/ground_level_checks.json
  - any segment sfm_report.json / openmvs_report.json / alignment.json

Writes:
  - data/pipeline_runs/quality_report.json
  - data/pipeline_runs/quality_report.md
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "data" / "pipeline_runs"
CAL_DIR = ROOT / "data" / "calibration"
CHECKS_PATH = ROOT / "data" / "ground_truth" / "ground_level_checks.json"


def load_json(path: Path, default=None):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def main() -> int:
    hw = load_json(RUNS_DIR / "hardware_report.json", {})
    audit = load_json(RUNS_DIR / "dataset_audit.json", {})
    checks = load_json(CHECKS_PATH, {"zones": []})
    zones = checks.get("zones", [])

    calibrations = []
    if CAL_DIR.is_dir():
        for p in sorted(CAL_DIR.glob("*.json")):
            c = load_json(p)
            if c:
                calibrations.append({
                    "camera_id": c.get("camera_id", p.stem),
                    "rms_reprojection_error_px": c.get("rms_reprojection_error_px"),
                    "images_used": c.get("images_used"),
                    "resolution": c.get("image_size"),
                })

    segments = []
    if RUNS_DIR.is_dir():
        for d in sorted(RUNS_DIR.iterdir()):
            if not d.is_dir():
                continue
            sfm = load_json(d / "colmap" / "sfm_report.json")
            mvs = load_json(d / "openmvs" / "openmvs_report.json")
            aln = load_json(d / "alignment.json")
            if sfm or mvs or aln:
                segments.append({
                    "segment": d.name,
                    "sfm": sfm,
                    "openmvs": mvs,
                    "alignment_rmse_m": aln.get("rmse_m") if aln else None,
                    "alignment_max_error_m": aln.get("max_error_m") if aln else None,
                })

    by_status = {
        "verified": sum(1 for z in zones if z.get("check_status") == "verified"),
        "partial": sum(1 for z in zones if z.get("check_status") == "partial"),
        "needs_ground_check": sum(1 for z in zones if z.get("check_status") == "needs_ground_check"),
    }
    p0_zones = [z["name"] for z in zones if z.get("capture_priority") == "P0"]
    avg_base = round(sum(z.get("base_score", 0) for z in zones) / max(1, len(zones)), 1)

    report = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "hardware_ready": hw.get("recommendations", {}).get("photogrammetry_ready", False),
        "recommended_backend": hw.get("gpu", {}).get("recommended_backend"),
        "dataset": {
            "mapillary_files": audit.get("mapillary", {}).get("files_on_disk", 0),
            "mapillary_sessions": audit.get("mapillary", {}).get("sessions_total", 0),
            "public_reference_photos": audit.get("references", {}).get("public_reference_total", 0),
            "private_local_photos": audit.get("references", {}).get("private_local_total", 0),
            "android_capture_sessions": len(audit.get("android_captures", {}).get("sessions", [])),
            "findings": audit.get("mapillary", {}).get("findings", []),
        },
        "calibrations": calibrations,
        "coverage": {
            "zones_total": len(zones),
            "avg_base_confidence": avg_base,
            "by_status": by_status,
            "priority_p0_zones": p0_zones,
        },
        "reconstructed_segments": segments,
    }

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    out_json = RUNS_DIR / "quality_report.json"
    out_md = RUNS_DIR / "quality_report.md"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Report Quantitativo Pipeline — `unical-walk`",
        "",
        f"- Generato: `{report['generated_at']}`",
        f"- Hardware pronto per SfM/MVS completo: **{'Sì' if report['hardware_ready'] else 'No (mancano pacchetti core)'}**",
        f"- Backend consigliato: `{report['recommended_backend'] or 'n/a'}`",
        "",
        "## Dataset Sperimentale (osservato)",
        f"- Mapillary su disco: **{report['dataset']['mapillary_files']}** foto in **{report['dataset']['mapillary_sessions']}** sessioni temporali",
        f"- Foto pubbliche `reference/photos/`: **{report['dataset']['public_reference_photos']}**",
        f"- Foto private locali (`reference/photos_private/`): **{report['dataset']['private_local_photos']}**",
        f"- Sessioni Android in `data/captures/`: **{report['dataset']['android_capture_sessions']}**",
        "",
        "## Copertura Ground-Level Checks",
        f"- Zone totali: **{len(zones)}** (media base: **{avg_base}%**)",
        f"- Verificate: **{by_status['verified']}** · Parziali: **{by_status['partial']}** · Da rilevare: **{by_status['needs_ground_check']}**",
        "",
        "### Zone Prioritarie (P0)",
        *[f"- {name}" for name in p0_zones],
        "",
        "## Calibrazioni Fotocamera",
        *([f"- `{c['camera_id']}`: RMS={c['rms_reprojection_error_px']} px ({c['images_used']} immagini)" for c in calibrations] or ["- Nessuna calibrazione completata ancora (usa `03_calibrate_camera.py`)."]),
        "",
        "## Segmenti Ricostruiti",
        *([f"- `{s['segment']}`: RMSE allineamento={s['alignment_rmse_m']} m" for s in segments] or ["- Nessun segmento ricostruito ancora (in attesa di dataset video + COLMAP/OpenMVS)."]),
    ]
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[09] Quality report written -> {out_json.relative_to(ROOT)} & {out_md.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
