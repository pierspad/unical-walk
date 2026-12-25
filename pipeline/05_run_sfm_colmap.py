#!/usr/bin/env python3
"""05 — Reproducible COLMAP/GLOMAP sparse SfM runner (AMD RX 7800 XT / CPU friendly).

Runs feature extraction, matching (sequential for video / exhaustive for photo sets),
and sparse mapping, keeping estimated SfM output separate from GPS/AprilTag-aligned output.

Usage:
  .venv/bin/python3 pipeline/05_run_sfm_colmap.py \
      --images data/pipeline_runs/demacs_pilot/frames \
      --out data/pipeline_runs/demacs_pilot/colmap \
      --calibration data/calibration/android_main_4k.json \
      --matcher sequential
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path


def run(cmd: list[str]) -> None:
    print("[05] $", " ".join(cmd))
    subprocess.run(cmd, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--calibration", type=Path, default=None, help="JSON from 03_calibrate_camera.py")
    ap.add_argument("--matcher", choices=("sequential", "exhaustive"), default="sequential")
    ap.add_argument("--use-glomap", action="store_true", help="Use GLOMAP global mapper instead of COLMAP incremental mapper")
    ap.add_argument("--cpu-only", action="store_true", help="Force CPU SIFT (safe fallback on AMD/Wayland headless)")
    ap.add_argument("--dry-run", action="store_true", help="Print commands without executing")
    args = ap.parse_args()

    colmap_bin = shutil.which("colmap")
    glomap_bin = shutil.which("glomap")
    if not colmap_bin and not args.dry_run:
        print("ERROR: colmap not installed.")
        print("Arch/CachyOS install (no CUDA needed): paru -S colmap")
        return 2
    if args.use_glomap and not glomap_bin and not args.dry_run:
        print("ERROR: glomap not installed (optional fast global mapper).")
        print("Arch/CachyOS install: paru -S glomap")
        return 2

    db = args.out / "database.db"
    sparse_raw = args.out / "sparse_estimated"
    threads = str(max(1, os.cpu_count() or 8))

    extract_cmd = [
        colmap_bin or "colmap",
        "feature_extractor",
        "--database_path", str(db),
        "--image_path", str(args.images),
        "--ImageReader.single_camera", "1",
        "--SiftExtraction.num_threads", threads,
        "--SiftExtraction.use_gpu", "0" if args.cpu_only else "1",
    ]
    if args.calibration and args.calibration.is_file():
        cal = json.loads(args.calibration.read_text(encoding="utf-8"))
        extract_cmd += [
            "--ImageReader.camera_model", cal.get("colmap_model", "OPENCV"),
            "--ImageReader.camera_params", cal["colmap_params_csv"],
        ]
    else:
        extract_cmd += ["--ImageReader.camera_model", "OPENCV"]

    if args.matcher == "sequential":
        match_cmd = [
            colmap_bin or "colmap",
            "sequential_matcher",
            "--database_path", str(db),
            "--SiftMatching.num_threads", threads,
            "--SiftMatching.use_gpu", "0" if args.cpu_only else "1",
            "--SequentialMatching.overlap", "12",
            "--SequentialMatching.loop_detection", "0",
        ]
    else:
        match_cmd = [
            colmap_bin or "colmap",
            "exhaustive_matcher",
            "--database_path", str(db),
            "--SiftMatching.num_threads", threads,
            "--SiftMatching.use_gpu", "0" if args.cpu_only else "1",
        ]

    if args.use_glomap:
        map_cmd = [
            glomap_bin or "glomap",
            "mapper",
            "--database_path", str(db),
            "--image_path", str(args.images),
            "--output_path", str(sparse_raw),
        ]
    else:
        map_cmd = [
            colmap_bin or "colmap",
            "mapper",
            "--database_path", str(db),
            "--image_path", str(args.images),
            "--output_path", str(sparse_raw),
            "--Mapper.num_threads", threads,
        ]

    if args.dry_run:
        for c in (extract_cmd, match_cmd, map_cmd):
            print("[DRY-RUN]", " ".join(c))
        return 0

    args.out.mkdir(parents=True, exist_ok=True)
    sparse_raw.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    run(extract_cmd)
    run(match_cmd)
    run(map_cmd)
    elapsed = round(time.time() - t0, 2)

    meta = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "classification": "estimated_sfm",
        "images_dir": str(args.images),
        "matcher": args.matcher,
        "mapper": "glomap" if args.use_glomap else "colmap",
        "cpu_only": args.cpu_only,
        "calibrated_intrinsics": bool(args.calibration and args.calibration.is_file()),
        "elapsed_s": elapsed,
        "sparse_models": sorted(p.name for p in sparse_raw.iterdir() if p.is_dir()),
    }
    (args.out / "sfm_report.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[05] Sparse SfM complete in {elapsed}s -> {sparse_raw}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
