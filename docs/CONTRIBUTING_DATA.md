# Contributing Data, Geo-Videos & Agent Workflow

This guide explains how humans (and their AI coding agents) can improve **unical-walk** systematically, without breaking measurements, GitHub Pages, or Unity/VR exports.

## 1. Do Geo-Tagged Videos Help?
**Yes — massively** for details that OpenStreetMap and elevation rasters cannot see:
- Under-bridge structure (piers, steel trusses, stairwells, service roads, parking bays)
- Exact signage, Cubo numbers, lighting fixtures, benches, bollards, crosswalks
- North semicircular entrance complex & Aula Magna / Biblioteca
- Real interior layout of 1–2 representative Cubi (since most Cubi are modular!)

### How to Shoot Useful Videos (Simple Phone Setup)
1. **App:** Record normal **1080p/4K 30fps horizontal video** (no fast pans, avoid backlighting/sunset) while logging a **GPX track** in the background (e.g., *GeoTracker* or *OSMTracker*).
2. **Walk speed:** Steady pace, camera slightly angled at the facades/details. Keep each clip focused on one zone (1–3 min max).
3. **Priority zones currently missing photos** (check `reference/catalog.json`):
   - `08_bridge_under_structure/` — walking/driving *underneath* Ponte Pietro Bucci, stairs up to the deck, parking bays
   - `09_aula_magna_library/` — exterior walk around Aula Magna, Biblioteca Ezio Tarantelli, North semicircular podium
   - `10_residences_quartieri/` — Martensson, Chiodo, Monaci, Rocchi blocks
   - `11_mensa_services/` — Mense 1–4 and TAU Teatro Auditorium
   - `12_ground_materials_signage/` — close-ups of paving, grate seams, crosswalks, signs, benches, lampposts
   - **1–2 representative Cubi** — walking right from Ponte Bucci *through the door* into the lobby + stairwell

### Extracting Frames Automatically
```bash
.venv/bin/python3 tools/extract_video_frames.py clip.mp4 \
  --fps 0.5 \
  --gpx track.gpx \
  --out reference/photos/08_bridge_under_structure
```
Then add/update notes in `reference/architecture_spec.json`.

## 2. Pulling Mapillary Photos (Open Street-Level Data)
1. Copy `.env.example` → `.env` and set `MAPILLARY_TOKEN="MLY|..."` (never commit `.env`).
2. Run:
   ```bash
   .venv/bin/python3 tools/fetch_open_photos.py --max-images 600 --workers 12
   ```
   Images are cached locally in `reference/photos/open_mapillary/` (gitignored to keep the repo light); `metadata.json` and `coverage.json` stay tracked.

## 3. Coordinate & Elevation Contract (Why Cubi Sit Above/Below Bridge)
- `config/project.json` defines the origin `(lat, lon)`, bbox, and bridge dimensions.
- **Terrain (`data/processed/terrain.json`)**: local ENU metres (`+X` East, `+Y` North, `+Z` Up). Zeroed near the campus minimum (`~193 m` a.s.l.).
- **Ponte Pietro Bucci (`deck_z`)**: spans **above** the valley floor (`~5–6 m` clearance over the lower hillside in the middle sections).
- **Cubi**: anchored cleanly `1.5 m` below `ground_min` (so no floating corners on slopes), rising up through `deck_z` to `~12.5 m` above the bridge (`~17.8 m` total height above ground). Enterable Cubo **lobby doors sit strictly at `lobby_z = deck_z`** — directly flush with the Ponte Bucci walkway!

## 4. Pipeline & Verification (For Humans & AI Agents)
1. **Single command build & QA:**
   ```bash
   ./0_start.sh --rebuild-render
   ```
2. **Always check:**
   - `tools/validate_assets.py` checks binary glTF integrity, triangle/size budgets, **bridge corridor clearance (0 intrusions)**, **enterable doorway height delta vs `deck_z`**, and **Cubi foundation anchor depth**.
   - Visually inspect `renders/overview.png`, `renders/bridge_mid.png`, `renders/bridge_south.png`, `renders/cubi_side.png` before committing.
3. **Pre-push hook:** run `./tools/install_hooks.sh` once so pushes affecting `blender/`, `config/`, or `tools/process_data.py` automatically verify the exported Web GLB + QA + `vite build`.
4. **Releases & GitHub Pages:** pushing Conventional Commits (`feat:`, `fix:`, `docs:`) to `main` triggers semantic-release and deploys `web/dist` automatically to https://pierspad.github.io/unical-walk/.

## 5. High-Impact Next Upgrades
1. Replace AWS Terrarium DEM with **1 m LiDAR DTM/DSM** (Geoportale Nazionale MASE) for exact ramp/stair/retaining-wall heights.
2. Cut railing openings right in front of enterable Cubo doorways on Ponte Pietro Bucci & add detailed interior rooms (stairs, windows looking out, subtle interior lighting).
3. Model dedicated landmarks: **North semicircular entrance podium**, **Aula Magna**, **Biblioteca**, and **Quartieri** residential blocks.
4. Upgrade Unity trees/lamps/benches/solar arrays into full `exports/unity/prefabs/` + `InstancedMesh` in Three.js.
5. Expand bbox to **Cosenza + Rende** (swapping `tools/process_data.py` to Rust/C++ if processing tens of thousands of buildings or LAZ LiDAR clouds).
