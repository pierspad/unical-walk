#!/usr/bin/env python3
"""03 — Checkerboard generator & OpenCV camera calibration.

Modes:
  1) Generate printable metric checkerboard (works with stdlib + Pillow, zero extra deps):
     .venv/bin/python3 pipeline/03_calibrate_camera.py --generate-board

  2) Calibrate camera intrinsics from checkerboard photos/frames (requires opencv-python):
     .venv/bin/python3 pipeline/03_calibrate_camera.py \
         --calibrate data/captures/calib_main_cam/ \
         --cols 9 --rows 6 --square-mm 30 \
         --camera-id android_main_4k
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SVG = ROOT / "data" / "calibration" / "checkerboard_9x6_30mm.svg"


def generate_board(cols: int, rows: int, square_mm: float, out_svg: Path) -> None:
    """cols/rows are INNER corners; physical squares = (cols+1) x (rows+1)."""
    sq_x = cols + 1
    sq_y = rows + 1
    margin_mm = 15.0
    board_w_mm = sq_x * square_mm + margin_mm * 2
    board_h_mm = sq_y * square_mm + margin_mm * 2 + 12.0  # footer label space

    # Write exact physical-millimetre SVG for true 100%-scale printing
    rects = []
    for r in range(sq_y):
        for c in range(sq_x):
            if (r + c) % 2 == 0:
                x = margin_mm + c * square_mm
                y = margin_mm + r * square_mm
                rects.append(f'  <rect x="{x:.2f}mm" y="{y:.2f}mm" width="{square_mm:.2f}mm" height="{square_mm:.2f}mm" fill="#000000"/>')

    scale_bar_x = margin_mm
    scale_bar_y = margin_mm + sq_y * square_mm + 4.5
    svg = "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{board_w_mm:.2f}mm" height="{board_h_mm:.2f}mm" viewBox="0 0 {board_w_mm:.2f} {board_h_mm:.2f}">',
        f'  <rect width="100%" height="100%" fill="#ffffff"/>',
        *rects,
        f'  <line x1="{scale_bar_x:.2f}" y1="{scale_bar_y:.2f}" x2="{scale_bar_x + 50:.2f}" y2="{scale_bar_y:.2f}" stroke="#000" stroke-width="0.6"/>',
        f'  <text x="{scale_bar_x:.2f}" y="{scale_bar_y + 4.8:.2f}" font-family="monospace" font-size="3.4" fill="#111">unical-walk checkerboard | inner corners: {cols}x{rows} | square: {square_mm:.1f} mm | PRINT AT 100% (check 50 mm bar)</text>',
        "</svg>",
    ])

    out_svg.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text(svg, encoding="utf-8")

    # Companion PNG preview at 150 DPI
    px_per_mm = 150.0 / 25.4
    img_w = int(round(board_w_mm * px_per_mm))
    img_h = int(round(board_h_mm * px_per_mm))
    im = Image.new("RGB", (img_w, img_h), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    for r in range(sq_y):
        for c in range(sq_x):
            if (r + c) % 2 == 0:
                x0 = int(round((margin_mm + c * square_mm) * px_per_mm))
                y0 = int(round((margin_mm + r * square_mm) * px_per_mm))
                x1 = int(round((margin_mm + (c + 1) * square_mm) * px_per_mm))
                y1 = int(round((margin_mm + (r + 1) * square_mm) * px_per_mm))
                draw.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))
    out_png = out_svg.with_suffix(".png")
    im.save(out_png, dpi=(150, 150))

    print(f"[03] Generated checkerboard SVG: {out_svg.relative_to(ROOT)} ({board_w_mm:.1f}x{board_h_mm:.1f} mm)")
    print(f"[03] Generated checkerboard PNG: {out_png.relative_to(ROOT)} ({img_w}x{img_h} px @ 150 DPI)")
    print("[03] IMPORTANT: Print SVG at 100% scale (no Fit-to-Page) and measure a square with a ruler.")


def calibrate_camera(
    images_dir: Path,
    cols: int,
    rows: int,
    square_mm: float,
    camera_id: str,
    board_type: str = "charuco",
    marker_mm: float = 19.0,
) -> int:
    try:
        import cv2  # type: ignore
        import numpy as np
    except ImportError:
        print("ERROR: OpenCV (cv2) is not installed in .venv.")
        print("Install with: sudo pacman -S python-opencv")
        return 2

    if not images_dir.is_dir():
        print(f"ERROR: directory not found: {images_dir}")
        return 1

    exts = {".jpg", ".jpeg", ".png", ".webp"}
    paths = sorted(p for p in images_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)
    if not paths:
        print(f"ERROR: no calibration images found in {images_dir}")
        return 1

    objpoints = []
    imgpoints = []
    used = []
    img_size = None

    if board_type == "charuco":
        # ChArUco board: (cols+1) x (rows+1) squares (default 10x7 -> 9x6 inner corners)
        aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        board = cv2.aruco.CharucoBoard(
            (cols + 1, rows + 1),
            square_mm / 1000.0,
            marker_mm / 1000.0,
            aruco_dict,
        )
        detector = cv2.aruco.CharucoDetector(board)
        chess_corners_3d = board.getChessboardCorners()
        for p in paths:
            img = cv2.imread(str(p))
            if img is None:
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            img_size = (gray.shape[1], gray.shape[0])
            charuco_corners, charuco_ids, _, _ = detector.detectBoard(gray)
            if charuco_corners is not None and charuco_ids is not None and len(charuco_ids) >= 6:
                ids_flat = charuco_ids.ravel()
                obj_pts = chess_corners_3d[ids_flat].astype(np.float32)
                img_pts = charuco_corners.astype(np.float32)
                objpoints.append(obj_pts)
                imgpoints.append(img_pts)
                used.append(p.name)
    else:
        objp = np.zeros((rows * cols, 3), np.float32)
        objp[:, :2] = np.mgrid[0:cols, 0:rows].T.reshape(-1, 2) * (square_mm / 1000.0)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)
        for p in paths:
            img = cv2.imread(str(p))
            if img is None:
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            img_size = (gray.shape[1], gray.shape[0])
            found, corners = cv2.findChessboardCornersSB(gray, (cols, rows), None)
            if not found:
                found, corners = cv2.findChessboardCorners(gray, (cols, rows), None)
                if found:
                    corners = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), criteria)
            if found:
                objpoints.append(objp)
                imgpoints.append(corners)
                used.append(p.name)

    if len(objpoints) < 6 or img_size is None:
        print(f"ERROR: only {len(objpoints)}/{len(paths)} valid {board_type} views detected (need >= 6, ideal 12-20).")
        return 1

    rms, K, dist, rvecs, tvecs = cv2.calibrateCamera(objpoints, imgpoints, img_size, None, None)
    fx, fy, cx, cy = float(K[0, 0]), float(K[1, 1]), float(K[0, 2]), float(K[1, 2])
    d = dist.ravel().tolist()
    k1, k2, p1, p2 = (d + [0.0, 0.0, 0.0, 0.0])[:4]

    out = {
        "schema_version": "1.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "classification": "observed_calibration",
        "camera_id": camera_id,
        "image_size": {"width": img_size[0], "height": img_size[1]},
        "board": {
            "type": board_type,
            "inner_cols": cols,
            "inner_rows": rows,
            "square_mm": square_mm,
            "marker_mm": marker_mm if board_type == "charuco" else None,
            "dictionary": "DICT_4X4_50" if board_type == "charuco" else None,
        },
        "images_total": len(paths),
        "images_used": len(used),
        "rms_reprojection_error_px": round(float(rms), 5),
        "camera_matrix_K": K.tolist(),
        "distortion_coeffs_opencv": d,
        "colmap_model": "OPENCV",
        "colmap_params": [round(fx, 4), round(fy, 4), round(cx, 4), round(cy, 4), round(k1, 6), round(k2, 6), round(p1, 6), round(p2, 6)],
        "colmap_params_csv": ",".join(f"{v:.6f}" for v in (fx, fy, cx, cy, k1, k2, p1, p2)),
        "used_files": used,
    }
    out_path = ROOT / "data" / "calibration" / f"{camera_id}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[03] Calibrated {camera_id} ({board_type}): RMS={rms:.4f} px using {len(used)}/{len(paths)} frames -> {out_path.relative_to(ROOT)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--generate-board", action="store_true", help="Generate printable metric checkerboard SVG + PNG")
    ap.add_argument("--calibrate", type=Path, default=None, help="Directory with calibration photos/frames")
    ap.add_argument("--board", choices=("charuco", "checkerboard"), default="charuco", help="Board type (default: charuco)")
    ap.add_argument("--cols", type=int, default=9, help="Inner corners horizontally (default: 9)")
    ap.add_argument("--rows", type=int, default=6, help="Inner corners vertically (default: 6)")
    ap.add_argument("--square-mm", type=float, default=25.0, help="Square side in mm (default: 25.0)")
    ap.add_argument("--marker-mm", type=float, default=19.0, help="ChArUco marker side in mm (default: 19.0)")
    ap.add_argument("--out", type=Path, default=DEFAULT_SVG, help="Output SVG path for --generate-board")
    ap.add_argument("--camera-id", type=str, default="android_main_4k", help="Output calibration profile ID")
    args = ap.parse_args()

    if args.generate_board:
        generate_board(args.cols, args.rows, args.square_mm, args.out)
        return 0
    if args.calibrate is not None:
        return calibrate_camera(args.calibrate, args.cols, args.rows, args.square_mm, args.camera_id, args.board, args.marker_mm)

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
