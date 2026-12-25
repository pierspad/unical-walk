# unical-walk

[![Live Demo](https://img.shields.io/badge/Demo-GitHub%20Pages-2ea44f?logo=github)](https://pierspad.github.io/unical-walk/)
[![Release](https://img.shields.io/github/v/release/pierspad/unical-walk?label=version)](https://github.com/pierspad/unical-walk/releases/latest)
[![CI](https://github.com/pierspad/unical-walk/actions/workflows/release.yml/badge.svg)](https://github.com/pierspad/unical-walk/actions/workflows/release.yml)
[![Semantic Release](https://img.shields.io/badge/semantic--release-angular-e10079?logo=semantic-release)](https://github.com/semantic-release/semantic-release)
[![License](https://img.shields.io/github/license/pierspad/unical-walk)](LICENSE)

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor-%E2%9D%A4-ea4aaa?logo=github&style=flat)](https://github.com/sponsors/pierspad) [![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-Donate-yellow?logo=buymeacoffee)](https://buymeacoffee.com/pierspad) [![Ko-fi](https://img.shields.io/badge/Ko--fi-Support-ff5e5b?logo=ko-fi)](https://ko-fi.com/pierspad)

Interactive, metric-accurate 3D **Università della Calabria** campus (Ponte Pietro Bucci, Cubi, Polifunzionale, Anfiteatro) built from open data for **Unity, VR, and Web (Three.js)**.

## Quick Start

```bash
./start.sh                 # launch web viewer (http://localhost:5173)
./start.sh --rebuild       # rebuild OSM/DEM + Blender + GLBs + QA + serve
```

Controls: **`[1]`** Walk (click-to-walk / `WASD` / `V` 1st-3rd person) · **`[2]`** Drive car (`WASD` / `Space` handbrake) · **`[3]`** Orbit · click minimap to teleport.

## Data & Open Photos

```bash
MAPILLARY_TOKEN="MLY|..." .venv/bin/python3 tools/fetch_open_photos.py
```

Docs: [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [UNITY_VR_GUIDE.md](docs/UNITY_VR_GUIDE.md)

## Credits & AI Disclosure

- Open data: **OpenStreetMap contributors** (ODbL) and **AWS / Mapzen Terrain Tiles** (Terrarium). Inspired by [lisboa-walk](https://github.com/ricardosilva1998/lisboa-walk).
- **AI disclosure:** code, scripts, and procedural geometry kits in this repository were developed with AI coding assistance and reviewed/guided using real reference photos.
