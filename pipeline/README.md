# Pipeline Fotogrammetrica Modulare — `unical-walk`

Pipeline locale, automatizzata, ripetibile e open source (Arch / CachyOS Linux) per la ricostruzione 3D metrica del campus dell'Università della Calabria.

> **Regola fondamentale:** i dati originali in `reference/photos/`, `reference/photos_private/`, `data/raw/` e `data/captures/` non vengono **mai** modificati né cancellati. Ogni output separa sempre valori `observed` (misurati/rilevati) e `estimated` (ricostruiti/stimati).

## Ordine di esecuzione (numerato)

| # | Script | Funzione | Stato con `.venv` attuale |
|---|---|---|---|
| `00` | `pipeline/00_check_hardware.py` | Verifica CPU, RAM, GPU AMD/NVIDIA, disco, tool CLI e pacchetti Python | ✅ Pronto |
| `01` | `pipeline/01_audit_dataset.py` | Analisi read-only di Mapillary, foto private, `reference/` e sessioni `data/captures/` (sync GPS/IMU) | ✅ Pronto |
| `02` | `pipeline/02_extract_keyframes.py` | Estrazione automatica fotogrammi nitidi, non ridondanti e sincronizzati GPX/CSV | ✅ Pronto (`ffmpeg` + NumPy/PIL; meglio con `cv2`) |
| `03` | `pipeline/03_calibrate_camera.py` | Genera scacchiera metrica SVG/PNG (`--generate-board`) e calibra fotocamera OpenCV (`--calibrate`) | ✅ Board pronta / ⏳ `--calibrate` richiede `cv2` |
| `04` | `pipeline/04_detect_apriltags.py` | Rileva marker `tag36h11` e coppie metriche di scala | ⏳ Richiede `pupil-apriltags` o `cv2` |
| `05` | `pipeline/05_run_sfm_colmap.py` | Ricostruzione sparse SfM con COLMAP/GLOMAP (OpenGL/CPU su AMD RX 7800 XT) | ⏳ Richiede `colmap` (o `glomap`) |
| `06` | `pipeline/06_reconstruct_openmvs.py` | Nuvola densa, mesh, raffinamento e texture con OpenMVS (CPU multicore, no CUDA) | ⏳ Richiede `OpenMVS` |
| `07` | `pipeline/07_align_segments.py` | Allineamento progressivo segmenti via ancora metrica / AprilTag / Umeyama / ICP | ✅ Umeyama base / ⏳ ICP richiede `open3d` |
| `08` | `pipeline/08_export_glb_threejs.py` | Conversione ENU→`+Y` up, decimazione LOD, export GLB per Three.js e QA | ✅ Pronto (`blender` installato) |
| `09` | `pipeline/09_quality_report.py` | Report quantitativo finale JSON + Markdown (copertura, errori, zone mancanti) | ✅ Pronto |
| `10` | `pipeline/10_google_maps_360.py` | Verifica e tagging `GPano` XMP per foto sferiche Google Maps + check video Street View Studio | ✅ Pronto (`exiftool` + `ffprobe`) |

## Quick Start (zero dipendenze aggiuntive)

```bash
.venv/bin/python3 pipeline/00_check_hardware.py
.venv/bin/python3 pipeline/01_audit_dataset.py
.venv/bin/python3 pipeline/03_calibrate_camera.py --generate-board
.venv/bin/python3 pipeline/09_quality_report.py
```

Per l'architettura completa, l'hardware AMD RX 7800 XT e i comandi di installazione Arch Linux (da eseguire solo dopo conferma), consulta [docs/PHOTOGRAMMETRY_PIPELINE_PLAN.md](../docs/PHOTOGRAMMETRY_PIPELINE_PLAN.md).
