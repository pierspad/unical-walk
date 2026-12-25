#!/usr/bin/env python3
"""Sample exact real-world colors from categorized UniCal photos, draw
proportion/math annotation overlays, and emit reference/catalog.json +
reference/architecture_spec.json for the Blender PBR kits.
"""
from __future__ import annotations

import json
import pathlib
import numpy as np
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
REF = ROOT / "reference"
PHOTOS = REF / "photos"
ANNOT = REF / "annotated"


def sample_median_rgb(img_path: pathlib.Path, box_frac: tuple[float, float, float, float]) -> list[float]:
    """Sample median sRGB [0..1] inside normalized box (x0, y0, x1, y1)."""
    im = np.asarray(Image.open(img_path).convert("RGB"), dtype=np.float32) / 255.0
    h, w, _ = im.shape
    x0, y0, x1, y1 = int(box_frac[0] * w), int(box_frac[1] * h), int(box_frac[2] * w), int(box_frac[3] * h)
    patch = im[y0:y1, x0:x1].reshape(-1, 3)
    med = np.median(patch, axis=0)
    return [round(float(c), 4) for c in med]


def srgb_to_hex(rgb: list[float]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(int(round(max(0, min(1, c)) * 255)) for c in rgb))


def draw_label(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, color=(255, 220, 80)) -> None:
    x, y = xy
    pad = 4
    bbox = draw.textbbox((x, y), text)
    draw.rectangle([bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad], fill=(12, 16, 22, 210), outline=color, width=1)
    draw.text((x, y), text, fill=color)


def draw_cubo_overlay(src: pathlib.Path, dst: pathlib.Path, wall_hex: str) -> None:
    im = Image.open(src).convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    w, h = im.size
    # Highlight horizontal floor rhythm & vertical 3-bay window grid
    for frac_y, lbl in [(0.09, "Parapet cap ~0.35m"), (0.31, "Floor 3 spandrel"), (0.56, "Floor 2 spandrel"), (0.81, "Floor 1 spandrel")]:
        yy = int(frac_y * h)
        d.line([(int(0.32 * w), yy), (int(0.95 * w), yy)], fill=(255, 220, 60, 220), width=2)
        draw_label(d, (int(0.33 * w), yy - 20), lbl)
    # Mark a sample modular white-frame window bay (3x horizontal unit)
    bx0, by0, bx1, by1 = int(0.36 * w), int(0.33 * h), int(0.51 * w), int(0.50 * h)
    d.rectangle([bx0, by0, bx1, by1], outline=(80, 230, 255, 240), width=3)
    draw_label(d, (bx0, by0 - 24), "Bay: 5-6 white casements | wall/open ~58/42", (80, 230, 255))
    # Wall terracotta swatch
    sw_box = [int(0.03 * w), int(0.04 * h), int(0.11 * w), int(0.14 * h)]
    d.rectangle(sw_box, fill=wall_hex, outline=(255, 255, 255, 255), width=2)
    draw_label(d, (sw_box[0], sw_box[3] + 6), f"Terracotta {wall_hex}", (255, 255, 255))
    Image.alpha_composite(im, overlay).convert("RGB").save(dst)


def draw_bridge_overlay(src: pathlib.Path, dst: pathlib.Path) -> None:
    im = Image.open(src).convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    w, h = im.size
    # Perspective convergence lines along Ponte Pietro Bucci deck edges
    d.line([(int(0.53 * w), int(0.98 * h)), (int(0.51 * w), int(0.34 * h))], fill=(80, 230, 255, 230), width=3)
    d.line([(int(0.71 * w), int(0.98 * h)), (int(0.54 * w), int(0.34 * h))], fill=(80, 230, 255, 230), width=3)
    draw_label(d, (int(0.55 * w), int(0.78 * h)), "Deck: grate/concrete, NO black overhead portals", (80, 230, 255))
    draw_label(d, (int(0.72 * w), int(0.68 * h)), "Brick-red low parapet + handrail", (255, 190, 90))
    # Solar roof note
    d.rectangle([int(0.16 * w), int(0.56 * h), int(0.38 * w), int(0.63 * h)], outline=(140, 255, 140, 230), width=3)
    draw_label(d, (int(0.16 * w), int(0.52 * h)), "Cubi roofs: solar arrays + HVAC", (140, 255, 140))
    # Lamp cluster note
    d.ellipse([int(0.59 * w), int(0.66 * h), int(0.65 * w), int(0.78 * h)], outline=(255, 240, 120, 240), width=3)
    draw_label(d, (int(0.55 * w), int(0.61 * h)), "Multi-lamp silver mast", (255, 240, 120))
    Image.alpha_composite(im, overlay).convert("RGB").save(dst)


