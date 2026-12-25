# unical-walk

Modular, metric-accurate 3D world of **Università della Calabria (Arcavacata, Rende)** built from open data (OpenStreetMap + AWS Terrarium DEM) via parametric Blender Python kits, exporting clean PBR **glTF 2.0 (`.glb`)** assets for **Unity, VR, game engines, and Web (Three.js)**.

## What's Inside
- `config/project.json` — single source of truth (origin, bounding box, elevation settings, budgets, zone flags)
- `tools/fetch_data.py` — cached downloader for OpenStreetMap (Overpass) and AWS Terrarium z15 elevation PNG tiles
- `tools/process_data.py` — local ENU metric projection, PCA spine fitting for Ponte Pietro Bucci, building classification (Cubi / Landmarks / Context), DEM terrain grid
- `blender/kits/` — reusable parametric PBR kits (`materials.py`, `bridge.py`, `cubo.py`, `context.py`, `props.py`)
- `blender/builders/build_campus.py` — headless campus assembler, Unity/Web GLB exporter, manifest generator, Cycles preview renderer
- `tools/validate_assets.py` — deterministic GLB QA validator (glTF header, NaN/Inf bounds, normals/UVs, triangle & size budgets)
- `tools/build_all.py` — single command to run the full pipeline
- `web/` — interactive Three.js viewer (Orbit + WASD walk mode, dynamic sun slider, zone toggles, manifest-driven teleport presets)
- `docs/` — [ARCHITECTURE.md](docs/ARCHITECTURE.md) and [UNITY_VR_GUIDE.md](docs/UNITY_VR_GUIDE.md)

## Quick Start

### 1. Full pipeline (data → Blender → GLBs → renders → QA)
```bash
python3 -m venv .venv
.venv/bin/pip install shapely numpy pillow requests
.venv/bin/python3 tools/build_all.py
```
Skip Blender preview renders for faster rebuilds:
```bash
.venv/bin/python3 tools/build_all.py --skip-fetch --no-render
```

### 2. Interactive Web Viewer
```bash
cd web
npm install
npm run dev
```
Open http://localhost:5173

### 3. Unity / VR
Import the modular `.glb` files from `exports/unity/` (with `exports/manifest.json`) using `glTFast`. See [docs/UNITY_VR_GUIDE.md](docs/UNITY_VR_GUIDE.md).

## Open Data Credits
- **OpenStreetMap contributors** (ODbL) — footprints, roads, campus layout, Ponte Pietro Bucci geometry
- **AWS / Mapzen Terrain Tiles (Terrarium)** — elevation raster data
- Inspired by the modular workflow of [lisboa-walk](https://github.com/ricardosilva1998/lisboa-walk) (Apache-2.0); all code here is written from scratch for UniCal/Cosenza.
