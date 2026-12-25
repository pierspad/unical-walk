<p align="center">
  <img src="docs/assets/unical-walk-hero.png" width="100%" alt="UniCal Walk — Ponte Pietro Bucci e Cubi in 3D" />
</p>

<h1 align="center">
  <img src="docs/assets/unical-walk-logo.png" width="42" align="absmiddle" alt="" /> UniCal Walk
</h1>

<p align="center">
  Campus 3D interattivo in scala metrica dell'<strong>Università della Calabria</strong> (Ponte Pietro Bucci, Cubi, Polifunzionale, Anfiteatro) per Web (Three.js), Unity e VR.
</p>

<p align="center">
  <a href="https://pierspad.github.io/unical-walk/">
    <img src="docs/assets/cta-esplora.svg" width="380" alt="ESPLORA ADESSO — Apri UniCal 3D" />
  </a>
</p>

<p align="center">
  <a href="https://github.com/pierspad/unical-walk/releases/latest"><img src="https://img.shields.io/github/v/release/pierspad/unical-walk?label=version" alt="Release" /></a>
  <a href="https://github.com/pierspad/unical-walk/actions/workflows/release.yml"><img src="https://img.shields.io/github/actions/workflow/status/pierspad/unical-walk/release.yml?branch=main&label=CI" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/pierspad/unical-walk" alt="License" /></a>
  <a href="https://github.com/sponsors/pierspad"><img src="https://img.shields.io/badge/Sponsor-%E2%9D%A4-ea4aaa?logo=github&style=flat" alt="GitHub Sponsors" /></a>
  <a href="https://buymeacoffee.com/pierspad"><img src="https://img.shields.io/badge/Buy%20Me%20A%20Coffee-Donate-yellow?logo=buymeacoffee" alt="Buy Me a Coffee" /></a>
  <a href="https://ko-fi.com/pierspad"><img src="https://img.shields.io/badge/Ko--fi-Support-ff5e5b?logo=ko-fi" alt="Ko-fi" /></a>
</p>

## Quick Start

```bash
./0_start.sh            # Viewer 3D + GUI Rilievi locale (http://127.0.0.1:5173 & :5174)
./0_start.sh --rebuild  # Rigenera OSM/DEM + Blender + GLB + QA
```

Controlli: **`[1]`** Omino (`WASD` / click a terra / `V` 1ª–3ª persona) · **`[2]`** Auto · **`[3]`** Orbita · Click sulla minimappa 3D.

## Pipeline 3D & App Mobile

- **[Pipeline fotogrammetrica `00 → 10`](pipeline/README.md)** — audit hardware AMD, estrazione keyframe, calibrazione scacchiera OpenCV, AprilTag, COLMAP/OpenMVS, export GLB e Google Maps 360° (`GPano` XMP).
- **[21 Ground-Level Checks](data/ground_truth/ground_level_checks.json)** — stato di copertura verificato / stimato per ogni zona del campus (visibile anche nella [GUI pubblica](https://pierspad.github.io/unical-walk/survey.html)).
- **[OrbisCam](https://github.com/pierspad/orbiscam)** — app Android companion (foto sferiche 360° guidate + viewer + log IMU/GPS multi-lente).
- **[Piano tecnico completo](docs/PHOTOGRAMMETRY_PIPELINE_PLAN.md)** · **[Architettura](docs/ARCHITECTURE.md)** · **[Unity / VR](docs/UNITY_VR_GUIDE.md)**

## Credits

Open data: **OpenStreetMap contributors** (ODbL) e **AWS / Mapzen Terrain Tiles** (Terrarium). Ispirato a [lisboa-walk](https://github.com/ricardosilva1998/lisboa-walk). Realizzato con assistenza AI guidata da foto e misure reali.
