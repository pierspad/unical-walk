# Viewer 3D, Viste Ripetibili & Strumenti Dati

## Controlli e impostazioni del Viewer 3D

Il viewer lavora rigorosamente in scala **1:1 (`1 unità = 1 m`)**. Le preferenze percettive sono separate dalla geometria e salvate in `localStorage` (con pulsante **Ripristina predefiniti** in *Visuale, luce e qualità*):

- **Modalità**: **`[1]`** Omino (`WASD` / click a terra / `V` 1ª–3ª persona) · **`[2]`** Auto · **`[3]`** Orbita libera.
- **Visuale e velocità default**: FOV orizzontale **`120°`** (convertito automaticamente nel FOV verticale Three.js, regolabile `45°–120°`), camminata **`8.0 m/s`**, corsa con `Maiusc` **`20.0 m/s`**.
- **Orbita `[3]`**: doppio click su un punto per mettere a fuoco, rotella per zoom ravvicinato verso il cursore (`0.35 m`), `WASD` / Frecce / `Q-E` per spostarsi liberamente (`Maiusc` accelera).
- **Scorciatoie**: click scena blocca il mouse (`Esc` lo libera) · **`M`** minimappa espansa · **`H`** comprime il pannello · **`U`** nasconde/ripristina l'interfaccia · **`L`** cambia livello ponte (Scoperto/Coperto) · **`R`** respawn.
- **Condivisione posizione**: il pulsante **Condividi posto** genera un link diretto al viewer (`?lat=...&lon=...&mode=...`), apre OpenStreetMap/Google Maps o copia le coordinate JSON.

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

Le immagini per edificio o coordinate finiscono in `exports/views/` (usa `--out` per cartelle personalizzate) con `poses.json` (posizione, target, FOV, dimensioni, matrici). Sono render del **modello sintetico** utili a verificare geometria e occlusioni.

## Aggiornamento dati geografici

Dalla radice del repository:

```bash
# Rasterio serve solo per scaricare una nuova copertura
.venv/bin/python tools/worldcover.py --output data/worldcover-2021.json.gz
.venv/bin/python tools/worldcover.py --bbox 16.224 39.360 16.228 39.365 --output exports/area.json
.venv/bin/python tools/audit_footprints.py
```

- `tools/worldcover.py` estrae le celle di copertura arborea contigue (classe 10 di ESA WorldCover 2021). Distingui sempre gli alberi mappati da OSM dalle posizioni campionate in aree boscate.
- `tools/audit_footprints.py` confronta le sagome [Microsoft Global ML Building Footprints](https://github.com/microsoft/GlobalMLBuildingFootprints) (Italia) tramite intersezione geometrica reale con la bbox configurata ed esporta i candidati in `exports/footprint_candidates.json`.

### LiDAR MASE (DTM + DSM GeoTIFF)

Sul portale self-service gratuito [MASE / Geoportale Nazionale](https://sim.mase.gov.it/portalediaccesso/mappe/#/viewer/new) (licenza `CC BY 4.0`), disegna un rettangolo sulla zona di interesse e spunta **solo**:
- **`LiDAR DTM Mosaic (Grid 1x1)`**
- **`LiDAR DSM First Mosaic (Grid 1x1)`**
*(Se manca `1x1`, usa le corrispondenti `Grid 2x2`. Ignora `Bathymetric`, `Terramare` e tutta la sezione `INSAR`.)*

Salva lo ZIP o i `.tif` in **`data/raw/lidar_mase/`** (già esclusa dal `.gitignore`: **non** caricare i raster pesanti su GitHub), poi estrai le altezze filtrate per ogni palazzo:

```bash
.venv/bin/python3 -m pip install rasterio   # solo la prima volta
.venv/bin/python3 tools/ingest_lidar.py
```

Lo script genera due output leggeri e sicuri da committare su GitHub (con attribuzione obbligatoria **`MASE Geoportale Nazionale PST (CC BY 4.0)`**):
- `data/ground_truth/lidar_heights.json` — quote terreno/tetto per edificio, 3 livelli di qualità (`high` tetto compatto, `stepped` multilivello, `low` post-rilievo/outlier) e `roof_hint` (`flat`/`pitched`/`stepped`).
- `data/ground_truth/lidar_dtm_grid.json.gz` — terreno bare-earth **DTM `1×1 m`** ricampionato sulla griglia del campus + **Canopy Height Model (`5 m`)** per scalare realisticamente gli alberi.

Al successivo `./0_start.sh --rebuild`, `tools/process_data.py` usa automaticamente il DTM `1×1 m` (disattivando il carving manuale Terrarium), le altezze reali degli edifici/tetti e il CHM per gli alberi, esponendo tutto anche in **Studio Dati 2D** e nell'esportazione **JSON**.

## Flusso completo (dal telefono al 3D)

1. **Stampa il kit A4 al 100%** → [`data/calibration/print_kit_a4/A4_unical_print_kit_ALL.pdf`](../data/calibration/print_kit_a4/A4_unical_print_kit_ALL.pdf) (1 **ChArUco `10×7`** `25 mm` con marker `4x4_50` da `19 mm` + 8 AprilTag `tag36h11` da `160 mm`).
2. **Acquisisci con [OrbisCam](https://github.com/terrawalk-labs/orbiscam):** calibrazione OpenCV una tantum per lente, foto sferiche `360°` (`GPano`) e video + sensori + audio per il 3D.
3. **Installa dipendenze Arch/CachyOS:** `./pipeline/setup_arch_deps.sh` (COLMAP `BUILD_CUDA=OFF` + OpenMVS headless).
4. **Esegui la pipeline numerata:** [`pipeline/README.md`](../pipeline/README.md) (`00` hardware → `01` dataset → `02` keyframe → `03` calibrazione → `04` AprilTag → `05` COLMAP → `06` OpenMVS → `07` allineamento → `08` GLB → `09` report → `10` Google Maps 360°).
5. **Controlla le 21 zone:** [`data/ground_truth/ground_level_checks.json`](../data/ground_truth/ground_level_checks.json) e la [GUI pubblica](https://terrawalk-labs.github.io/unical-walk/survey.html).
