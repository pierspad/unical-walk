#!/usr/bin/env python3
"""Extract evenly spaced keyframes from a walk/drive video and optionally tag them
with interpolated GPS coordinates from a companion .gpx track (e.g. GeoTracker/OSMTracker).

Usage:
  .venv/bin/python3 tools/extract_video_frames.py path/to/video.mp4 --fps 0.5 --out reference/photos/video_frames --gpx track.gpx
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import xml.etree.ElementTree as ET


def parse_gpx(path: pathlib.Path) -> list[tuple[float, float, str]]:
    pts = []
    tree = ET.parse(path)
    root = tree.getroot()
    ns = {"g": root.tag.split("}")[0].strip("{")} if "}" in root.tag else {}
    trkpts = root.findall(".//g:trkpt", ns) if ns else root.findall(".//trkpt")
    for p in trkpts:
        lat = float(p.attrib["lat"])
        lon = float(p.attrib["lon"])
        t_el = p.find("g:time", ns) if ns else p.find("time")
        pts.append((lat, lon, t_el.text if t_el is not None else ""))
    return pts


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video", type=pathlib.Path)
    ap.add_argument("--fps", type=float, default=0.5, help="Frames per second to extract (default: 0.5 = 1 every 2s)")
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("reference/photos/video_frames"))
    ap.add_argument("--gpx", type=pathlib.Path, default=None, help="Optional companion GPX track")
    args = ap.parse_args()

    if not shutil.which("ffmpeg"):
        print("ERROR: ffmpeg not installed.")
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    pattern = str(args.out / "frame_%04d.jpg")
    subprocess.run(["ffmpeg", "-i", str(args.video), "-vf", f"fps={args.fps}", "-q:v", "2", pattern], check=True)

    frames = sorted(p.name for p in args.out.glob("frame_*.jpg"))
    meta = {"video": args.video.name, "fps": args.fps, "frames": []}
    gpx_pts = parse_gpx(args.gpx) if args.gpx and args.gpx.exists() else []
    for idx, name in enumerate(frames):
        entry = {"file": name, "approx_sec": round(idx / args.fps, 2)}
        if gpx_pts:
            gi = min(len(gpx_pts) - 1, int(idx * len(gpx_pts) / max(1, len(frames))))
            entry["lat"], entry["lon"], entry["time"] = gpx_pts[gi]
        meta["frames"].append(entry)

    (args.out / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Extracted {len(frames)} frames -> {args.out} (gpx points: {len(gpx_pts)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
