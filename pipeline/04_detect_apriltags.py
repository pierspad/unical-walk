#!/usr/bin/env python3
"""04 — Automatic AprilTag (tag36h11) detector for metric scale & loop anchors.

Usage:
  .venv/bin/python3 pipeline/04_detect_apriltags.py \
      --images data/pipeline_runs/demacs_pilot/frames \
      --calibration data/calibration/android_main_4k.json \
      --tag-size-m 0.16 \
      --out data/pipeline_runs/demacs_pilot/apriltags.json
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--calibration", type=Path, default=None)
    ap.add_argument("--tag-size-m", type=float, default=0.16, help="Black square outer width in metres")
    ap.add_argument("--family", type=str, default="tag36h11")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    try:
        import cv2  # type: ignore
    except ImportError:
        print("ERROR: OpenCV (cv2) is not installed.")
        print("Install with: .venv/bin/pip install opencv-python-headless pupil-apriltags")
        return 2

    use_pupil = False
    detector = None
    try:
        from pupil_apriltags import Detector  # type: ignore

        detector = Detector(families=args.family)
        use_pupil = True
    except ImportError:
        aruco_dict_name = f"DICT_APRILTAG_{args.family.replace('tag', '')}"
        if not hasattr(cv2, "aruco") or not hasattr(cv2.aruco, aruco_dict_name):
            print("ERROR: Neither pupil-apriltags nor cv2.aruco AprilTag support is installed.")
            print("Install with: .venv/bin/pip install pupil-apriltags")
            return 2

    camera_params = None
    if args.calibration and args.calibration.is_file():
        cal = json.loads(args.calibration.read_text(encoding="utf-8"))
        K = cal["camera_matrix_K"]
        camera_params = (float(K[0][0]), float(K[1][1]), float(K[0][2]), float(K[1][2]))

    if not args.images.is_dir():
        print(f"ERROR: image dir not found: {args.images}")
        return 1

    paths = sorted(p for p in args.images.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    detections = []
    seen_ids: set[int] = set()

    for p in paths:
        gray = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            continue
        if use_pupil and detector is not None:
            res = detector.detect(
                gray,
                estimate_tag_pose=camera_params is not None,
                camera_params=camera_params,
                tag_size=args.tag_size_m,
            )
            for d in res:
                seen_ids.add(int(d.tag_id))
                item = {
                    "file": p.name,
                    "tag_id": int(d.tag_id),
                    "center_px": [round(float(d.center[0]), 2), round(float(d.center[1]), 2)],
                    "corners_px": [[round(float(x), 2), round(float(y), 2)] for x, y in d.corners],
                    "decision_margin": round(float(d.decision_margin), 2),
                    "classification": "observed_marker",
                }
                if camera_params is not None and d.pose_t is not None:
                    item["pose_t_m"] = [round(float(v), 5) for v in d.pose_t.ravel()]
                detections.append(item)
        else:
            aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
            params = cv2.aruco.DetectorParameters()
            corners, ids, _ = cv2.aruco.ArucoDetector(aruco_dict, params).detectMarkers(gray)
            if ids is not None:
                for c, tid in zip(corners, ids.ravel()):
                    pts = c[0].tolist()
                    cx = sum(pt[0] for pt in pts) / 4.0
                    cy = sum(pt[1] for pt in pts) / 4.0
                    seen_ids.add(int(tid))
                    detections.append({
                        "file": p.name,
                        "tag_id": int(tid),
                        "center_px": [round(cx, 2), round(cy, 2)],
                        "corners_px": [[round(pt[0], 2), round(pt[1], 2)] for pt in pts],
                        "classification": "observed_marker",
                    })

    report = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "family": args.family,
        "tag_size_m": args.tag_size_m,
        "backend": "pupil_apriltags" if use_pupil else "cv2.aruco",
        "images_scanned": len(paths),
        "detections_total": len(detections),
        "unique_tag_ids": sorted(seen_ids),
        "detections": detections,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[04] Found {len(detections)} detections ({len(seen_ids)} unique IDs) across {len(paths)} frames -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
