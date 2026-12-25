#!/usr/bin/env python3
"""Apply KDE Dolphin colored folder icons (.directory) across unical-walk.

Uses verified Breeze icon names so folders are easy to recognize visually.
All generated `.directory` files are gitignored so they never pollute git status.

Usage:
  .venv/bin/python3 tools/color_folders.py          # apply colors
  .venv/bin/python3 tools/color_folders.py --clean  # remove generated .directory files
"""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Verified icons from /usr/share/icons/breeze/places/64/
FOLDER_ICONS: list[tuple[str, str, str]] = [
    ("pipeline", "folder-red", "Pipeline numerata 00→10"),
    ("tools", "folder-orange", "Script build, QA e survey"),
    ("blender", "folder-blender", "Progetto Blender principale"),
    ("blender/builders", "folder-orange", "Script generatori Blender"),
    ("blender/kits", "folder-yellow", "Moduli architettonici e materiali"),
    ("web", "folder-cyan", "Viewer Three.js e GUI web"),
    ("web/src", "folder-blue", "Sorgenti JS/CSS"),
    ("web/public", "folder-green", "Asset statici pubblici"),
    ("web/tests", "folder-yellow", "Test percorsi automatici"),
    ("web/dist", "folder-grey", "Output build statico"),
    ("data", "folder-violet", "Dati strutturati del campus"),
    ("data/ground_truth", "folder-green", "Misure e check verificati"),
    ("data/calibration", "folder-yellow", "Scacchiera e calibrazioni camera"),
    ("data/captures", "folder-magenta", "Acquisizioni grezze smartphone (read-only)"),
    ("data/pipeline_runs", "folder-cyan", "Report e run locali della pipeline"),
    ("data/raw", "folder-grey", "Cache grezza OSM / DEM"),
    ("data/processed", "folder-blue", "JSON metrici intermedi ENU"),
    ("reference", "folder-yellow", "Materiali fotografici di riferimento"),
    ("reference/photos", "folder-green", "Foto pubbliche catalogate"),
    ("reference/photos/open_mapillary", "folder-cyan", "Foto e metadata Mapillary"),
    ("reference/photos/open_wikimedia", "folder-blue", "Foto Wikimedia Commons"),
    ("reference/photos_private", "folder-red", "Foto private locali (gitignored)"),
    ("reference/annotated", "folder-orange", "Immagini annotate con misure"),
    ("exports", "folder-green", "Modelli esportati GLB / GeoJSON"),
    ("exports/web", "folder-cyan", "Export GLB ottimizzato per il web"),
    ("exports/unity", "folder-violet", "Export modulare per Unity/VR"),
    ("renders", "folder-magenta", "Render Cycles / snapshot"),
    ("renders/review", "folder-orange", "Screenshot di verifica rapida"),
    ("unity", "folder-black", "Script C# per Unity"),
    ("docs", "folder-blue", "Documentazione e piani"),
    ("config", "folder-brown", "Configurazione progetto"),
]

CREATE_IF_MISSING = {"data/captures"}


def icon_exists(icon_name: str) -> bool:
    for base in (
        Path("/usr/share/icons/breeze/places/64"),
        Path("/usr/share/icons/breeze-dark/places/64"),
    ):
        if (base / f"{icon_name}.svg").is_file():
            return True
    return False


def apply_colors() -> int:
    applied = 0
    skipped = 0
    missing_icons = []

    print("=== Colorazione cartelle KDE Dolphin (unical-walk) ===")
    for rel, icon, desc in FOLDER_ICONS:
        target = ROOT / rel
        if rel in CREATE_IF_MISSING:
            target.mkdir(parents=True, exist_ok=True)
        if not target.is_dir():
            skipped += 1
            print(f"  [SKIP] {rel:<34} (cartella assente)")
            continue
        if not icon_exists(icon):
            missing_icons.append((rel, icon))
        dot_dir = target / ".directory"
        content = f"[Desktop Entry]\nIcon={icon}\n"
        dot_dir.write_text(content, encoding="utf-8")
        applied += 1
        print(f"  [OK]   {rel:<34} -> {icon:<16} ({desc})")

    print(f"\nTotale: {applied} cartelle colorate, {skipped} saltate.")
    if missing_icons:
        print(f"WARN icone non trovate in Breeze 64px: {missing_icons}")
        return 1
    print("Suggerimento: in Dolphin premi F5 per ricaricare le icone.")
    return 0


def clean_colors() -> int:
    removed = 0
    for rel, _, _ in FOLDER_ICONS:
        dot_dir = ROOT / rel / ".directory"
        if dot_dir.is_file():
            dot_dir.unlink()
            removed += 1
            print(f"  [DEL]  {rel}/.directory")
    print(f"\nRimossi {removed} file .directory.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clean", action="store_true", help="Rimuove i file .directory generati")
    args = ap.parse_args()
    return clean_colors() if args.clean else apply_colors()


if __name__ == "__main__":
    raise SystemExit(main())
