# Piano Architetturale — Pipeline Fotogrammetrica Locale `unical-walk`

> **Principio cardine:** i dati originali (`reference/photos/`, `reference/photos_private/`, `data/raw/`, `data/captures/`) restano **sempre immutabili**. Ogni output della pipeline separa esplicitamente i dati **osservati** (misure, coordinate GPS, EXIF, marker AprilTag, probe Google Earth) da quelli **stimati** (pose SfM, nuvola densa, mesh, quote interpolate).

---

## 1. Verifica Hardware Disponibile (CachyOS / Arch Linux)

Rilevamento diretto eseguito su questa macchina:

| Componente | Specifiche osservate |
|---|---|
| OS / Kernel | **CachyOS Linux** (Arch-based rolling), kernel `7.4.0-3-cachyos x86_64` |
| CPU | **AMD Ryzen 7 5800X** — 8 core / 16 thread |
| RAM | **31 GiB** totali (~22 GiB disponibili a riposo) + 31 GiB swap |
| GPU | **AMD Radeon RX 7800 XT** (Navi 32, RADV Vulkan 1.4, `rocm-smi` attivo, **no CUDA**) |
| Disco libero | **~243 GiB** liberi su 928 GiB (sufficiente per decine di segmenti locali) |
| Già installato | `blender`, `ffmpeg`/`ffprobe`, `exiftool`, `adb`, `node`/`npm`, `paru`, `opencv` (C++ di sistema), `numpy`, `pillow`, `shapely` |
| Mancante (da installare **solo dopo tua conferma**) | `colmap`, opzionale `glomap`, `openmvs`, `hugin`; in `.venv`: `opencv-python-headless`, `scipy`, `pupil-apriltags`, `open3d`, `trimesh` |

### Scelta tecnica per AMD RX 7800 XT (no CUDA)
La maggior parte delle guide di fotogrammetria presuppone NVIDIA CUDA. Sulla nostra RX 7800 XT la scelta open source più solida e veloce su Arch Linux è:
- **Sparse SfM:** **COLMAP** (SIFT OpenGL/CPU, oppure **GLOMAP** come mapper globale molto più veloce su CPU).
- **Dense MVS, Mesh e Texture:** **OpenMVS** in CPU multicore (sfrutta bene tutti i 16 thread del Ryzen 7 5800X e i 31 GiB di RAM senza dipendere da CUDA).
- **Calibrazione & AprilTag:** OpenCV + `pupil-apriltags` (`tag36h11`).
- **Ottimizzazione GLB per Three.js:** Blender headless (`export_yup=True`, decimazione LOD, texture integrate).

### Comandi di installazione (da eseguire **solo dopo approvazione**)
```bash
# Pacchetti Arch / CachyOS / AUR
sudo pacman -S hugin
paru -S colmap openmvs
# Opzionale (mapper globale veloce):
paru -S glomap

# Pacchetti Python nel .venv locale
.venv/bin/pip install opencv-python-headless scipy pupil-apriltags open3d trimesh
```

---

## 2. Analisi Dataset Sperimentale Esistente (`01_audit_dataset.py`)

Prima di progettare la pipeline completa abbiamo analizzato in sola lettura i dati già presenti nel repository:

1. **Mapillary (`reference/photos/open_mapillary/`)**
   - **568 immagini su disco** corrispondenti alle 568 chiavi in `metadata.json` (in precedenza `tools/build_survey_data.py` le contava come `0` perché gestiva solo liste e non dizionari `dict_by_id` — bug corretto!).
   - **7 sessioni temporali** (segmentazione con gap > 10 min):
     - Sessione 1 (2023-05-20): 149 foto, durata 1151 s, `Δt` mediano **4.9 s**
     - Sessione 2 (2015-05-15): 132 foto, durata 442 s, `Δt` mediano **2.2 s**
     - Sessione 3 (2015-05-15): 105 foto, durata 258 s, `Δt` mediano **2.2 s**
     - Sessione 4 (2015-05-15): 85 foto, durata 225 s, `Δt` mediano **2.2 s**
     - Sessione 5 (2016-02-09): 62 foto, durata 134 s, `Δt` mediano **2.2 s**
     - Sessione 6 (2016-02-04): 34 foto, durata 90 s, `Δt` mediano **2.2 s**
   - **0 foto sferiche 360°** (`is_pano=false`).
   - **EXIF strippati**: `Make`/`Model`/`FocalLength` assenti nei JPEG Mapillary scaricati. Utili per texture/copertura di riferimento, ma per una ricostruzione metrica fedele serve acquisire video grezzi calibrati.
   - **Buco critico:** `coverage.json` segnala **0 foto Mapillary** nella zona `bridge_north`.
