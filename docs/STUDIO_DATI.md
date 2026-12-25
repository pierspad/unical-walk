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
- **`Forme`** (topbar, ex *Suolo*): disegna poligoni sulla mappa per **Marciapiede (`+0.15 m` automatico con cordolo 3D)**, **Asfalto**, **Parcheggio**, **Pavimentazione**, **Prato**, **Passerella / Pensilina** o **Forma / Oggetto 3D**, con **Nome/tag** e **Altezza (m)**.

### 2. Editor viste (cattura 8 viste e calibrazione parete)

1. **Cattura guidata (`Acquisisci 8 viste`):** chiede il permesso di condivisione scheda **una sola volta**, naviga la stessa scheda Google Earth sulle direzioni mancanti (attendendo `7 s` e verificando che la schermata sia realmente cambiata), salva immagini **JPEG** leggere **solo in locale** (mai su GitHub), **chiude automaticamente la scheda Earth** riportandoti su Studio Dati e apre la **`Galleria (k/8)`**.
   - **Menu `⋯`** (in alto a destra): racchiude stato *Scheda collegata / Scollega*, *Riacquisisci questa vista*, *Attesa 7 s*, *Apri in Google Earth*, *Carica foto da file* ed *Elimina questa foto*.
   - I link Earth sono solo riferimento visivo manuale (consulta i [termini di utilizzo](https://www.google.com/help/terms_maps-earth/)).
2. **Calibra muro (`Calibra muro`):** scegli dalla sagometta il lato rivolto verso di te, controlla l'altezza **`H`** e clicca i **4 angoli della PARETE VERTICALE (non il tetto!)** in ordine:
   `1` basso-sinistra (a terra) → `2` basso-destra (a terra) → `3` alto-destra (tetto) → `4` alto-sinistra (tetto).
   Una griglia gialla tratteggiata `4×3` ti aiuta a verificare visivamente che il piano sia verticale.
3. **Disegna sulla parete:**
   - **Porta** / **Finestra**: trascina sulla parete — il rettangolo si adatta automaticamente alla **prospettiva a 4 angoli** della parete calibrata. Puoi trascinare qualunque angolo per rifinirlo.
   - **Scala** / **Rampa**: due clic di profilo dal basso verso l'alto (larghezza default `1,4 m`).
   - **Volume**: due clic lungo il bordo superiore (es. passerella o corpo sporgente) con profondità regolabile.
   - **Linea**: due clic su uno spigolo o bordo (`Maiusc` aggancia a `45°`).
   - **Tag**: etichetta opzionale applicata ai prossimi elementi disegnati.
   - **Guide ciano multi-vista**: gli elementi già tracciati su un'altra angolazione dello stesso lato compaiono tratteggiati in ciano sulle nuove viste calibrate.
4. **Correggere ed eliminare:**
   - Trascina qualunque angolo `1–4`, vertice di porta/finestra o estremo di linea direttamente sul canvas.
   - **Tasto destro** (o strumento **Gomma**) elimina subito l'elemento sotto il cursore (inclusa la calibrazione parete).
   - **`Ctrl+Z`** (o pulsante **`↶`**) annulla fino a 30 azioni nella vista attiva.
5. **Menu `⚙ Opzioni` e `Vedi in 3D`:**
   - **`Includi nel 3D pubblico (verificata)`**: quando attiva, promuove i tracciati di quella vista dal livello *bozza* al viewer pubblico.
   - **Quota da base** / **Arretramento**: per facciate interne parallele o rientranze.
   - **`Vedi in 3D`**: apre subito l'anteprima 3D privata con bozze incluse e pulsante *Esporta rilievi 3D · GLB*.

## Strumenti locali, ricerca e condivisione

- **Revisione foto locale (`Rivedi foto`):** disponibile solo in modalità locale (`127.0.0.1:5174`). Etichetta chiaramente **`Foto 2D (non 360°)`** vs **`Panoramica 360°`**, permette di approvare (`A`), eliminare (`D`/`Canc`) o caricare nuove foto/360° in locale.
- **Ricerca & directory UniCal:** accent-insensitive per cubi, dipartimenti/alias (`DeMaCS`, `DIMES`, `informatica`, `fisica`, ecc.), locali, vie e coordinate dirette (`39.3632, 16.2264`). Dati in [`data/ground_truth/campus_directory.json`](../data/ground_truth/campus_directory.json).
- **JSON e link condivisibili:** ogni edificio offre **Copia JSON**, **Scarica JSON** (dentro *Esporta dati JSON*) e link rapidi `?building=30A` o `?lat=...&lon=...`. Premendo **`C`** sulla mappa si copiano le coordinate WGS84 + ENU locali.
- **Privacy foto:** in modalità locale i file restano in cartelle escluse da Git (`.gitignore`). Online le immagini restano nella cache del browser; **Contribuisci** esporta `annotations.json` senza foto.