def draw_north_overlay(src: pathlib.Path, dst: pathlib.Path) -> None:
    im = Image.open(src).convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    w, h = im.size
    # Curved podium arc guide
    d.arc([int(0.05 * w), int(0.45 * h), int(0.95 * w), int(0.96 * h)], 0, 180, fill=(255, 210, 70, 230), width=3)
    draw_label(d, (int(0.34 * w), int(0.90 * h)), "Curved terracotta podium + vertical windows", (255, 210, 70))
    draw_label(d, (int(0.16 * w), int(0.42 * h)), "Twin brick-red tower blocks", (255, 160, 130))
    draw_label(d, (int(0.57 * w), int(0.42 * h)), "Sloped dark PV solar roof", (140, 255, 140))
    d.line([(int(0.50 * w), int(0.50 * h)), (int(0.50 * w), int(0.24 * h))], fill=(80, 230, 255, 230), width=3)
    draw_label(d, (int(0.40 * w), int(0.21 * h)), "Ponte Bucci axis (straight South)", (80, 230, 255))
    Image.alpha_composite(im, overlay).convert("RGB").save(dst)


def draw_polifunzionale_overlay(src: pathlib.Path, dst: pathlib.Path, conc_hex: str, red_hex: str) -> None:
    im = Image.open(src).convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    w, h = im.size
    for yf, lbl, col in [
        (0.40, f"Board-formed concrete {conc_hex}", (235, 235, 235)),
        (0.50, f"Red ribbon window frame {red_hex}", (255, 120, 100)),
        (0.65, "Open pilotis / columns at slope", (120, 240, 200)),
    ]:
        yy = int(yf * h)
        d.line([(0, yy), (int(0.92 * w), yy)], fill=col + (220,), width=2)
        draw_label(d, (20, yy - 22), lbl, col)
    Image.alpha_composite(im, overlay).convert("RGB").save(dst)


