<p align="center">
  <img src="docs/assets/unical-walk-hero.png" width="100%" alt="UniCal Walk — Ponte Pietro Bucci e Cubi in 3D" />
</p>

<h1 align="center">
  <img src="docs/assets/unical-walk-logo.png" width="42" align="absmiddle" alt="" /> UniCal Walk
</h1>

<p align="center">
  Campus 3D interattivo in scala metrica dell'<strong>Università della Calabria</strong> (Ponte Pietro Bucci, Cubi, Polifunzionale, Anfiteatro) per Web (Three.js), Unity e VR.
</p>

<p align="center">
  <a href="https://terrawalk-labs.github.io/unical-walk/">
    <img src="docs/assets/cta-esplora.svg" width="380" alt="ESPLORA ADESSO — Apri UniCal 3D" />
  </a>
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
./0_start.sh            # Viewer 3D + GUI Rilievi locale (http://127.0.0.1:5173 & :5174)
./0_start.sh --rebuild  # Rigenera OSM/DEM + Blender + GLB + QA
```

Controlli: **`[1]`** Omino (`WASD` / click a terra / `V` 1ª–3ª persona) · **`[2]`** Auto · **`[3]`** Orbita · Click sulla minimappa 3D.

## Studio Dati · rilievo di un edificio

Apri [la mappa 2D online](https://terrawalk-labs.github.io/unical-walk/survey.html) o [lo Studio locale](http://127.0.0.1:5174/) con `./0_start.sh`. Cerca **30A**. Se conosci il posto, indica prima i piani e annota da quale lato si entra. Distingui sempre l’ingresso al piano strada da quello sul ponte.

1. **Osserva**. La freccia di ogni direzione apre Google Earth centrato sull’edificio. N guarda verso nord dalla posizione a sud. Per 30A prova N e S, poi una diagonale se serve. «Apri prossima vista» sceglie una direzione libera. La posizione è una proposta calcolata dalla sagoma e dall’altezza stimata. Verifica che il cubo sia quello corretto e attendi che le superfici siano nitide.
2. **Acquisisci**. Usa solo immagini di cui è consentito l’uso. Per una scheda autorizzata torna allo Studio, scegli «Acquisisci scheda» e seleziona la scheda nel browser. In alternativa usa File o Ctrl+V. Verifica in anteprima che siano visibili il tetto, i due spigoli e la base. Scarta le viste coperte dagli alberi, fuori fuoco o con pannelli davanti. Conserva le attribuzioni. Mapillary è una ricerca separata di foto stradali locali.
3. **Traccia su foto tue o autorizzate**. Con Linea fai due clic sullo stesso bordo, per esempio dall’angolo superiore sinistro della facciata al piede del muro. Ripeti per lo spigolo destro, la gronda e il bordo a terra. Segui la prospettiva. Maiusc forza multipli di 45°, Esc annulla il segmento in corso. Non prolungare i tratti nascosti. Con Porta trascina un rettangolo sull’apertura. Con Scala fai due clic dal centro del primo gradino a quello dell’ultimo in salita, una rampa alla volta. Gomma rimuove un singolo segno.
4. **Correggi e salva**. «Rimuovi foto» conserva i tracciati. Confermare una nuova immagine nella stessa direzione li azzera perché cambiano le coordinate dei pixel. In locale premi Salva. Online le immagini restano nella memoria del browser e possono andare perse se la svuoti. Contribuisci esporta il JSON senza i file fotografici.

### Trasformare i tratti in geometria

Scegli una foto autorizzata di **una facciata piana**. Lo Studio propone il lato rivolto alla camera. Controlla il segmento evidenziato sulla sagoma, con nord in alto. Imposta l’altezza del muro, inizialmente stimata. Per un muro interno parallelo puoi indicare quanto arretra dalla facciata e la quota del pavimento rispetto alla base. Usa la stessa larghezza del lato selezionato come riferimento.

Premi **Allinea 4 angoli** e clicca nell’ordine base sinistra, base destra, alto a destra, alto a sinistra. La trasformazione prospettica porta i pixel sul rettangolo metrico. Un tratto esterno al piano, una porta implausibile o una scala vista frontalmente possono essere esclusi. Controlla il conteggio e l’anteprima. Per una foto senza quattro punti riconoscibili conserva le note come bozza.

- **Linea** crea un profilo sottile. **Volume** usa il bordo superiore e la profondità indicata per estrudere una sagoma dalla base. La profondità non si può dedurre da una sola immagine.
- **Porta** registra il locale, le ante, il vetro, il maniglione e l’accesso. La porta è un elemento visivo. Non fora il muro del campus né garantisce che l’ingresso sia accessibile.
- **Scala e Rampa** richiedono un profilo laterale in salita. La larghezza predefinita è 1,4 m. Senza conteggio esplicito il numero di gradini è stimato con alzata di 17 cm. Disegna separatamente ogni rampa.
- **Suolo** crea poligoni di prato, asfalto, marciapiede o pavimentazione sul terreno. In **Area** trascina prima un rettangolo per sovrapporre un’ortofoto autorizzata orientata a nord. L’allineamento è manuale e l’immagine rimane nella scheda.
- **Anteprima 3D** include le bozze personali. Esporta rilievi 3D scarica un GLB delle aggiunte, nel sistema di coordinate del campus. Il viewer pubblico compone il GLB di base con i soli rilievi contrassegnati come verificati e integrati nel progetto. Per evitare duplicati sullo stesso muro privilegia la vista verificata con più elementi validi. In anteprima ha precedenza la vista selezionata.

Verifica sul posto prima di spuntare la conferma. Un controllo visivo non rende metricamente esatta una misura stimata. Chi contribuisce online esporta il JSON. Chi mantiene il progetto lo esamina, lo importa in locale, salva e rigenera i dati pubblici con `tools/build_survey_data.py`. Le immagini restano private. Con la futura fotogrammetria si potranno confrontare i quattro riferimenti normalizzati, la sagoma metrica e le quote con misure indipendenti.

**Comandi 3D** — M ingrandisce la mappa, H comprime il pannello, U nasconde l’interfaccia e la ripristina. Selezionando 15 s nello Studio, ogni clic su Acquisisci scheda cattura un solo fotogramma dopo l’attesa. Interrompi la condivisione per annullare.

Il conteggio dei piani viene usato alla ricostruzione per le altezze stimate degli edifici di contesto. Le altezze esplicite e le regole geometriche dei cubi hanno la precedenza.

Per preparare tutte le viste esegui `node tools/plan_views.mjs` oppure usa «Scarica inquadrature campus». Il file contiene otto pose per struttura, senza scaricare immagini. Per Earth consulta i [termini di utilizzo](https://www.google.com/help/terms_maps-earth/).

## Flusso completo (dal telefono al 3D)

1. **Stampa il kit A4 al 100%** → [`data/calibration/print_kit_a4/A4_unical_print_kit_ALL.pdf`](data/calibration/print_kit_a4/A4_unical_print_kit_ALL.pdf) (1 **ChArUco `10×7`** con marker `4x4_50` da `19 mm` + 8 AprilTag `tag36h11` da `160 mm`).
2. **Acquisisci con [OrbisCam](https://github.com/terrawalk-labs/orbiscam):** calibrazione una tantum, foto sferiche 360° per Google Maps e video + sensori + audio per il 3D.
3. **Installa dipendenze Arch/CachyOS:** `./pipeline/setup_arch_deps.sh` (COLMAP `BUILD_CUDA=OFF` + OpenMVS headless).
4. **Esegui la pipeline numerata:** [`pipeline/README.md`](pipeline/README.md) (`00` audit hardware → `01` dataset → `02` keyframe → `03` calibrazione → `04` AprilTag → `05` COLMAP → `06` OpenMVS → `07` allineamento → `08` GLB → `09` report → `10` Google Maps 360°).
5. **Controlla le 21 zone:** [`data/ground_truth/ground_level_checks.json`](data/ground_truth/ground_level_checks.json) e la [GUI pubblica](https://terrawalk-labs.github.io/unical-walk/survey.html).

## Docs

[Piano fotogrammetrico](docs/PHOTOGRAMMETRY_PIPELINE_PLAN.md) · [Architettura](docs/ARCHITECTURE.md) · [Unity / VR](docs/UNITY_VR_GUIDE.md)

## Credits

Open data: **OpenStreetMap contributors** (ODbL) e **AWS / Mapzen Terrain Tiles** (Terrarium). Ispirato a [lisboa-walk](https://github.com/ricardosilva1998/lisboa-walk). Realizzato con assistenza AI guidata da foto e misure reali.
