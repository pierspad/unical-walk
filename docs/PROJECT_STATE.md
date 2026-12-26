# Project State & Agent Handoff — `unical-walk`

Documento pubblico e **privo di dati sensibili** pensato per dare continuità rapida a qualsiasi sviluppatore o agente AI che lavori su `terrawalk-labs/unical-walk` e `terrawalk-labs/orbiscam`.

---

## 1. Dati a disposizione (stato attuale e licenze)

| Dataset | Stato | Copertura / Numeri | Licenza | Dove vive |
|---|---|---|---|---|
| **OpenStreetMap (OSM)** | Attivo | 14.013 nodi, 1.949 way, 844 edifici modellati (99 cubi, 4 landmark, 741 contesto), 816 strade/vialetti/scale, 200 aree, 9 panchine, 76 venue | ODbL | `data/raw/` (gitignored) → `campus_map.json` |
| **MASE PST LiDAR 1×1 m (DTM + DSM)** | Attivo | DTM **100%** (53.599 celle) · Altezze su **858** edifici OSM: **`613` high**, **`121` stepped**, **`124` low** · CHM alberi: **483/2.950** scalati | `CC BY 4.0` | `data/ground_truth/lidar_heights.json` e `lidar_dtm_grid.json.gz` (raw in `data/raw/lidar_mase/`, gitignored) |
| **ESA WorldCover 2021 v200** | Attivo | ~850 istanze chioma arborea integrate nel campus | `CC BY 4.0` | `data/worldcover-2021.json.gz` |
| **AWS / Mapzen Terrarium** | Fallback | Usato solo se il DTM LiDAR locale manca | Open | `data/raw/elevation_tiles/` (gitignored) |
| **Microsoft Global ML Footprints** | Audit pronto | Script `tools/audit_footprints.py` genera candidati in `exports/footprint_candidates.json` | CDLA-Permissive-2.0 | Generabile on-demand |
| **Cache locale Mapillary** | Sola visualizzazione | **567** foto stradali 2D (**`0` panoramiche 360°**): 417 del 2015–2016 (`2048×1536`), 149 del 2023 (`2047×1153`), 1 striscia 2024 (`2046×493`); EXIF rimossi, **non usate dal build 3D**, 0 copertura su `bridge_north` | `CC BY-SA 4.0` | Solo disco locale (`*.jpg` gitignored) |
| **Mappatura dipartimenti UniCal** | Attivo | 14 dipartimenti / alias collegati ai Cubi | MIT (repo) | `data/ground_truth/campus_directory.json` |
| **Misure ground truth ponte/cubi** | Attivo | Quote scoperte/coperte, altezze torri/annex, 21 zone di verifica | MIT (repo) | `data/ground_truth/unical_measurements.json`, `ground_level_checks.json` |

### Note importanti sui limiti dei dati
- **DTM 1×1 m vs marciapiedi:** la griglia Blender (`10 m` step) + DTM `1×1 m` modella le macro-pendenze della valle, **non** i cordoli da `10–20 cm` tra asfalto e marciapiede. I marciapiedi rialzati e le zone di parcheggio vanno rifiniti come poligoni vettoriali in **Studio Dati → `Forme`**.
- **Foto Mapillary:** non sono 360° e hanno EXIF rimossi; decisione aperta con il maintainer se eliminare tutte le 567 foto locali o conservare solo le 149 del 2023.

---

## 2. Contratti tecnici principali

