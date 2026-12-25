# Viewer 3D, Viste Ripetibili & Strumenti Dati

## Controlli e impostazioni del Viewer 3D

Il viewer lavora rigorosamente in scala **1:1 (`1 unità = 1 m`)**. Le preferenze percettive sono separate dalla geometria e salvate in `localStorage` (con pulsante **Ripristina predefiniti** in *Visuale, luce e qualità*):

- **Modalità:** **`[1]`** Omino · **`[2]`** Auto · **`[3]`** Orbita libera.
- **Omino `[1]`:** `WASD` muovi · `Shift` corri · `Spazio` salta · `Click` guarda (mouse-look) · `V` 1ª/3ª persona · `L` livello ponte · `R` respawn.
- **Auto `[2]`:** `W/S` gas/retro · `A/D` sterza · `Spazio` freno · `Shift` turbo · trascina per guardare · `R` respawn.
- **Orbita libera `[3]`:** `WASD` muovi · `Spazio`/`E` sali · `C`/`Q` scendi · `Shift` veloce (`2.6×`) · tasto sinistro ruota · destro sposta · rotella zoom · **doppio click** vola sul punto.
- **Visuale e velocità default:** FOV orizzontale **`120°`** (`45°–120°`), camminata **`8.0 m/s`**, corsa **`20.0 m/s`**.
- **Minimappa 2D vettoriale (`M`):** renderizzata via Canvas 2D DPR-aware direttamente da `campus_map.json` (zero overhead WebGL), con colori stile 3D (Cubi terracotta, ponte evidenziato, aree verdi/parcheggi/acqua), **cono FOV colorato** sincronizzato al frame, etichette anti-sovrapposizione e click-to-teleport.
- **Anti Z-fighting:** `UniCal_GroundLayers` usa `polygonOffset` dedicato (più marcato per la segnaletica bianca) e in modalità Orbita `camera.near` scala dinamicamente con la distanza (`0.15–18 m`) per preservare la precisione del depth buffer dall'alto.
- **Bundle Vite:** `web/vite.config.js` separa `three-core`, `three-extras`, `three-bvh`, `main` e `survey` tramite `manualChunks` così il codice applicativo resta sotto `80 kB` per pagina.

## Viste ripetibili (QA & GitHub Actions)

GitHub Actions renderizza automaticamente il modello prima di ogni release e aggiorna l'immagine hero se i pixel cambiano. Per riprodurre le viste in locale con Node 22 e Chromium:

```bash
cd web
npm ci
./node_modules/.bin/playwright-core install chromium --only-shell
npm run capture -- --hero
npm run capture -- --building 30A
npm run capture -- --lat 39.363206 --lon 16.226459 --distance 55 --tilt 30 --headings 0,90,180,270
```

Le immagini finiscono in `exports/views/` con `poses.json` (posizione, target, FOV, dimensioni, matrici).

## Aggiornamento dati geografici

Dalla radice del repository:

```bash
.venv/bin/python tools/worldcover.py --output data/worldcover-2021.json.gz
.venv/bin/python tools/worldcover.py --bbox 16.224 39.360 16.228 39.365 --output exports/area.json
.venv/bin/python tools/audit_footprints.py
```

- `tools/worldcover.py` estrae la copertura arborea contigua (classe 10 ESA WorldCover 2021).
- `tools/audit_footprints.py` confronta le sagome Microsoft Global ML Building Footprints (Italia) con la bbox configurata ed esporta `exports/footprint_candidates.json`.

### LiDAR MASE (DTM + DSM GeoTIFF) & limiti su marciapiedi

Sul portale gratuito [MASE / Geoportale Nazionale](https://sim.mase.gov.it/portalediaccesso/mappe/#/viewer/new) (`CC BY 4.0`), seleziona:
- **`LiDAR DTM Mosaic (Grid 1x1)`**
- **`LiDAR DSM First Mosaic (Grid 1x1)`**
*(Ignora `Bathymetric`, `Terramare` e `INSAR`.)*

Salva i file scaricati in `data/raw/lidar_mase/` (gitignored) e lancia:

```bash
.venv/bin/python3 tools/ingest_lidar.py
```

Output leggeri e committabili:
- `data/ground_truth/lidar_heights.json` — quote terreno/tetto per edificio, qualità (`high`, `stepped`, `low`) e `roof_hint`.
- `data/ground_truth/lidar_dtm_grid.json.gz` — DTM bare-earth `1×1 m` + Canopy Height Model (`5 m`) per scalare gli alberi.

**Pendenze vs marciapiedi:** il DTM `1×1 m` (ricampionato sulla griglia `10 m` del terreno Blender) cattura correttamente le **macro-pendenze della valle** e dei viali, mentre i **cordoli da `10–20 cm`** tra asfalto e marciapiede sono sotto la soglia di risoluzione/rumore del rilievo aereo e vanno definiti geometricamente come poligoni vettoriali in **Studio Dati → `Forme`** (`height_m: 0.15`).

**Override manuali:** `tools/process_data.py` legge da `data/ground_truth/annotations.json` i campi opzionali **`ignore_lidar`** (esclude il LiDAR di quell'edificio) e **`height_override_m`** (`1–150 m`, `height_source: "survey"`), modificabili direttamente nella GUI.

## Flusso completo (dal telefono al 3D)

1. **Stampa kit A4 al 100%** → [`data/calibration/print_kit_a4/A4_unical_print_kit_ALL.pdf`](../data/calibration/print_kit_a4/A4_unical_print_kit_ALL.pdf).
2. **Acquisisci con [OrbisCam](https://github.com/terrawalk-labs/orbiscam):** calibrazione ChArUco una tantum per lente, foto sferiche `360°` (`GPano`) e video + sensori + audio per SfM.
3. **Dipendenze Arch/CachyOS:** `./pipeline/setup_arch_deps.sh` (COLMAP `BUILD_CUDA=OFF` + OpenMVS headless).
4. **Pipeline numerata:** [`pipeline/README.md`](../pipeline/README.md) (`00` → `10`).
5. **Controlli a terra:** [`data/ground_truth/ground_level_checks.json`](../data/ground_truth/ground_level_checks.json) e [Studio Dati](https://terrawalk-labs.github.io/unical-walk/survey.html).
