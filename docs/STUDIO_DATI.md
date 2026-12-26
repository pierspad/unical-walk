# Studio Dati · Mappa 2D & Rilievo Edifici

Apri la [mappa 2D online](https://terrawalk-labs.github.io/unical-walk/survey.html) oppure lo **Studio locale** (`http://127.0.0.1:5174/`) dopo aver lanciato `./0_start.sh`.

## Flusso rapido in 2 passaggi

L'edificio 3D esiste già da **OpenStreetMap + LiDAR MASE 1×1 m**: **non devi ricalcare il tetto**. Lo Studio serve a correggere dati errati e aggiungere dettagli su **singole pareti verticali** o **forme a terra**.

### 1. Mappa 2D, layer LiDAR e Forme

- **Edifici:** clicca su un edificio per aprire il pannello laterale con **metriche copiabili con 1 clic** (Coordinate, Superficie, Suolo, Altezza, Tetto), pulsanti **`Open in`** (`3D`, `OSM`, `Maps`, `Link`) e il tasto **`Apri editor viste`** (non apre Google Earth automaticamente).
- **Layer `LiDAR`** (barra in basso a destra): colora tutti gli edifici in base alla qualità MASE:
  - **Verde** = `high` (tetto compatto e affidabile)
  - **Giallo** = `stepped` (tetto multilivello / corpi misti)
  - **Rosso** = `low` (post-rilievo o tetto irregolare/outlier)
  - **Blu** = corretto manualmente
- **Correzioni nel pannello edificio (`Dettagli`):**
  - **Tipologia:** etichetta il modello ricorrente (`Cubo 2 piani`, `Cubo 4/5/6 piani`, `Torre ponte`, `Residenza`, `Passerella / Pensilina`).
  - **Piani / Piani verificati** e **Altezza (m)** (override manuale).
  - **Ignora LiDAR:** esclude il dato LiDAR automatico di quell'edificio al prossimo rebuild.
- **Parcheggi, piazze e locali cliccabili:** oltre agli 858 edifici, sulla mappa puoi cliccare e tracciare anche **parcheggi** (toggle **`Parcheggi`**, default attivo), **piazze** e **locali** (mense, bar, biblioteche — con pulsante rapido *Apri edificio ospite* se dentro un cubo). Per parcheggi e piazze lo Studio proietta il perimetro piatto a terra (`Perimetro parcheggio` / `Piazza`).
- **`Forme`** (topbar, ex *Suolo*): disegna poligoni sulla mappa per **Marciapiede (`+0.15 m` automatico con cordolo 3D)**, **Asfalto**, **Parcheggio**, **Pavimentazione**, **Prato**, **Passerella / Pensilina** o **Forma / Oggetto 3D**, con **Nome/tag** e **Altezza (m)**.

### 2. Editor viste (cattura 8 viste e calibrazione parete)

1. **Cattura automatica (`Acquisisci 8 viste`):** in **locale** avvia **Chromium headless** in background (tramite `web/tools/capture_earth.mjs` e streaming NDJSON su `POST /api/capture-earth-views`), senza richiedere permessi di condivisione schermo né cambiare scheda; **regola automaticamente l'inclinazione anti-ostacoli** (`computePose` controlla la visuale 3D rispetto agli edifici vicini più alti), **salva l'esatta posa camera restituita da Google Earth (`pose.actual`)**, chiude automaticamente i popup promozionali Flutter, salva immagini **JPEG** leggere **solo in locale** (mai su GitHub, profilo persistente in `reference/photos_private/.earth_profile` escluso da Git) e apre la **`Galleria (k/8)`**. **Online** usa invece il fallback guidato su finestra popup dedicata (`displaySurface: "window"`).
   - **Menu `⋯`** (in alto a destra): racchiude stato *Scheda collegata / Scollega* (solo modalità online), *Riacquisisci questa vista*, *Attesa 2 s*, selettori **`Inclinazione` / `Distanza`**, **`Segna vista coperta / Salta`** (esclude la vista dal solver e dalla conferma progressiva), *Apri in Google Earth*, *Carica foto da file* ed *Elimina questa foto*.
   - I link Earth sono solo riferimento visivo manuale (consulta i [termini di utilizzo](https://www.google.com/help/terms_maps-earth/)).
2. **Predizioni 3D automatiche (`Tetto`, `Parete 1..N`) e conferma progressiva:**
   - Appena apri una foto, lo Studio proietta automaticamente dal modello OSM + LiDAR (usando **`pose.actual`** quando presente) le aree semitrasparenti colorate (**`~ Tetto`** in oro, **`~ Parete 1..N`** in terracotta, **`~ Perimetro parcheggio`** in azzurro) con bordo tratteggiato. Quando esistono aree `Parete`, i vecchi quadrati gialli `1–4` restano nascosti così non bloccano il trascinamento.
   - Con lo strumento **`Sposta`** (default) trascini i singoli angoli per adattarli alla foto (**gli angoli condivisi tra tetto e pareti si spostano insieme**; tieni `Alt` per scollegarli), oppure trascini dentro l'area per spostarla interamente; il campo **`Nome / Tag`** rinomina subito l'area selezionata.
   - Con **`+ Area`** disegni poligoni personalizzati con nome libero (es. *Passerella*, *Terrazza* — doppio clic, clic sul primo punto o `Invio` per chiudere).
   - Clicca **`✓ Conferma e prossima →`**: segna tutte le aree di questa foto come confermate (**bordo solido `✓`**), affina il modello 3D locale (`model3d`: traslazione, altezza, offset camera e FOV) usando tutte le viste confermate, ricalcola le predizioni sulle foto successive e passa automaticamente alla prossima vista!
3. **Disegna dettagli sulla parete:**
   - **Porta** / **Finestra**: si agganciano automaticamente alla `Parete` su cui inizi a trascinare e creano **quadrilateri a 4 angoli in prospettiva** trascinabili.
   - **Scala** / **Rampa**: due clic di profilo dal basso verso l'alto (larghezza default `1,4 m`).
   - **Volume**: due clic lungo il bordo superiore con profondità regolabile.
   - **Linea**: due clic su uno spigolo o bordo (`Maiusc` aggancia a `45°`).
   - **Guide ciano multi-vista**: gli elementi già tracciati su un'altra angolazione dello stesso lato compaiono tratteggiati in ciano.
4. **Correggere ed eliminare:**
   - **Tasto destro** elimina qualsiasi area, porta, finestra, linea o calibrazione sotto il cursore.
   - **`Ctrl+Z`** (o **`↶`**) annulla fino a 30 azioni nella vista attiva.
5. **Menu `⚙ Opzioni` e `Vedi in 3D`:**
   - Contiene la sagometta manuale, `Calibra muro manuale`, **`Ricalcola predizioni 3D`**, **`Includi nel 3D pubblico`**, `Quota da base` e `Arretramento`.
   - **`Vedi in 3D`**: apre subito l'anteprima 3D privata con bozze incluse e pulsante *Esporta rilievi 3D · GLB*.

## Strumenti locali, ricerca e condivisione

- **Revisione foto locale (`Rivedi foto`):** disponibile solo in modalità locale (`127.0.0.1:5174`). Etichetta chiaramente **`Foto 2D (non 360°)`** vs **`Panoramica 360°`**, permette di approvare (`A`), eliminare (`D`/`Canc`) o caricare nuove foto/360° in locale.
- **Ricerca & directory UniCal:** accent-insensitive per cubi, dipartimenti/alias (`DeMaCS`, `DIMES`, `informatica`, `fisica`, ecc.), locali, vie e coordinate dirette (`39.3632, 16.2264`). Dati in [`data/ground_truth/campus_directory.json`](../data/ground_truth/campus_directory.json).
- **JSON e link condivisibili:** ogni edificio offre **Copia JSON**, **Scarica JSON** (dentro *Esporta dati JSON*) e link rapidi `?building=30A` o `?lat=...&lon=...`. Premendo **`C`** sulla mappa si copiano le coordinate WGS84 + ENU locali.
- **Privacy foto e annotazioni su GitHub:** `survey_server.py` normalizza `data/ground_truth/annotations.json` rimuovendo automaticamente i percorsi locali `"photo"`, i record vuoti e ordinando chiavi e viste in modo deterministico, così le annotazioni geometriche sono pulite e committabili su GitHub mentre foto e video (`*.mp4`, `*.mov`, `*.insv`, ecc.) restano esclusi da `.gitignore`. Online le immagini restano nella cache del browser; **Contribuisci** esporta `annotations.json` senza foto.
