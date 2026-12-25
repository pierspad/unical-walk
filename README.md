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
  <a href="https://terrawalk-labs.github.io/unical-walk/">
    <img src="docs/assets/cta-esplora.svg" width="380" alt="ESPLORA ADESSO — Apri UniCal 3D" />
  </a>
</p>

<p align="center">
  <a href="https://github.com/terrawalk-labs/unical-walk/releases/latest"><img src="https://img.shields.io/github/v/release/terrawalk-labs/unical-walk?label=version" alt="Release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/terrawalk-labs/unical-walk" alt="License" /></a>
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

## Flusso completo (dal telefono al 3D)

1. **Stampa il kit A4 al 100%** → [`data/calibration/print_kit_a4/A4_unical_print_kit_ALL.pdf`](data/calibration/print_kit_a4/A4_unical_print_kit_ALL.pdf) (1 **ChArUco `10×7`** con marker `4x4_50` da `19 mm` + 8 AprilTag `tag36h11` da `160 mm`).
2. **Acquisisci con [OrbisCam](https://github.com/terrawalk-labs/orbiscam):** calibrazione una tantum, foto sferiche 360° per Google Maps e video + sensori + audio per il 3D.
3. **Installa dipendenze Arch/CachyOS:** `./pipeline/setup_arch_deps.sh` (COLMAP `BUILD_CUDA=OFF` + OpenMVS headless).
4. **Esegui la pipeline numerata:** [`pipeline/README.md`](pipeline/README.md) (`00` audit hardware → `01` dataset → `02` keyframe → `03` calibrazione → `04` AprilTag → `05` COLMAP → `06` OpenMVS → `07` allineamento → `08` GLB → `09` report → `10` Google Maps 360°).
5. **Controlla le 21 zone:** [`data/ground_truth/ground_level_checks.json`](data/ground_truth/ground_level_checks.json) e la [GUI pubblica](https://terrawalk-labs.github.io/unical-walk/survey.html).

## Docs

[Piano fotogrammetrico](docs/PHOTOGRAMMETRY_PIPELINE_PLAN.md) · [Architettura](docs/ARCHITECTURE.md) · [Unity / VR](docs/UNITY_VR_GUIDE.md)

## Credits

Open data: **OpenStreetMap contributors** (ODbL) e **AWS / Mapzen Terrain Tiles** (Terrarium). Ispirato a [lisboa-walk](https://github.com/ricardosilva1998/lisboa-walk). Realizzato con assistenza AI guidata da foto e misure reali.