### `data/ground_truth/annotations.json` (versione estesa retrocompatibile)
- `buildings.<osm_id>`:
  - `levels` (int|null), `levels_verified` (bool)
  - `archetype` (string|null: `cubo_2p`, `cubo_4p`, `cubo_5p`, `cubo_6p`, `torre_ponte`, `residenza`, `passerella`, `altro`)
  - `height_override_m` (number|null, `1..150`) — letto da `tools/process_data.py` (`height_source = "survey"`)
  - `ignore_lidar` (bool) — letto da `tools/process_data.py` per scartare il LiDAR sull'edificio
  - `notes` (string)
  - `views.<DIR>` (`N|NE|E|SE|S|SW|W|NW`):
    - `photo` (string, **sempre rimosso** da `tools/build_survey_data.py` quando genera `web/public/survey/survey_data.json`)
    - `confirmed` (bool) — **solo se `hasPhoto` è vero** la vista viene segnata verde
    - `source` (`tab|file|mapillary_cc_by_sa`), `pose`
    - `regions`: `[{ id, kind: "roof"|"wall"|"custom", side?, label, pts: [[x,y],...], confirmed: bool, predicted: bool }]`
    - `registration`: `{ corners: [[x,y]×4], side: int, height: float, floor: float, inset: float, status: "draft"|"checked" }`
    - `lines`: `[{ kind: "edge"|"volume"|"stair"|"ramp", p0, p1, label?, depth?, finish?, width?, steps? }]`
    - `doors`: `[{ quad?: [[x,y]×4], x0, y0, x1, y1, room?, label?, type?, panic?, access? }]`
    - `windows`: `[{ quad?: [[x,y]×4], x0, y0, x1, y1, label? }]`
  - `model3d` (object|null): `{ dx, dy, dz, dh, ox, oy, fovScale }` affinato automaticamente da `web/src/projection3d.js` man mano che l'utente conferma più viste
- `surfaces`: `[{ kind: "sidewalk"|"asphalt"|"parking"|"paving"|"grass"|"walkway"|"structure", label?, height_m?, points: [[lon,lat],...], status: "draft"|"checked", source: "manual" }]`

### Build, test e QA
```bash
# Test e build frontend (genera chunk separati: main ~66 kB, survey ~80 kB, three-core/extras/bvh)
cd web && npm run build && npm test

# Rebuild completo 3D + validazione QA (necessario se cambiano blender/, config/ o tools/process_data.py)
.venv/bin/python3 tools/build_all.py --skip-fetch --no-render
.venv/bin/python3 tools/validate_assets.py
```

---

## 3. Cosa è stato appena completato
- **Viewer 3D:** minimappa 2D vettoriale DPR-aware da `campus_map.json` (colori 3D, cono FOV, anti-overlap etichette), Orbita "palla libera" (`WASD`, `Spazio`/`E` sali, `C`/`Q` scendi, `Shift` veloce), fix Z-fighting (`polygonOffset` + `camera.near` dinamico), comandi `<kbd>` leggibili, code-splitting Vite (`manualChunks`).
- **Studio Dati (`survey.html`):** layer `LiDAR` con legenda e override manuali (`Tipologia`, `Altezza`, `Ignora LiDAR`), `Forme` rialzate (`+0.15 m` con cordoli 3D), metriche edificio copiabili con 1 clic, `Open in` con icone monocromatiche, **cattura automatica `Acquisisci 8 viste` in Chromium headless** (in locale via `web/tools/capture_earth.mjs` + streaming NDJSON su `POST /api/capture-earth-views`, zero screen-share, chiusura popup Flutter, attesa `2 s`, JPEG q=0.90, profilo persistente locale ignorato da Git; fallback popup `displaySurface: "window"` online, Galleria 4×2), UI semplificata (`⋯` e `⚙ Opzioni`, barra help rimossa), **predizioni 3D colorate e rinominabili (`projection3d.js`: `Tetto`, `Parete 1..N`, `Perimetro parcheggio`, `+ Area`) con cattura `pose.actual` da Google Earth, compensazione `viewDz` per vista sulle foto legacy, trascinamento accoppiato degli angoli condivisi (senza quadrati gialli 1–4 bloccanti), framing automatico anti-ostacoli (`computePose` + override tilt/dist + `Segna vista coperta / Salta`), parcheggi/piazze/locali cliccabili e `annotations.json` normalizzato per GitHub (senza `"photo"` e video esclusi da `.gitignore`)**, strumento `Sposta` default, **porte e finestre a 4 angoli prospettici con selezione parete intelligente**, guide ciano multi-vista (`unrectify`), trascinamento maniglie/poligoni, tasto destro elimina, `Ctrl+Z` undo, fix pallino verde stantio su viste senza foto + cache-busting `/api/photo/`, badge `Foto 2D (non 360°)` in revisione foto.
- **Pipeline / Docs:** `README.md` (CTA più larga senza sottotitolo, link rapidi, Credits riga per riga), `docs/STUDIO_DATI.md`, `docs/VIEWER_AND_DATA_TOOLS.md`, questo `docs/PROJECT_STATE.md`.

