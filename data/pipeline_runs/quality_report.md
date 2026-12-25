# Report Quantitativo Pipeline — `unical-walk`

- Generato: `2026-12-25T15:46:41.873806+00:00`
- Hardware pronto per SfM/MVS completo: **No (mancano pacchetti core)**
- Backend consigliato: `AMD OpenGL/Vulkan + CPU multicore (COLMAP/GLOMAP CPU-SIFT o OpenGL-SIFT + OpenMVS CPU; no CUDA)`

## Dataset Sperimentale (osservato)
- Mapillary su disco: **568** foto in **7** sessioni temporali
- Foto pubbliche `reference/photos/`: **21**
- Foto private locali (`reference/photos_private/`): **8**
- Sessioni Android in `data/captures/`: **0**

## Copertura Ground-Level Checks
- Zone totali: **21** (media base: **40.4%**)
- Verificate: **3** · Parziali: **6** · Da rilevare: **12**

### Zone Prioritarie (P0)
- Aula Magna "B. Andreatta" & PTU
- Sotto il Ponte & Ponte Coperto (tratto 3B–20B)
- Porte & Interni dei Cubi (campione 15B–25B)
- DeMaCS · Cubi 29B–34B
- Semicerchio Nord, TAU, Technest & Vermicelli

## Calibrazioni Fotocamera
- Nessuna calibrazione completata ancora (usa `03_calibrate_camera.py`).

## Segmenti Ricostruiti
- Nessun segmento ricostruito ancora (in attesa di dataset video + COLMAP/OpenMVS).
