#!/usr/bin/env python3
"""10 — Dual-use Google Maps 360° Photo Sphere (GPano XMP) & Street View Studio helper.

Commands:
  check-pano <image.jpg>
  tag-pano   <image.jpg> --lat 39.363092 --lon 16.226418 --heading 287 --out <tagged.jpg>
  check-svs  <video.mp4> [--gpx track.gpx]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image


def cmd_check_pano(image: Path) -> int:
    if not image.is_file():
        print(f"ERROR: image not found: {image}")
        return 1
    size_mb = image.stat().st_size / (1024 * 1024)
    with Image.open(image) as im:
        w, h = im.size
        fmt = (im.format or "").upper()
    mp = (w * h) / 1_000_000.0
    ratio = w / h if h else 0.0
    checks = {
        "format_jpeg": fmt == "JPEG",
        "aspect_2_to_1": abs(ratio - 2.0) < 0.02,
        "min_7_5_mp": mp >= 7.5,
        "max_75_mb": size_mb <= 75.0,
    }
    gpano = {}
    if shutil.which("exiftool"):
        r = subprocess.run(
            ["exiftool", "-j", "-ProjectionType", "-UsePanoramaViewer", "-PoseHeadingDegrees", "-GPSLatitude", "-GPSLongitude", str(image)],
            capture_output=True, text=True, check=False,
        )
        if r.stdout.strip().startswith("["):
            gpano = json.loads(r.stdout)[0]
    checks["has_gpano_equirectangular"] = str(gpano.get("ProjectionType", "")).lower() == "equirectangular"
    checks["has_gps"] = gpano.get("GPSLatitude") is not None and gpano.get("GPSLongitude") is not None

    print(f"[10] Photo Sphere check: {image.name} ({w}x{h}, {mp:.2f} MP, {size_mb:.2f} MB, {fmt})")
    for k, ok in checks.items():
        print(f"  {'OK  ' if ok else 'FAIL'} {k}")
    return 0 if all(checks.values()) else 1


def cmd_tag_pano(image: Path, out: Path, lat: float, lon: float, heading: float) -> int:
    if not image.is_file():
        print(f"ERROR: image not found: {image}")
        return 1
    if not shutil.which("exiftool"):
        print("ERROR: exiftool required. Install with: sudo pacman -S perl-image-exiftool")
        return 2
    with Image.open(image) as im:
        w, h = im.size
        if abs((w / h) - 2.0) >= 0.02:
            print(f"WARNING: image ratio is {w/h:.3f} (expected 2.0 equirectangular). Google Maps may reject it.")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.resolve() != image.resolve():
        shutil.copy2(image, out)
    cmd = [
        "exiftool", "-overwrite_original",
        "-XMP-GPano:UsePanoramaViewer=True",
        "-XMP-GPano:ProjectionType=equirectangular",
        f"-XMP-GPano:FullPanoWidthPixels={w}",
        f"-XMP-GPano:FullPanoHeightPixels={h}",
        f"-XMP-GPano:CroppedAreaImageWidthPixels={w}",
        f"-XMP-GPano:CroppedAreaImageHeightPixels={h}",
        "-XMP-GPano:CroppedAreaLeftPixels=0",
        "-XMP-GPano:CroppedAreaTopPixels=0",
        f"-XMP-GPano:PoseHeadingDegrees={heading}",
        f"-GPSLatitude={abs(lat)}",
        f"-GPSLatitudeRef={'N' if lat >= 0 else 'S'}",
        f"-GPSLongitude={abs(lon)}",
        f"-GPSLongitudeRef={'E' if lon >= 0 else 'W'}",
        str(out),
    ]
    subprocess.run(cmd, check=True)
    print(f"[10] Tagged copy written (original untouched) -> {out}")
    return cmd_check_pano(out)


def cmd_check_svs(video: Path, gpx: Path | None) -> int:
    if not video.is_file():
        print(f"ERROR: video not found: {video}")
        return 1
    if not shutil.which("ffprobe"):
        print("ERROR: ffprobe required (comes with ffmpeg).")
        return 2
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video)],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(r.stdout)
    vstream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    fmt = info.get("format", {})
    w = int(vstream.get("width") or 0)
    h = int(vstream.get("height") or 0)
    dur_s = float(fmt.get("duration") or 0.0)
    has_gpx = bool(gpx and gpx.is_file())
    has_camm = any("camm" in str(s.get("codec_tag_string", "")).lower() for s in info.get("streams", []))

    print(f"[10] Street View Studio video check: {video.name} ({w}x{h}, {dur_s:.1f}s)")
    print(f"  {'OK  ' if video.suffix.lower() in {'.mp4', '.mov'} else 'FAIL'} container_mp4_mov ({video.suffix})")
    print(f"  {'OK  ' if w >= 3840 else 'FAIL'} min_4k_width ({w}px)")
    print(f"  {'OK  ' if 120 <= dur_s <= 3600 else 'WARN'} duration_2_to_60_min ({dur_s/60:.1f} min)")
    print(f"  {'OK  ' if (has_gpx or has_camm) else 'FAIL'} telemetry_gpx_or_camm (gpx={has_gpx}, camm={has_camm})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_chk = sub.add_parser("check-pano")
    p_chk.add_argument("image", type=Path)

    p_tag = sub.add_parser("tag-pano")
    p_tag.add_argument("image", type=Path)
    p_tag.add_argument("--out", type=Path, required=True)
    p_tag.add_argument("--lat", type=float, required=True)
    p_tag.add_argument("--lon", type=float, required=True)
    p_tag.add_argument("--heading", type=float, default=0.0)

    p_svs = sub.add_parser("check-svs")
    p_svs.add_argument("video", type=Path)
    p_svs.add_argument("--gpx", type=Path, default=None)

    args = ap.parse_args()
    if args.cmd == "check-pano":
        return cmd_check_pano(args.image)
    if args.cmd == "tag-pano":
        return cmd_tag_pano(args.image, args.out, args.lat, args.lon, args.heading)
    if args.cmd == "check-svs":
        return cmd_check_svs(args.video, args.gpx)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
