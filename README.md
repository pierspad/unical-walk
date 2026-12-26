<p align="center">
  <img src="docs/assets/unical-walk-hero.png" width="100%" alt="UniCal Walk — Ponte Pietro Bucci e Cubi in 3D" />
</p>

<h1 align="center">
  <img src="docs/assets/unical-walk-logo.png" width="42" align="absmiddle" alt="" /> UniCal Walk &nbsp;&nbsp;
  <a href="https://terrawalk-labs.github.io/unical-walk/">
    <img src="docs/assets/cta-esplora.svg" width="275" align="absmiddle" alt="ESPLORA ADESSO" />
  </a>
</h1>

<p align="center">
  Campus 3D interattivo in scala metrica 1:1 dell'<strong>Università della Calabria</strong> per Web (Three.js), Unity e VR.
</p>

<p align="center">
  <strong>Campus 3D online:</strong> <a href="https://terrawalk-labs.github.io/unical-walk/">terrawalk-labs.github.io/unical-walk</a> ·
  <strong>Studio Dati &amp; Mappa 2D:</strong> <a href="https://terrawalk-labs.github.io/unical-walk/survey.html">terrawalk-labs.github.io/unical-walk/survey.html</a> ·
  <strong>GitHub:</strong> <a href="https://github.com/terrawalk-labs/unical-walk">github.com/terrawalk-labs/unical-walk</a>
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
./0_start.sh            # Viewer 3D + Studio locale (:5173 & :5174)
./0_start.sh --rebuild  # Rigenera dati + Blender + GLB + QA
```

Controlli: **`[1]`** Omino · **`[2]`** Auto · **`[3]`** Orbita libera · **`M`** Mappa · **`H`** Menù · **`U`** HUD.

## Documentazione

| Area | Guida |
|---|---|
| **Stato progetto & handoff** | [docs/PROJECT_STATE.md](docs/PROJECT_STATE.md) — dati disponibili, licenze, contratti tecnici, backlog `unical-walk` e `orbiscam` (zero dati sensibili) |
| **Studio Dati & Mappa 2D** | [docs/STUDIO_DATI.md](docs/STUDIO_DATI.md) — rilievo edifici, tracciamento, triage foto locale, ricerca e link condivisibili |
| **Viewer 3D & Tool Dati** | [docs/VIEWER_AND_DATA_TOOLS.md](docs/VIEWER_AND_DATA_TOOLS.md) — controlli, FOV/velocità, viste QA, WorldCover, Microsoft footprints e flusso completo |
| **Replicare ovunque** | [docs/REPLICATE_ANYWHERE.md](docs/REPLICATE_ANYWHERE.md) — checklist passo-passo Umano + LLM |
| **Pipeline fotogrammetrica** | [pipeline/README.md](pipeline/README.md) · [docs/PHOTOGRAMMETRY_PIPELINE_PLAN.md](docs/PHOTOGRAMMETRY_PIPELINE_PLAN.md) |
| **Portare UniCal su Unity** | [Da zero alla scena, passo per passo](docs/UNITY_PASSO_PASSO.md) · ZIP, glTFast, collider, alberi e aggiornamenti |
| **Traiettoria OrbisCam** | [Ricostruire un percorso in metri e usarlo nello Studio](docs/MISURE_MULTIVISTA.md#ricostruire-la-traiettoria-dal-video) |
| **Angoli, forme e video** | [Misure tra più viste](docs/MISURE_MULTIVISTA.md) · [Segui una facciata nei video OrbisCam](docs/MISURE_MULTIVISTA.md#parto-da-un-video-orbiscam) |
| **Architettura & Unity/VR** | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/UNITY_VR_GUIDE.md](docs/UNITY_VR_GUIDE.md) |

## Credits

- **OpenStreetMap** — dati vettoriali strade, edifici e aree (ODbL)
- **AWS / Mapzen Terrain Tiles** — elevazioni Terrarium di base
- **MASE — Geoportale Nazionale / PST LiDAR 1×1 m** — DTM/DSM e altezze edifici ([sim.mase.gov.it/pst](https://sim.mase.gov.it/pst/), `CC BY 4.0`)
- **ESA WorldCover 2021 v200** — copertura vegetale e suolo ([doi.org/10.5281/zenodo.7254221](https://doi.org/10.5281/zenodo.7254221), `CC BY 4.0`, Zanaga et al. 2022)
- **OrbisCam** — app Android di acquisizione panoramica ([github.com/terrawalk-labs/orbiscam](https://github.com/terrawalk-labs/orbiscam))
- **lisboa-walk** — ispirazione progettuale ([github.com/ricardosilva1998/lisboa-walk](https://github.com/ricardosilva1998/lisboa-walk))