2. **Foto di riferimento e private**
   - `reference/photos/01..07`: foto pubbliche di riferimento per aree chiave.
   - `reference/photos_private/google_earth_2026_12_25/`: 8 screenshot/riferimenti privati locali (gitignored).
3. **Ground-truth metrico già consolidato**
   - `data/ground_truth/unical_measurements.json`: probe altimetrici Google Earth (strada sottopasso DeMaCS 211 m, parcheggio est 213 m, ponte 223 m, tetti 29B/30B 234 m, piazza sud 219.5 m, pensiline 218.5 m).
   - LiDAR PST-A Ministero Ambiente **non copre** la collina di Arcavacata (confermato nel file).

**Conclusione:** il primo segmento pilota ideale per testare la pipeline completa quando acquisirai il primo video Android è il **cortile DeMaCS (Cubi 29B–34B)**, perché ha già i probe altimetrici osservati e un riferimento visivo chiaro.

---

## 3. Architettura Modulare Numerata (`pipeline/00` → `10`)

Ogni stadio emette JSON compatti e riproducibili in `data/pipeline_runs/<segmento>/` (i pesanti file intermedi `colmap/`, `openmvs/`, `frames/` sono in `.gitignore`):

```text
data/captures/<sessione>/         [SOLA LETTURA: video + GPX/IMU + foto calib.]
        │
        ├─ 00_check_hardware.py   -> data/pipeline_runs/hardware_report.json
        ├─ 01_audit_dataset.py    -> data/pipeline_runs/dataset_audit.json
        ├─ 02_extract_keyframes.py-> frames/ + frames_manifest.json (sharpness + sync GPX)
        ├─ 03_calibrate_camera.py -> checkerboard_9x6_30mm.svg/.png + calibration/<cam>.json
        ├─ 04_detect_apriltags.py -> apriltags.json (tag36h11, scale metriche)
        ├─ 05_run_sfm_colmap.py   -> colmap/sparse_estimated/ + sfm_report.json
        ├─ 06_reconstruct_openmvs.py -> openmvs/scene_textured.obj + openmvs_report.json
        ├─ 07_align_segments.py   -> alignment.json (Umeyama s,R,t + RMSE su ancore)
        ├─ 08_export_glb_threejs.py -> exports/web/segments/<seg>.glb (Blender +Y up)
        ├─ 09_quality_report.py   -> quality_report.json + quality_report.md
        └─ 10_google_maps_360.py  -> check-pano / tag-pano (GPano XMP) / check-svs
```

### Contratto `observed` vs `estimated`
- **Observed:** video/frame originali, timestamp sensori, parametri scacchiera (`square_mm`), pose/ID AprilTag rilevati, probe altimetrici manuali, coordinate OSM verificate.
- **Estimated:** pose camera COLMAP, punti 3D sparsi/densi, mesh OpenMVS, trasformazione di allineamento `(s, R, t)`, quote interpolate dove non esistono probe diretti.

---

## 4. Copertura Ground-Level Checks (21 Zone) & GUI Pubblica vs Locale

Tutte le **21 zone** del campus sono ora raccolte in un'unica sorgente di verità (`data/ground_truth/ground_level_checks.json`) con coordinate verificate dall'estratto OSM locale, priorità (`P0` / `P1` / `P2`), stato del controllo a terra (`verified` / `partial` / `needs_ground_check`) e separazione `observed` vs `estimated`.

- **GUI Pubblica (GitHub Pages / `?preview=public`):** mostra **solo** la mappa delle zone dove servono più dati, le checklist di acquisizione, i link Google Earth/Street View e l'esportazione pin JSON per eventuali contributori. Nessun file privato, nessun dettaglio locale/hardware.
- **GUI Locale (`./0_start.sh` → `http://127.0.0.1:5174`):** sblocca il Control Center completo con 4 tab:
  1. **Mappa & Checks** (21 zone + Mapillary + conflitti OSM + annotazioni)
  2. **Traccia su Foto** (annotatore geometrico + upload privato gitignored)
  3. **Pipeline 3D (00→10)** (hardware, audit dataset, bottoni rapidi per gli step read-only/board, comandi copiabili)
  4. **Setup Mobile & 360°** (guida dual-use + tabella repository Android)

---

## 5. Setup Mobile Dual-Use: Gimbal, Scacchiera, Dual-Cam & Google Maps 360°

