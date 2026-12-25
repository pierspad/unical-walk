#!/usr/bin/env python3
"""02 — Smart keyframe extractor for photogrammetry (never modifies original video).

Extracts candidate frames with ffmpeg, scores sharpness (Laplacian variance),
drops blurry/redundant frames using perceptual thumbnail similarity, and aligns
optional GPX or GPS CSV timestamps.

Usage:
  .venv/bin/python3 pipeline/02_extract_keyframes.py \
      data/captures/demacs_pilot/walk.mp4 \
      --out data/pipeline_runs/demacs_pilot/frames \
      --sample-fps 2.0 --min-sharpness 60 --gpx data/captures/demacs_pilot/track.gpx
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def parse_gpx(path: Path) -> list[dict]:
    tree = ET.parse(path)
    root = tree.getroot()
    ns = {"g": root.tag.split("}")[0].strip("{")} if "}" in root.tag else {}
    trkpts = root.findall(".//g:trkpt", ns) if ns else root.findall(".//trkpt")
    out = []
    for p in trkpts:
        lat = float(p.attrib["lat"])
        lon = float(p.attrib["lon"])
        ele_el = p.find("g:ele", ns) if ns else p.find("ele")
        t_el = p.find("g:time", ns) if ns else p.find("time")
        out.append({
            "lat": lat,
            "lon": lon,
            "ele": float(ele_el.text) if ele_el is not None and ele_el.text else None,
            "time": t_el.text if t_el is not None else "",
        })
    return out


def compute_sharpness_and_thumb(img_path: Path) -> tuple[float, np.ndarray]:
    try:
        import cv2  # type: ignore

        gray = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            raise ValueError("cv2 failed")
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        thumb = cv2.resize(gray, (32, 18), interpolation=cv2.INTER_AREA).astype(np.float32)
        return sharp, thumb
    except Exception:
        with Image.open(img_path) as im:
            g = im.convert("L")
            arr = np.asarray(g.resize((min(960, g.width), min(540, g.height))), dtype=np.float32)
            lap = arr[:-2, 1:-1] + arr[2:, 1:-1] + arr[1:-1, :-2] + arr[1:-1, 2:] - 4.0 * arr[1:-1, 1:-1]
            sharp = float(np.var(lap))
            thumb = np.asarray(g.resize((32, 18)), dtype=np.float32)
            return sharp, thumb


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video", type=Path, help="Input video file (read-only)")
    ap.add_argument("--out", type=Path, required=True, help="Output directory for selected keyframes")
    ap.add_argument("--sample-fps", type=float, default=2.0, help="Candidate sampling FPS (default: 2.0)")
    ap.add_argument("--min-sharpness", type=float, default=45.0, help="Minimum Laplacian variance threshold")
    ap.add_argument("--min-diff", type=float, default=8.0, help="Minimum mean pixel diff (0-255) vs previous kept frame")
    ap.add_argument("--max-diff-gap", type=int, default=4, help="Force-keep every Nth candidate even if similar (preserves overlap)")
    ap.add_argument("--gpx", type=Path, default=None, help="Optional companion GPX track")
    ap.add_argument("--jpeg-q", type=int, default=2, help="ffmpeg JPEG quality (1-5, lower is better)")
    args = ap.parse_args()

    if not args.video.is_file():
        print(f"ERROR: video not found: {args.video}")
        return 1
    if not shutil.which("ffmpeg"):
        print("ERROR: ffmpeg is required. Install with: sudo pacman -S ffmpeg")
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    gpx_pts = parse_gpx(args.gpx) if args.gpx and args.gpx.is_file() else []

    with tempfile.TemporaryDirectory(prefix="unical_kf_") as tmpdir:
        tmp = Path(tmpdir)
        pattern = str(tmp / "cand_%06d.jpg")
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-i", str(args.video), "-vf", f"fps={args.sample_fps}", "-q:v", str(args.jpeg_q), pattern],
            check=True,
        )
        candidates = sorted(tmp.glob("cand_*.jpg"))
        kept = []
        rejected_blur = 0
        rejected_dup = 0
        prev_thumb: np.ndarray | None = None
        skipped_since_keep = 0

        for idx, cand in enumerate(candidates):
            sharp, thumb = compute_sharpness_and_thumb(cand)
            if sharp < args.min_sharpness and skipped_since_keep < args.max_diff_gap:
                rejected_blur += 1
                skipped_since_keep += 1
                continue
            diff = float(np.mean(np.abs(thumb - prev_thumb))) if prev_thumb is not None else 999.0
            if prev_thumb is not None and diff < args.min_diff and skipped_since_keep < args.max_diff_gap:
                rejected_dup += 1
                skipped_since_keep += 1
                continue

            out_name = f"kf_{len(kept) + 1:05d}.jpg"
            shutil.copy2(cand, args.out / out_name)
            entry = {
                "file": out_name,
                "candidate_idx": idx,
                "approx_sec": round(idx / args.sample_fps, 3),
                "sharpness": round(sharp, 2),
                "diff_prev": None if prev_thumb is None else round(diff, 2),
                "classification": "observed_frame",
            }
            if gpx_pts:
                gi = min(len(gpx_pts) - 1, int(idx * len(gpx_pts) / max(1, len(candidates))))
                entry["gps_estimated"] = gpx_pts[gi]
            kept.append(entry)
            prev_thumb = thumb
            skipped_since_keep = 0

    manifest = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_video": str(args.video),
        "params": {
            "sample_fps": args.sample_fps,
            "min_sharpness": args.min_sharpness,
            "min_diff": args.min_diff,
            "max_diff_gap": args.max_diff_gap,
        },
        "stats": {
            "candidates": len(candidates),
            "kept": len(kept),
            "rejected_blur": rejected_blur,
            "rejected_redundant": rejected_dup,
            "gpx_points": len(gpx_pts),
        },
        "frames": kept,
    }
    (args.out / "frames_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[02] Kept {len(kept)}/{len(candidates)} frames (blur={rejected_blur}, dup={rejected_dup}) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
