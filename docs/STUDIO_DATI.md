# Studio Dati · Mappa 2D & Rilievo Edifici

Apri la [mappa 2D online](https://terrawalk-labs.github.io/unical-walk/survey.html) oppure lo **Studio locale** (`http://127.0.0.1:5174/`) dopo aver lanciato `./0_start.sh`.

## Rilievo di un edificio (es. 30A)

Cerca **30A**. Se conosci il posto, indica prima i piani e annota da quale lato si entra. Distingui sempre l'ingresso al piano strada da quello sul ponte.

1. **Osserva**. La freccia di ogni direzione apre Google Earth centrato sull'edificio (`N` guarda verso nord dalla posizione a sud). «Apri prossima vista» sceglie una direzione libera. La posizione è una proposta calcolata dalla sagoma e dall'altezza stimata. I link Earth sono solo riferimento visivo manuale (consulta i [termini di utilizzo](https://www.google.com/help/terms_maps-earth/)).
2. **Acquisisci**. Usa solo immagini di cui è consentito l'uso. Per una scheda autorizzata torna allo Studio, scegli «Acquisisci scheda» (con opzione ritardo `15 s`) e seleziona la scheda nel browser. In alternativa usa `File` o `Ctrl+V`. Verifica in anteprima che siano visibili il tetto, i due spigoli e la base; scarta viste coperte da alberi, sfocate o ostruite. Conserva le attribuzioni. Mapillary è una ricerca separata di foto stradali locali (`CC BY-SA 4.0`).
3. **Traccia su foto tue o autorizzate**.
   - **Linea**: due clic sullo stesso bordo (spigolo sinistro, destro, gronda, base). `Maiusc` forza multipli di `45°`, `Esc` annulla il segmento in corso. Non prolungare i tratti nascosti.
   - **Porta**: trascina un rettangolo sull'apertura.
   - **Scala**: due clic dal centro del primo gradino all'ultimo in salita, una rampa alla volta.
   - **Gomma**: rimuove un singolo segno.
4. **Correggi e salva**. «Rimuovi foto» conserva i tracciati; confermare una nuova immagine nella stessa direzione li azzera perché cambiano le coordinate dei pixel. In locale premi **Salva**. Online le immagini restano nella memoria del browser; **Contribuisci** esporta il JSON senza file fotografici.

## Trasformare i tratti in geometria 3D

Scegli una foto autorizzata di **una facciata piana**. Lo Studio propone il lato rivolto alla camera: controlla il segmento evidenziato sulla sagoma (nord in alto) e imposta l'altezza del muro. Per un muro interno parallelo puoi indicare arretramento e quota dalla base.

Premi **Allinea 4 angoli** e clicca nell'ordine: base sinistra, base destra, alto a destra, alto a sinistra. La trasformazione prospettica porta i pixel sul rettangolo metrico; tratti esterni al piano, porte implausibili o scale frontali possono essere esclusi.

- **Linea** crea un profilo sottile.
- **Volume** usa il bordo superiore e la profondità indicata per estrudere dalla base (la profondità non è deducibile da una sola foto).
- **Porta** registra locale, ante, vetro, maniglione e accesso (elemento visivo: non fora il muro del campus).
- **Scala / Rampa** richiedono un profilo laterale in salita (larghezza default `1,4 m`; senza conteggio esplicito la scala usa alzata di `17 cm`). Disegna separatamente ogni rampa.
- **Suolo** crea poligoni di prato, asfalto, marciapiede o pavimentazione. In **Area** trascina un rettangolo per sovrapporre un'ortofoto autorizzata orientata a nord.
- **Anteprima 3D** include le bozze personali. *Esporta rilievi 3D* scarica un GLB nel sistema di coordinate del campus. Il viewer pubblico carica solo i rilievi verificati e integrati nel progetto (`tools/build_survey_data.py`).

Verifica sul posto prima di spuntare la conferma. Il conteggio dei piani viene usato nella ricostruzione per le altezze stimate degli edifici di contesto (le altezze esplicite e le regole geometriche dei cubi hanno la precedenza).

## Strumenti locali, ricerca e condivisione

- **Revisione foto locale (`Rivedi foto`)**: disponibile solo in modalità locale (`127.0.0.1:5174`). Permette di scorrere le foto `mapillary`, `building` e `upload` una dopo l'altra (`←/→`), approvarle (`A`), eliminarle definitivamente su disco (`D`/`Canc`, preservando i tracciati già disegnati) o caricare nuove foto/panoramiche `360°`.
- **Ricerca & directory UniCal**: supporta ricerca accent-insensitive per cubi, dipartimenti/alias (`DeMaCS`, `DIMES`, `informatica`, `fisica`, ecc.), mense, bar, biblioteche, vie e coordinate dirette (`39.3632, 16.2264`). La mappatura è in [`data/ground_truth/campus_directory.json`](../data/ground_truth/campus_directory.json).
- **JSON e link condivisibili**: ogni edificio offre **Copia JSON**, **Scarica JSON** e i link rapidi **3D · OSM · Maps · Link** (`?building=30A` o `?lat=...&lon=...`). Premendo **`C`** o cliccando la barra coordinate sulla mappa si copiano le coordinate WGS84 + ENU locali.
- **Piano delle pose orbitali**: esegui `node tools/plan_views.mjs` oppure usa «Scarica inquadrature campus» (8 pose per struttura, senza scaricare immagini).
