# unical-walk

<p align="center">
  <a href="https://pierspad.github.io/unical-walk/">
    <img src="https://img.shields.io/badge/%F0%9F%9A%B6_ESPLORA_ADESSO-Apri_UniCal_3D-b84a39?style=for-the-badge&logo=googlemaps&logoColor=white" alt="Esplora Adesso" height="48" />
  </a>
</p>

<p align="center">
  <a href="https://github.com/pierspad/unical-walk/releases/latest"><img src="https://img.shields.io/github/v/release/pierspad/unical-walk?label=version" alt="Release" /></a>
  <a href="https://github.com/pierspad/unical-walk/actions/workflows/release.yml"><img src="https://github.com/pierspad/unical-walk/actions/workflows/release.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/semantic-release/semantic-release"><img src="https://img.shields.io/badge/semantic--release-angular-e10079?logo=semantic-release" alt="Semantic Release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/pierspad/unical-walk" alt="License" /></a>
</p>

<p align="center">
  <a href="https://github.com/sponsors/pierspad"><img src="https://img.shields.io/badge/Sponsor-%E2%9D%A4-ea4aaa?logo=github&style=flat" alt="GitHub Sponsors" /></a>
  <a href="https://buymeacoffee.com/pierspad"><img src="https://img.shields.io/badge/Buy%20Me%20A%20Coffee-Donate-yellow?logo=buymeacoffee" alt="Buy Me a Coffee" /></a>
  <a href="https://ko-fi.com/pierspad"><img src="https://img.shields.io/badge/Ko--fi-Support-ff5e5b?logo=ko-fi" alt="Ko-fi" /></a>
</p>

Interactive, metric-accurate 3D **Università della Calabria** campus (Ponte Pietro Bucci, Cubi, Polifunzionale, Anfiteatro) built from open data for **Unity, VR, and Web (Three.js)**.

## Quick Start

```bash
./0_start.sh                 # launch web viewer (http://localhost:5173)
./0_start.sh --rebuild       # rebuild OSM/DEM + Blender + GLBs + QA + serve
./tools/install_hooks.sh     # optional: enable pre-push QA/GLB check
```

Controls: **`[1]`** Walk (click-to-walk / `WASD` / `V` 1st-3rd person) · **`[2]`** Drive car (`WASD` / `Space` handbrake) · **`[3]`** Orbit · click the 3D minimap to teleport.

## Data & Open Photos

```bash
MAPILLARY_TOKEN="MLY|..." .venv/bin/python3 tools/fetch_open_photos.py
```

Docs: [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [UNITY_VR_GUIDE.md](docs/UNITY_VR_GUIDE.md) · [CONTRIBUTING_DATA.md](docs/CONTRIBUTING_DATA.md)

## Credits & AI Disclosure

- Open data: **OpenStreetMap contributors** (ODbL) and **AWS / Mapzen Terrain Tiles** (Terrarium). Inspired by [lisboa-walk](https://github.com/ricardosilva1998/lisboa-walk).
- **AI disclosure:** code, scripts, and procedural geometry kits in this repository were developed with AI coding assistance and guided using real reference photos.