### Come si caricano foto sferiche e percorsi su Google Maps?
1. **Foto sferiche (Photo Sphere) → singolo file JPEG equirettangolare**
   - Rapporto d'aspetto rigorosamente **2:1** (es. `8192×4096` oppure minimo `3840×1920`, **≥7.5 MP**, **≤75 MB**).
   - Deve contenere i metadati **XMP `GPano`** (`UsePanoramaViewer=True`, `ProjectionType=equirectangular`, `FullPanoWidthPixels`, `FullPanoHeightPixels`, `PoseHeadingDegrees`) più GPS EXIF.
   - Si valida e tagga automaticamente (su copia, senza toccare l'originale) con:
     ```bash
     .venv/bin/python3 pipeline/10_google_maps_360.py tag-pano foto360.jpg \
       --lat 39.363092 --lon 16.226418 --heading 287 --out out_maps.jpg
     ```
2. **Percorsi continui (Street View Studio)**
   - Si carica un video **`.mp4`/`.mov` almeno 4K** (durata consigliata **2–60 min**, solo esterni).
   - Telemetria: **CAMM** incorporata oppure file **`.gpx`** compagno.
   - A piedi (<8 km/h) Street View Studio consiglia ~1 FPS; per la nostra fotogrammetria densa registriamo a 30 FPS e lasciamo estrarre i keyframe a `02_extract_keyframes.py`.

### Gimbal, sensori e calibrazione a scacchiera
- **Sì alla scacchiera OpenCV!** Abbiamo già generato `data/calibration/checkerboard_9x6_30mm.svg` (e `.png`). Stampala al **100% (no "Adatta alla pagina")** su supporto rigido, verifica con righello la barra da `50 mm`, e riprendila da varie angolazioni per 15–25 s prima del giro.
- **Impostazioni critiche sullo smartphone:** disattiva EIS / stabilizzazione digitale aggressiva (altrimenti le intrinseche variano frame-by-frame!), usa il gimbal per la stabilità meccanica, blocca fuoco ed esposizione (**AE/AF Lock**).
- **Doppia fotocamera (multi-cam):** tecnicamente possibile su Android Camera2 (`androidmulticam`/`DuoCamera`/`VIRec`), **ma** due lenti sullo smartphone hanno una baseline piccolissima (fronte/retro non condividono scena; ultra-wide + wide hanno zoom/FOV diversi e offset di pochi mm). Per la profondità metrica esterna in campus funziona **molto meglio** una singola camera main 4K calibrata su gimbal con movimento costante + 2 marker **AprilTag `tag36h11`** misurati col metro (es. sul lato lungo del cortile).

### Valutazione degli 8 repository Android segnalati

| Repository | Stato | Valutazione per `unical-walk` |
|---|---|---|
| `A3DV/VIRec` | Attivo | **Consigliato (base principale):** registra dual-cam, IMU (~100 Hz) e GPS su un clock unico. |
| `DavidGillsjo/VideoIMUCapture-Android` | Attivo | **Molto utile:** distingue OIS (ottica) da DVS/EIS (digitale) ed esporta metadati camera per SfM/SLAM. |
| `MobileRoboticsSkoltech/OpenCamera-Sensors` | Attivo | **Alternativa solida** (sostituisce il link non trovato `JD-DA/OpenCamera-Sensors-Limited`): video + accel/gyro/mag + frame timestamps. |
| `theclumsypirate/photosphere-android` | Attivo | **Consigliato per Google Maps 360°:** acquisizione guidata e stitching on-device di foto sferiche equirettangolari. |
| `TobiasWeis/android-multisensorgrabber-2` | Attivo | Utile come riferimento per logging semplice Camera2 + GPS + accel + gyro. |
| `dhiraj/androidmulticam` | Attivo | Demo tecnica Camera2 multi-camera (utile solo per test di compatibilità hardware sul tuo modello Android). |
| `iglaweb/DuoCamera` | Attivo | Utile per registrare fronte+retro simultanei, ma non genera baseline stereo metrica utile al 3D. |
| `crazyzyz/SLAMCam` & `JD-DA/OpenCamera-Sensors-Limited` | Non trovati pubblicamente | Probabilmente privati, rinominati o rimossi; preferire i fork attivi sopra. |

---

## 6. Prossimo Passo (in attesa di tua conferma)
1. Confermi l'installazione su Arch/CachyOS di `colmap`, `openmvs`, `hugin` e in `.venv` di `opencv-python-headless scipy pupil-apriltags open3d trimesh`?
2. Vuoi fare la prima acquisizione pilota di 1–2 minuti nel **cortile DeMaCS (Cubi 29B–34B)** con la scacchiera stampata? Appena carichi video + GPX/CSV in `data/captures/demacs_pilot/` potremo testare da cima a fondo la catena `01 → 09`.
