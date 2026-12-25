#!/usr/bin/env python3
"""Generate exact-millimetre A4 printable calibration & AprilTag kit (300 DPI PDF + PNG + SVG).

Outputs to: data/calibration/print_kit_a4/
  - A4_00_checkerboard_9x6_25mm.pdf / .png / .svg  (A4 Landscape 297x210 mm, 25 mm squares)
  - A4_01_apriltag_id00.pdf / .png ... A4_08_apriltag_id07.pdf / .png  (A4 Portrait, 160 mm tag36h11)
  - A4_unical_print_kit_ALL.pdf  (combined 9-page PDF ready to print at 100% scale!)
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "calibration" / "print_kit_a4"
DPI = 300
MM_TO_PX = DPI / 25.4


def mm(val: float) -> int:
    return int(round(val * MM_TO_PX))


def load_font(size_pt: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/usr/share/fonts/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for c in candidates:
        if Path(c).is_file():
            return ImageFont.truetype(c, size=int(round(size_pt * DPI / 72.0)))
    return ImageFont.load_default()


def draw_scale_bar(draw: ImageDraw.ImageDraw, x_mm: float, y_mm: float, font) -> None:
    x0 = mm(x_mm)
    x1 = mm(x_mm + 50.0)
    y = mm(y_mm)
    draw.line([(x0, y), (x1, y)], fill=(0, 0, 0), width=max(4, mm(0.8)))
    for tick_mm in (0, 10, 20, 30, 40, 50):
        tx = mm(x_mm + tick_mm)
        th = mm(3.2 if tick_mm in (0, 50) else 2.0)
        draw.line([(tx, y - th), (tx, y + th)], fill=(0, 0, 0), width=max(3, mm(0.5)))
    draw.text((x1 + mm(4), y - mm(2.8)), "50 mm — controlla col righello", fill=(30, 30, 30), font=font)


def generate_checkerboard_a4(cols: int = 9, rows: int = 6, square_mm: float = 25.0) -> Image.Image:
    # A4 Landscape: 297 x 210 mm
    page_w_mm, page_h_mm = 297.0, 210.0
    sq_x, sq_y = cols + 1, rows + 1
    board_w_mm = sq_x * square_mm
    board_h_mm = sq_y * square_mm
    ox_mm = (page_w_mm - board_w_mm) / 2.0
    oy_mm = 13.0

    im = Image.new("RGB", (mm(page_w_mm), mm(page_h_mm)), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    f_title = load_font(12, bold=True)
    f_small = load_font(9, bold=False)

    # Outer crop guide
    draw.rectangle(
        [mm(ox_mm - 2), mm(oy_mm - 2), mm(ox_mm + board_w_mm + 2), mm(oy_mm + board_h_mm + 2)],
        outline=(180, 180, 180),
        width=max(2, mm(0.25)),
    )
    for r in range(sq_y):
        for c in range(sq_x):
            if (r + c) % 2 == 0:
                draw.rectangle(
                    [
                        mm(ox_mm + c * square_mm),
                        mm(oy_mm + r * square_mm),
                        mm(ox_mm + (c + 1) * square_mm),
                        mm(oy_mm + (r + 1) * square_mm),
                    ],
                    fill=(0, 0, 0),
                )

    draw.text(
        (mm(ox_mm), mm(oy_mm + board_h_mm + 5.5)),
        f"STAMPA AL 100% (NO ADATTA ALLA PAGINA) · Scacchiera {cols}×{rows} angoli interni · quadrati {square_mm:.0f} mm",
        fill=(0, 0, 0),
        font=f_title,
    )
    draw_scale_bar(draw, ox_mm, oy_mm + board_h_mm + 14.5, f_small)

    # Save exact-mm SVG as well
    rects = []
    for r in range(sq_y):
        for c in range(sq_x):
            if (r + c) % 2 == 0:
                x = ox_mm + c * square_mm
                y = oy_mm + r * square_mm
                rects.append(f'  <rect x="{x:.2f}mm" y="{y:.2f}mm" width="{square_mm:.2f}mm" height="{square_mm:.2f}mm" fill="#000"/>')
    svg = "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{page_w_mm}mm" height="{page_h_mm}mm" viewBox="0 0 {page_w_mm} {page_h_mm}">',
        '  <rect width="100%" height="100%" fill="#fff"/>',
        *rects,
        f'  <text x="{ox_mm:.2f}" y="{oy_mm + board_h_mm + 9:.2f}" font-family="sans-serif" font-size="4.2" font-weight="bold">STAMPA AL 100% (NO ADATTA) · {cols}x{rows} angoli interni · quadrati {square_mm:.0f} mm</text>',
        f'  <line x1="{ox_mm:.2f}" y1="{oy_mm + board_h_mm + 14.5:.2f}" x2="{ox_mm + 50:.2f}" y2="{oy_mm + board_h_mm + 14.5:.2f}" stroke="#000" stroke-width="0.8"/>',
        f'  <text x="{ox_mm + 54:.2f}" y="{oy_mm + board_h_mm + 15.8:.2f}" font-family="sans-serif" font-size="3.4">50 mm</text>',
        "</svg>",
    ])
    (OUT_DIR / "A4_00_checkerboard_9x6_25mm.svg").write_text(svg, encoding="utf-8")
    im.save(OUT_DIR / "A4_00_checkerboard_9x6_25mm.png", dpi=(DPI, DPI))
    im.save(OUT_DIR / "A4_00_checkerboard_9x6_25mm.pdf", "PDF", resolution=DPI)
    return im


def generate_apriltag_a4(tag_id: int, tag_mm: float = 160.0) -> Image.Image:
    # A4 Portrait: 210 x 297 mm
    page_w_mm, page_h_mm = 210.0, 297.0
    im = Image.new("RGB", (mm(page_w_mm), mm(page_h_mm)), (255, 255, 255))
    draw = ImageDraw.Draw(im)

    f_title = load_font(18, bold=True)
    f_sub = load_font(11, bold=False)
    f_small = load_font(9, bold=False)

    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    tag_px = mm(tag_mm)
    raw = np.zeros((tag_px, tag_px), dtype=np.uint8)
    cv2.aruco.generateImageMarker(aruco_dict, tag_id, tag_px, raw, 1)
    tag_img = Image.fromarray(raw).convert("RGB")

    ox_mm = (page_w_mm - tag_mm) / 2.0
    oy_mm = 48.0

    # Quiet zone thin border for easy cutting / taping
    draw.rectangle(
        [mm(ox_mm - 12), mm(oy_mm - 12), mm(ox_mm + tag_mm + 12), mm(oy_mm + tag_mm + 12)],
        outline=(190, 190, 190),
        width=max(2, mm(0.3)),
    )
    im.paste(tag_img, (mm(ox_mm), mm(oy_mm)))

    draw.text((mm(25), mm(18)), f"APRILTAG  tag36h11  ·  ID {tag_id:02d}", fill=(0, 0, 0), font=f_title)
    draw.text((mm(25), mm(28)), f"Lato quadrato nero esterno: {tag_mm:.0f} mm (0.160 m) — STAMPA AL 100%", fill=(60, 60, 60), font=f_sub)

    draw.text((mm(25), mm(oy_mm + tag_mm + 24)), "Istruzioni rapide sul campo:", fill=(0, 0, 0), font=load_font(11, bold=True))
    draw.text((mm(25), mm(oy_mm + tag_mm + 32)), "1. Incolla su cartoncino rigido o fissa bene in piano (no pieghe / no riflessi).", fill=(40, 40, 40), font=f_sub)
    draw.text((mm(25), mm(oy_mm + tag_mm + 39)), "2. Piazza almeno 2 tag per zona (es. DeMaCS, Ponte Coperto).", fill=(40, 40, 40), font=f_sub)
    draw.text((mm(25), mm(oy_mm + tag_mm + 46)), "3. Misura col metro la distanza tra i centri e dilla a voce nel video.", fill=(40, 40, 40), font=f_sub)
    draw_scale_bar(draw, 25.0, oy_mm + tag_mm + 60, f_small)

    stem = f"A4_{tag_id + 1:02d}_apriltag_id{tag_id:02d}"
    im.save(OUT_DIR / f"{stem}.png", dpi=(DPI, DPI))
    im.save(OUT_DIR / f"{stem}.pdf", "PDF", resolution=DPI)
    return im


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pages: list[Image.Image] = []
    pages.append(generate_checkerboard_a4(cols=9, rows=6, square_mm=25.0))
    for tid in range(8):
        pages.append(generate_apriltag_a4(tid, tag_mm=160.0))

    combined = OUT_DIR / "A4_unical_print_kit_ALL.pdf"
    pages[0].save(combined, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    print(f"[print-kit] Generated {len(pages)} A4 sheets (300 DPI) -> {OUT_DIR.relative_to(ROOT)}")
    print(f"[print-kit] Combined PDF: {combined.relative_to(ROOT)} ({combined.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
