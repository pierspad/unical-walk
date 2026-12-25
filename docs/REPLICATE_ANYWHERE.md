# Replicare un Campus / Quartiere 3D Ovunque (Checklist Umano + LLM)

Questa guida permette a chiunque di clonare **`unical-walk`** + **[OrbisCam](https://github.com/terrawalk-labs/orbiscam)** e ricostruire **qualsiasi campus, quartiere o città** in scala metrica **1:1**, pronti per **Web (Three.js)**, **Unity** e **VR**, mantenendo separati:
- il lavoro **umano** (raccoglitore di dati, verifica sul campo, misure laser, conferma visiva);
- il lavoro **LLM + script** (ETL open data, Blender, GLB, ottimizzazione LOD, QA, UI).

---

## Checklist Passo-Passo

### Fase 1 — Definire l'area e i dati open (LLM + Script)
- [ ] Clona `unical-walk` e `orbiscam`.
- [ ] Scegli `origin` (`lat`, `lon`) e `bbox` (`south`, `west`, `north`, `east`) e aggiorna `config/project.json` (o usa `tools/fetch_region.py --name <luogo> --south ... --west ... --north ... --east ...`).
- [ ] Scarica solo **fonti aperte e legali**:
  - [x] **OpenStreetMap (ODbL)** / **Overture Maps** (edifici, strade, vialetti, scale, alberi, panchine, POI).
  - [x] **AWS / Mapzen Terrarium DEM** (quota base del terreno).
  - [x] **ESA WorldCover (`CC BY 4.0`)** (copertura arborea via `tools/worldcover.py`).
  - [x] **Mapillary (`CC BY-SA 4.0`)** e **Wikimedia Commons** (foto stradali geotaggate).
  - [x] **MASE Geoportale Nazionale / PST LiDAR `1×1 m` (`CC BY 4.0`)** (portale self-service `sim.mase.gov.it` + `tools/ingest_lidar.py` → altezze edifici, DTM bare-earth e CHM alberi).
  - [ ] Altri portali regionali / comunali (es. DBT/CTR) verificando licenza, epoca e datum verticale.
  - [ ] **Vietato:** scraping automatico o ricostruzione 3D da Google Earth / Street View / Google Maps.
- [ ] Esegui `tools/process_data.py` e controlla `data/processed/*.json` (coordinate ENU metriche in `+X Est, +Y Nord, +Z Su`).

### Fase 2 — Directory dei nomi e mappa 2D (Umano + LLM)
- [ ] Crea/aggiorna `data/ground_truth/campus_directory.json` (edifici, dipartimenti, mense, servizi, alias di ricerca).
- [ ] Esegui `.venv/bin/python3 tools/build_survey_data.py` per rigenerare `campus_map.json` e `survey_data.json`.
- [ ] Apri lo Studio locale (`./0_start.sh` → `http://127.0.0.1:5174`).
- [ ] Usa **`Rivedi foto`** per approvare (`A`) o eliminare (`D`) le foto Mapillary errate/coperte.
- [ ] Annota piani reali, ingressi, sottopassi, scale e rampe usando il tool di tracciamento o `Copia JSON`.

### Fase 3 — Stampa del kit e calibrazione fotocamera (Umano + OrbisCam)
- [ ] Genera o scarica il kit canonico da `orbiscam/calibration/generate_print_kit.py`:
  - **`FOGLIO C0` (unico obbligatorio per partire)**: **ChArUco `10×7`** (`9×6` angoli interni, quadrato `25 mm`, marker `4x4_50` da `19 mm`).
  - **`FOGLI M00–M07` (opzionali)**: **AprilTag `tag36h11`** (`160 mm`, ID `00–07`) — servono solo più avanti se fai rilievi su pareti spoglie o allineamenti automatici multi-sessione.
- [ ] **Stampa `FOGLIO C0` al 100%** (NO "Adatta alla pagina") su carta opaca e incolla su supporto rigido piatto.
- [ ] Controlla col righello la **barra da `50 mm`**.
- [ ] Installa OrbisCam sul telefono (`./scripts/install_phone.sh --launch` oppure scarica l'APK da GitHub Releases).
- [ ] Apri **OrbisCam → Calibrazione & Lenti**, scegli la lente fisica (Main/Ultrawide/Tele), scatta le 12 pose guidate e premi **`Calibra lente (OpenCV)`** (`RMS < 0.8 px` ottima, `0.8–1.5 px` buona). Non serve portarsi dietro il foglio sul campo finché non cambi lente/risoluzione/EIS.

### Fase 4 — Acquisizione sul campo (Umano)
- [ ] Strategia **ibrida** (minimo sforzo, massima resa in Unity):
  1. Geometria strutturale 1:1 da Open Data + **2–3 misure col distanziometro laser / metro** per edificio (larghezza lato, passo pilastri, altezza piano terra).
  2. Foto/fotogrammetria mirata solo per **texture PBR pulite** (giornata nuvolosa, luce diffusa) e **landmark unici** — per edifici con finestre e spigoli nitidi parti **senza marker**.
  3. **OrbisCam → Registra Video + Sensori** con **EIS OFF**, lente calibrata, **2 s fermo a inizio e fine**, e **misure/posizione dette a voce** nel video (aggiungi `FOGLI M00–M07` solo se vuoi ancore automatiche su zone povere di dettagli).
  4. **OrbisCam → Scatta Foto 360°** pulite (senza marker) per panoramiche equirettangolari con tag `GPano`.
- [ ] Scarica le sessioni su PC con `orbiscam/scripts/pull_sessions.sh ../<tuo-progetto>/data/captures`.

### Fase 5 — Pipeline 3D, ottimizzazione e verifica (LLM + Script)
- [ ] Esegui `pipeline/00` → `09` (`00_check_hardware`, `01_audit_dataset`, `02_extract_keyframes`, `03_calibrate_camera`, `04_detect_apriltags`, `05_run_sfm_colmap`, `06_reconstruct_openmvs`, `07_align_segments`, `08_export_glb_threejs`, `09_quality_report`).
- [ ] Esegui `./0_start.sh --rebuild` per generare `exports/unity/*.glb` (modulari per collider/prefab Unity 1:1) e `web/public/models/unical_campus.glb`.
- [ ] Esegui i test: `cd web && npm run build && npm test`.
- [ ] Verifica visivamente nel viewer 3D (con **Omino `[1]`**, **Auto `[2]`**, **Orbita libera `[3]`**) e condividi eventuali punti da correggere col tasto **`Condividi posto`** (`?lat=...&lon=...&mode=...`).

### Fase 6 — Pubblicazione pulita
- [ ] Verifica che nessuna foto privata (`reference/photos_private/`), chiave API o video grezzo sia in `git status`.
- [ ] Pusha su `main`: GitHub Actions aggiorna release (`semantic-release`), immagine hero e GitHub Pages.

---

## Prompt pronto da dare a un LLM

Copia e incolla questo prompt quando inizi un nuovo luogo:

> *"Voglio replicare un campus/quartiere 3D in scala 1:1 usando il template `unical-walk` + `orbiscam`. Coordina il lavoro seguendo `docs/REPLICATE_ANYWHERE.md`: mantieni rigorosamente separati i dati **osservati** (misure laser, EXIF, AprilTag, calibrazione OpenCV) da quelli **stimati** (altezza da piani, alberi campionati, mesh SfM). Usa solo fonti aperte/legali (OSM, Overture, Terrarium DEM, WorldCover, Mapillary, portali regionali verificati, mie foto/360° — mai scraping da Google Earth/Street View). Dammi passi brevi e concreti distinguendo cosa devo fare io sul campo (raccoglitore/verificatore) da cosa esegui tu tramite script. Risparmia token riusando gli script esistenti invece di riscriverli. Il mio luogo è: **[NOME, COORDINATE/BBOX, OBIETTIVO]**."*
