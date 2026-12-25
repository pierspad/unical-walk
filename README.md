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

Interactive, metre-scale 3D **Università della Calabria** campus (Ponte Pietro Bucci, Cubi, Polifunzionale, Anfiteatro) built from open data for **Unity, VR, and Web (Three.js)**.

## Quick Start

```bash
./0_start.sh                 # launch web viewer (http://localhost:5173)
./0_start.sh --rebuild       # rebuild OSM/DEM + Blender + GLBs + QA + serve
./tools/install_hooks.sh     # optional: enable pre-push QA/GLB check
```

Controls: **`[1]`** Walk (click-to-walk / `WASD` / `V` 1st-3rd person) · **`[2]`** Drive car (`WASD` / `Space` handbrake) · **`[3]`** Orbit · click the 3D minimap to teleport.

## Checking streets and pedestrian access

Rebuilds require Shapely 2.1 or later with GEOS 3.10+ for constrained triangulation. After processing the local OSM extract, run the following checks.

```bash
.venv/bin/python tools/survey_campus.py
cd web && npm ci && npm test  # set CHROMIUM if Chromium is outside /usr/bin
```

Open `exports/campus-review.geojson` in QGIS. Filter with `"review" != ''` to locate path centre lines that overlap solid footprints for more than a metre. Those overlaps need inspection at ground level. The check cannot verify clearance, stairs, access restrictions or unmapped paths. The browser test walks eleven sample paths in the exported scene and switches decks.

The centre lines and building outlines come from the cached OpenStreetMap extract, with setbacks applied beside the bridge. Distances use the local metric projection. The two reference points mark approximate locations. The deck grade, forecourt outline, connecting pavements, parking stripes and floor heights are estimates. Supplemental geometry in `tools/campus_surfaces.py` uses metres east of the bridge axis and metres along it from the south end. The GeoJSON describes the source features and model profile, excluding supplemental pavement meshes.

### Ground-level checks

* [0B corner facing the terminal](https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=39.3562503,16.2270653&heading=164) shows the curved lower path, its planting edge and the higher forecourt. Turn west for the notice boards. The continuation under the bridge is inferred from grades and available clearance.
* [1B terrace](https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=39.3567864,16.2272495&heading=350) shows the stair opening, parapet and twin lamps. Ways 1159680955 and 1174294889 supply the step counts. The model distributes them over the mapped runs.
* [3B entrance](https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=39.3569845,16.2269032&heading=353) looks along the upper deck. It does not establish a continuous ground-level route. DeMaCS court geometry relies on the aerial views and mapped service roads.
* [Southern arcade](https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=39.3531754,16.2282446&heading=20) shows open space above the straight path. The rear passage and two crossings at the Polifunzionale and Vermicelli use relative OSM layers and estimated clearances.

## Data & Open Photos

```bash
MAPILLARY_TOKEN="MLY|..." .venv/bin/python3 tools/fetch_open_photos.py
```

Docs: [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [UNITY_VR_GUIDE.md](docs/UNITY_VR_GUIDE.md) · [CONTRIBUTING_DATA.md](docs/CONTRIBUTING_DATA.md)

## Credits & AI Disclosure

- Open data: **OpenStreetMap contributors** (ODbL) and **AWS / Mapzen Terrain Tiles** (Terrarium). Inspired by [lisboa-walk](https://github.com/ricardosilva1998/lisboa-walk).
- **AI disclosure:** code, scripts, and procedural geometry kits in this repository were developed with AI coding assistance and guided using real reference photos.