---

## 4. Backlog prioritario per i prossimi agenti

### A. `unical-walk`
1. **Propagazione `archetype` in Blender (`blender/kits/cubo.py`):** quando un utente tagga un cubo (`cubo_2p`, `cubo_4p`, ecc.), riusare automaticamente facciate/porte/finestre tipizzate.
2. **Verifica dei 124 edifici `LiDAR low`:** usare il layer `LiDAR` in Studio Dati per annotare `height_override_m` o `ignore_lidar` sugli edifici più errati e lanciare un rebuild.
3. **Rifinitura parcheggi e marciapiedi:** importare poligoni `Forme` verificati (`parking`, `sidewalk` `+0.15 m`) in `tools/campus_surfaces.py` per ridurre il margine di errore rispetto a OSM.
4. **Copertura sul campo `bridge_north`:** unica zona del ponte priva di foto stradali locali.
5. **Viewer 360° interno in `survey.js`:** leggere EXIF GPS + `GPano:PoseHeadingDegrees` all'upload e renderizzare le panoramiche su sfera Three.js.
6. **Pulizia cache Mapillary:** attendere conferma maintainer (eliminare tutte le 567 o tenere le 149 del 2023).

### B. `orbiscam` (backlog da audit tecnico)
- **P0 — `frame_timestamps.csv` + telemetria Camera2 per-frame:** loggare `SENSOR_TIMESTAMP`, `EXPOSURE_TIME`, `ISO`, `LENS_FOCAL_LENGTH`, `LENS_FOCUS_DISTANCE`, `ROLLING_SHUTTER_SKEW`, `OIS_SAMPLES` e `video_start_elapsed_ns`.
- **P0 — Sensori ad alta frequenza e barometro:** spostare i sensori su `HandlerThread` (200 Hz+), aggiungere `TYPE_PRESSURE`, `TYPE_GYROSCOPE_UNCALIBRATED`, `TYPE_ACCELEROMETER_UNCALIBRATED` e `TYPE_GAME_ROTATION_VECTOR` in modalità video.
- **P0 — Blocco ottica video SfM:** impostare `LENS_OPTICAL_STABILIZATION_MODE_OFF`, fuoco fisso iperfocale e toggle lock AE/AWB.
- **P0 — Geotag 360° & privacy:** scrivere `GPSLatitude/Longitude/Altitude` EXIF + `GPano:PoseHeadingDegrees` (correzione `GeomagneticField`), collegare `PrivacyGpanoExporter` allo switch Impostazioni.
- **P0 — Script/risoluzione:** allineare `pull_sessions.sh` alla struttura `data/captures/<session>/` attesa da `pipeline/01_audit_dataset.py`; evitare il cap debug `2048 px` quando si acquisiscono sfere di produzione.
- **P1 — Calibrazione ↔ video, HDR AEB e stabilità:** parità risoluzione/aspect ChArUco (`16:9` video vs `4:3` still), bracketing **AEB 3 scatti (±2 EV)** con `MergeMertens` OpenCV, fix `NightCaptureExtensions` (`maxExposureTimeMs`/`maxIso`) e `NightFrameMerger.computeSharpness` (`stddev²` vs `mean²`), gating su velocità angolare giroscopica e telemetria termica/frame-drop.
- **P2 — Specialistici:** salvataggio opzionale RAW/DNG, sweep continuo guidato dal giroscopio, export bundle per stitching desktop 8K–12K.

---

## 5. Regole di igiene e privacy per tutti gli agenti
- **Mai committare** foto private (`reference/photos_private/`), foto Mapillary (`reference/photos/open_mapillary/*.jpg`), raster grezzi (`data/raw/`), file `.env`, token API, email, percorsi locali macchina o seriali dispositivo.
- Eseguire sempre `cd web && npm run build && npm test` prima di pushare modifiche frontend.
- Verificare con `git status` e `git diff --cached` l'assenza di file sensibili prima di ogni commit.
- Se si modificano `blender/`, `config/` o `tools/process_data.py`, l'hook `pre-push` richiede il rebuild GLB e QA (`tools/build_all.py --skip-fetch --no-render` + `tools/validate_assets.py`).