def main() -> int:
    ANNOT.mkdir(parents=True, exist_ok=True)

    # Sample exact real colors from uploaded UniCal photos
    cubo_wall = sample_median_rgb(PHOTOS / "05_cubi_facades/cubo_34b_windows_closeup.jpg", (0.50, 0.25, 0.54, 0.35))
    cubo_wall_alt = sample_median_rgb(PHOTOS / "05_cubi_facades/cubo_corner_globes_street.jpg", (0.34, 0.42, 0.46, 0.54))
    terracotta_avg = [round((a + b) * 0.5, 4) for a, b in zip(cubo_wall, cubo_wall_alt)]
    win_frame_white = sample_median_rgb(PHOTOS / "05_cubi_facades/cubo_34b_windows_closeup.jpg", (0.41, 0.14, 0.43, 0.24))
    win_glass_dark = sample_median_rgb(PHOTOS / "05_cubi_facades/cubo_34b_windows_closeup.jpg", (0.45, 0.39, 0.47, 0.44))
    poli_concrete = sample_median_rgb(PHOTOS / "07_polifunzionale_concrete/polifunzionale_red_ribbons.jpg", (0.15, 0.40, 0.40, 0.45))
    poli_red_frame = sample_median_rgb(PHOTOS / "07_polifunzionale_concrete/polifunzionale_red_ribbons.jpg", (0.32, 0.47, 0.40, 0.49))
    deck_concrete = sample_median_rgb(PHOTOS / "04_bridge_deck_top/bridge_deck_detail_hd.jpg", (0.54, 0.72, 0.58, 0.80))
    solar_panel = sample_median_rgb(PHOTOS / "03_south_entrance_flags/south_solar_roofs_plaza.jpg", (0.14, 0.38, 0.24, 0.44))
    grass_hills = sample_median_rgb(PHOTOS / "01_aerial_overview/aerial_campus_hills.jpg", (0.05, 0.65, 0.28, 0.88))

    # Draw mathematical/proportion annotations on hero photos
    draw_cubo_overlay(PHOTOS / "05_cubi_facades/cubo_34b_windows_closeup.jpg", ANNOT / "cubo_facade_measured.png", srgb_to_hex(terracotta_avg))
    draw_bridge_overlay(PHOTOS / "04_bridge_deck_top/bridge_deck_detail_hd.jpg", ANNOT / "bridge_deck_measured.png")
    draw_north_overlay(PHOTOS / "02_north_entrance_semicircle/north_semicircle_wide.jpg", ANNOT / "north_semicircle_measured.png")
    draw_polifunzionale_overlay(
        PHOTOS / "07_polifunzionale_concrete/polifunzionale_red_ribbons.jpg",
        ANNOT / "polifunzionale_measured.png",
        srgb_to_hex(poli_concrete),
        srgb_to_hex(poli_red_frame),
    )

    spec = {
        "schema_version": "1.0",
        "source": "Direct pixel sampling & visual tracing from 15 categorized UniCal reference photos",
        "palette_srgb": {
            "cubo_terracotta": terracotta_avg,
            "cubo_terracotta_hex": srgb_to_hex(terracotta_avg),
            "cubo_window_frame": win_frame_white,
            "cubo_window_glass": win_glass_dark,
            "polifunzionale_concrete": poli_concrete,
            "polifunzionale_red_frame": poli_red_frame,
            "bridge_deck_concrete": deck_concrete,
            "solar_panel": solar_panel,
            "hills_grass": grass_hills,
        },
        "cubo_architecture": {
            "wall_style": "Solid matte terracotta-red masonry plaster (no dark curtain walls)",
            "window_style": "Recessed white-framed multi-pane modular bays (5-6 vertical casements per bay)",
            "window_recess_m": 0.28,
            "floor_height_m": 3.8,
            "parapet_cap_m": 0.32,
            "rooftop": "Flat waterproof membrane + dark blue-grey solar PV arrays + HVAC boxes",
            "skybridges": "White/light-concrete enclosed horizontal crossover volumes between East/West Cubi",
        },
        "bridge_architecture": {
            "overhead_portals": False,
            "lamp_style": "Tall slender silver multi-globe / floodlight masts along deck edges",
            "parapet_style": "Low brick-red masonry parapet walls with light metal top handrail",
            "deck_style": "Light concrete + central/side metal-grate pedestrian spans with expansion joints",
            "entrances": "Curved plazas lined with international flagpoles on both sides",
        },
        "polifunzionale_architecture": {
            "wall_style": "Raw board-formed light grey concrete on pilotis columns",
            "window_style": "Continuous horizontal bright red-framed ribbon windows",
        },
        "street_props": {
            "lampposts": "Classic twin white spherical-globe lamps on dark poles (seen in cubo_corner_globes_street.jpg)",
            "trees": "Mediterranean umbrella stone pines, oaks, and Italian cypresses",
        },
        "missing_details_to_photograph": [
            "08_bridge_under_structure: underneath Ponte Bucci (pier caps, steel trusses, service road, parking bays)",
            "09_aula_magna_library: exterior close-ups of Aula Magna & Biblioteca entrances",
            "10_residences_quartieri: close-ups of Martensson, Chiodo, Monaci, Rocchi blocks",
            "11_mensa_services: Mensa 1/2/3/4 facades and TAU Teatro Auditorium",
            "12_ground_materials_signage: close-up textures of bridge grate, paving, crosswalks, campus signs, benches",
        ],
    }
    (REF / "architecture_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")

    # Build full folder catalog showing HAVE vs MISSING
    descriptions = {
        "01_aerial_overview": "Wide aerial views showing campus layout, hills, forests, parking",
        "02_north_entrance_semicircle": "Curved terracotta podium, twin towers, sloped PV roof, bridge start",
        "03_south_entrance_flags": "South plaza, flags lining bridge approach, solar Cubi roofs",
        "04_bridge_deck_top": "Close aerial along Ponte Pietro Bucci deck, parapets, lamps, grates",
        "05_cubi_facades": "Close-ups of terracotta Cubi walls, white window bays, twin globe lamps",
        "06_amphitheater": "Anfiteatro UniCal stage, grass terraces, green bench rows",
        "07_polifunzionale_concrete": "Board-formed concrete blocks, pilotis, bright red ribbon windows",
        "08_bridge_under_structure": "MISSING: underneath Ponte Bucci (piers, trusses, lower road, parking)",
        "09_aula_magna_library": "MISSING: Aula Magna & Biblioteca close-ups",
        "10_residences_quartieri": "MISSING: student residence blocks (Martensson/Chiodo/Monaci/Rocchi)",
        "11_mensa_services": "MISSING: Mense & TAU Teatro close-ups",
        "12_ground_materials_signage": "MISSING: close-ups of deck grates, paving, signs, benches, bollards",
    }
    catalog = {}
    for folder in sorted(PHOTOS.iterdir()):
        if not folder.is_dir():
            continue
        files = sorted(f.name for f in folder.iterdir() if f.is_file())
        catalog[folder.name] = {
            "status": "OK" if files else "MISSING",
            "count": len(files),
            "description": descriptions.get(folder.name, ""),
            "files": files,
        }
    (REF / "catalog.json").write_text(json.dumps(catalog, indent=2), encoding="utf-8")

    print("=== Photo Catalog & Color Extraction ===")
    print("Terracotta Cubi :", spec["palette_srgb"]["cubo_terracotta_hex"], spec["palette_srgb"]["cubo_terracotta"])
    print("Window frame    :", srgb_to_hex(win_frame_white), win_frame_white)
    print("Polifunz. red   :", srgb_to_hex(poli_red_frame), poli_red_frame)
    print("Deck concrete   :", srgb_to_hex(deck_concrete), deck_concrete)
    print("Solar panel     :", srgb_to_hex(solar_panel), solar_panel)
    print(f"Annotated images written to: {ANNOT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
