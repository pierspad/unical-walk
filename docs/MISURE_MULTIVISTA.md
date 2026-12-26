# Ho sistemato un angolo del 30A. Devo rifarlo su tutte le foto?

Parti da due foto in cui si vede bene **lo stesso spigolo**. Se sei sotto il ponte e hai fatto un video, due frame consecutivi si somigliano parecchio. Vai avanti finché cambia davvero il punto da cui guardi il cubo. Tieni da parte una terza foto per vedere dove finisce la proposta senza averla già corretta a mano.

## Come lo farei nello Studio Dati

1. Cerca il 30A, apri una direzione e acquisisci le viste. In alto trovi **Mappa** per tornare indietro, il cubo e le direzioni. Appena c’è una foto compaiono gli strumenti.
2. Con **Sposta**, trascina un angolo del tetto sullo spigolo della foto. La lente ingrandisce il punto sotto il cursore. Un pallino verde indica una misura, uno vuoto indica una proposta. Se leggi **1/4** hai verificato un solo angolo. Trascinando l’intera area li sposti e li segni tutti.
3. Il tetto e le pareti che si incontrano lì seguono lo stesso punto. Tieni premuto **Alt** quando inizi a trascinare per muovere un solo vertice. Se due misure dello stesso spigolo si contraddicono, quella vista viene esclusa per lo spigolo in questione.
4. Se l’area coincide già tutta, selezionala e usa **Opzioni → Verifica tutti gli angoli dell’area selezionata**. Se c’è un albero davanti a mezzo edificio, correggi solo quello che vedi. Puoi escludere una vista coperta.
5. Premi **Conferma e prossima**. Vengono usati solo i punti verificati. Dopo la prima misura lo Studio cerca, tra le viste disponibili, una direzione a circa 90°. Ritrova lo stesso punto e conferma anche lì.
6. Guarda la terza foto. Se la proposta cade fuori posto, controlla prima che le due misure siano davvero dello stesso angolo e che la posa si riferisca alla foto giusta. Se tutte le pareti sono spostate nello stesso verso, verifica la posa prima di ridisegnarle una per una.

Quando cambi una misura, riconferma la vista. Le correzioni già fatte restano ferme mentre le proposte nelle bozze si aggiornano. Un’area rimossa rimane nascosta finché non chiedi di ricalcolare le predizioni. Salva prima di chiudere lo Studio locale.

## E se ho una foto fatta col telefono?

Puoi già usarla anche se non conosci la posizione precisa della fotocamera. Carica la foto, scegli la parete e allineane i quattro angoli seguendo l’ordine indicato. Con **+ Area** disegna, ad esempio, l’insegna sulla facciata. Conferma la prima vista. Sulla seconda allinea lo stesso muro con gli stessi piano, altezza e rientro. Se l’allineamento è automatico, controllalo e segnalo come verificato in entrambe le immagini.

Con **Opzioni → Riprendi aree da altre foto del muro** ottieni una proposta da controllare. Funziona per poligoni sul piano della parete. Un balcone che sporge, una scala davanti al muro o un albero cambiano posizione rispetto alla facciata quando ti sposti. Evita di trasferirli così. Le copie non diventano a loro volta sorgenti.

## Parto da un video OrbisCam

Se hai ripreso la facciata del 30A mentre camminavi, prova così. Ti basta indicare una volta quale parte del muro ti interessa.

1. Porta le registrazioni sul computer. Con lo Xiaomi collegato e i due repository uno di fianco all’altro, da `unical-walk` esegui `bash ../orbiscam/scripts/pull_sessions.sh`. Se le hai già copiate, controlla di avere `data/captures/<sessione>/video.mp4`, `video_pts.csv` e `session_meta.json`. Lascia anche `gyro.csv` se c’è.
2. Avvia `./0_start.sh` e apri lo Studio locale. Se era già in esecuzione prima dell’aggiornamento riavvialo, perché l’analisi gira nel server Python. Serve OpenCV con FFmpeg e NumPy. Per controllare l’ambiente puoi usare `.venv/bin/python -c "import cv2, numpy"`.
3. Scegli il cubo e una direzione libera. Apri **Video OrbisCam**, scegli il giro e sposta il cursore nel tratto che ti interessa. In alternativa scrivi i secondi e premi **Trova vista nitida**. Lo Studio confronta i successivi 1,2 secondi dando la precedenza ai frame nitidi e a quelli in cui il telefono ruota meno.
4. Guarda l’anteprima. Le linee verdi sono quadrilateri individuati nell’immagine. Possono essere una finestra, un cartello o la parete intera. Controlla la direzione e premi **Usa fotogramma**. Se manca il contorno che ti interessa usa **+ Area**, fai clic sugli angoli e premi Invio. Non serve tracciare il resto dell’edificio.
5. Con **Sposta** seleziona il contorno da seguire. Se c’è una sola area viene scelta automaticamente. Apri **⋯ → Video OrbisCam → Segui area selezionata**. Lo Studio segue i dettagli interni per un massimo di sei secondi, cerca un’inquadratura diversa e disegna la forma prevista sopra la foto.
6. Se la proposta torna, scegli un’altra direzione libera e salva. La direzione dipende dal punto da cui hai ripreso il cubo. Due passi di lato possono lasciare la camera sullo stesso lato del palazzo. In quel caso evita di assegnare una direzione diversa solo per riempire la galleria. Puoi chiudere l’anteprima senza scrivere nulla.
7. Nella nuova vista verifica gli angoli prima di continuare il tracciamento. Con **Opzioni → Affina angoli sulla foto** puoi avvicinare i punti ancora da verificare agli incroci tra bordi visibili, anche sulle foto normali. Seleziona un’area per limitare la ricerca a quella. Per annullare premi Ctrl+Z.

### Quando conviene riprovare

Se la parete è liscia, passa un autobus o ti giri di scatto, il tracciamento può fermarsi. Prova a includere più finestre sullo stesso muro. Una forma che abbraccia due facciate ad angolo è meglio dividerla. Lo Studio controlla il movimento dei dettagli in entrambi i versi e confronta il risultato anche con l’immagine di partenza. Scarta le viste troppo simili e le proposte che escono dalla foto.

Il video resta in locale. Le immagini dello Studio hanno il lato lungo di massimo 1.440 pixel e rispettano la rotazione dell’MP4. In `orbis` restano un identificativo della sessione, indice e PTS. Per i trasferimenti trovi anche l’area di partenza, il tempo originale e il numero di punti coerenti. I contorni sono suggerimenti 2D. Il giroscopio aiuta a scegliere l’istante, da solo non dà la posizione metrica del muro.

## Ricostruire la traiettoria dal video

Se stai andando dal 30A al 31C, inizia a registrare qualche metro prima. Tieni in vista la facciata, includi nel bordo dell’inquadratura anche qualcosa di più vicino e spostati di lato. Se resti nello stesso punto e giri il telefono, il programma può capire dove stai guardando ma gli manca lo spostamento che serve per stimare le distanze.

Usa la fotocamera posteriore, profilo SfM, stessa lente e zoom fisso. Per avere una scala dal GPS conviene raccogliere un tratto all’aperto di qualche decina di metri. Se il telefono segnala circa 5 m di incertezza, punta ad almeno 30 m di spostamento effettivo. Una ripresa lunga attorno allo stesso punto può essere insufficiente.

### Nello Studio

1. Apri **Video OrbisCam**, scegli il giro e premi **Ricostruisci traiettoria**. Puoi chiudere il dialogo mentre il server lavora. Lascia in esecuzione lo Studio. Quando riapri la sessione ritrovi il risultato.
2. Guarda quanti fotogrammi sono stati localizzati e l’intervallo coperto. Nel disegno il bianco indica il primo punto e l’arancione l’ultimo. Il disegno visto dall’alto è centrato sul percorso. Con il GPS l’est è a destra e il nord in alto. Con i soli sensori inerziali l’orientamento orizzontale è relativo.
3. Se c’è un buon allineamento GPS scegli il riferimento verticale del **primo fotogramma localizzato**. Può essere successivo all’inizio del video. Su terreno aperto inserisci l’altezza tra il suolo e l’obiettivo. Lo Studio interpola il terreno LiDAR del campus e aggiunge l’altezza. Se parti sul ponte, su una scala o sotto un edificio scegli **Quota assoluta camera** e inserisci la quota nota dell’obiettivo sul livello del mare. Se conosci quella del pavimento, aggiungi l’altezza dell’obiettivo. Evita di usare direttamente la quota GPS del telefono.
4. Sposta il cursore, premi **Vista con posa 3D** e controlla la direzione suggerita. Lo Studio usa il fotogramma ricostruito più vicino entro un secondo. Corregge la distorsione e salva la posa dello stesso fotogramma. Non serve preparare il JSON a mano.
5. Seleziona un contorno e usa **Segui area selezionata**. Partendo da una posa ricostruita, il tracciamento cerca un altro fotogramma localizzato, con gli stessi parametri ottici e lo stesso riferimento verticale. Se non lo trova, cambia punto di partenza. Controlla le proposte sulle altre immagini prima di verificarle.

### Quanto mi posso fidare?

Il numero accanto a **scarto GPS RMS** indica quanto la traiettoria si discosta dai punti GPS usati nell’allineamento. Anche un valore piccolo può nascondere uno spostamento sistematico dell’intero percorso. Per controllarlo usa uno spigolo o un riferimento misurato a terra tenuto fuori dal calcolo. Il terreno deriva da una griglia di 10 m. Su una scarpata anche pochi metri di errore orizzontale possono cambiare molto la quota iniziale.

Se compare **metri relativi**, puoi vedere il percorso e confrontare le distanze. Manca un riferimento orizzontale affidabile per sovrapporlo alla mappa. Se manca anche la scala, il programma si ferma. Le foto e il tracciamento 2D restano disponibili.

### Cosa viene calcolato

- Il programma confronta nitidezza, velocità angolare, esposizione e tempo di lettura del sensore. Sceglie circa tre fotogrammi al secondo. COLMAP ricostruisce le pose e i punti comuni, mantenendo la focale di fabbrica adattata al ritaglio quando è disponibile. Se ci sono più ricostruzioni separate usa la componente con più pose valide.
- Confronta le rotazioni visive con il giroscopio cercando uno scarto temporale fino a 250 ms. Quando il movimento non è sufficiente conserva il tempo di avvio di CameraX. Preferisce i flussi grezzi corretti per il bias, quando disponibili. Usa Game Rotation o, in alternativa, Rotation e controlla il magnetometro per evitare il secondo flusso in presenza di forti disturbi. Le vecchie sessioni prive dell’orientamento del sensore assumono un montaggio a 90°.
- Per l’allineamento orizzontale usa almeno cinque rilevamenti GPS coerenti, pesati per precisione. Controlla la scala anche integrando l’accelerazione su finestre di 0,8 e 1,3 secondi. Una velocità costante da sola non basta a ricavare la scala inerziale. Il barometro controlla i dislivelli e può fornire una scala relativa quando salita e discesa sono entrambe marcate e concordano.
- Le pose riguardano i soli fotogrammi localizzati. Le parti senza riferimenti visivi restano vuote. Il risultato locale si trova in `.trajectory-*.json` nella cartella della sessione. In `frames` trovi centro, assi e PTS. La terza coordinata è il dislivello dal primo punto, in metri. La quota assoluta viene aggiunta durante l’importazione della vista. I file originali restano intatti. Conserva la cache in privato perché può contenere il percorso.

### Da terminale

Servono COLMAP, SciPy, NumPy e OpenCV con FFmpeg. La ricostruzione funziona anche su CPU. Dalla radice del progetto, sostituendo il nome della cartella, esegui

```bash
.venv/bin/python tools/orbis_trajectory.py data/captures/NOME_SESSIONE
```

Per ripetere la prova completa con un video sintetico e posizioni note esegui

```bash
UNICAL_COLMAP_TEST=1 .venv/bin/python -m unittest discover -s tests -p test_trajectory.py
```

## Come collego un frame di OrbisCam al modello 3D?

Per un frame estratto nello Studio usa le dimensioni dell’immagine salvata e gli intrinseci adattati alla rotazione e alla scala. Il campo `pts_us` deve coincidere con quello di `orbis`. Quando importi la posa, lo Studio prova ad associare ogni quadrilatero video ancora da verificare a una sola parete proiettata. Se la corrispondenza è ambigua, le forme restano separate. Verifica gli angoli della parete e conferma la vista prima di usarli per la triangolazione.

Per ogni immagine conserva l’originale e un identificativo stabile. Nel video prendi il tempo di presentazione da `video_pts.csv` in microsecondi. I risultati Camera2 in `frame_timestamps.csv` possono includere scatti che l’encoder non ha scritto. Usa i tempi, evita di accoppiare i due file per numero di riga.

Per proiettare un punto serve sapere **dov’era la fotocamera e dove guardava** nel sistema di coordinate del campus. Il GPS da solo non basta. Puoi ricavare le pose da una ricostruzione fotogrammetrica allineata al campus con punti di controllo. Correggi la distorsione e usa gli intrinseci dell’immagine risultante, compresi eventuali ritagli o rotazioni.

Carica l’immagine, poi **⋯ → Importa posa foto o frame · JSON**. Ecco un esempio di formato con numeri dimostrativi, da sostituire con quelli del tuo frame.

```json
{
  "schema": "unical-frame-v1",
  "building_id": "w1279361641",
  "frame_id": "giro01_000123",
  "pts_us": 4100000,
  "width": 1600,
  "height": 900,
  "center": [40, 50, 217],
  "right": [1, 0, 0],
  "forward": [0, 1, 0],
  "fx": 1200, "fy": 1200,
  "cx": 800, "cy": 450
}
```

- Usa l’ID dell’edificio nella mappa. Per il frame scegli fino a 80 lettere ASCII, cifre, trattini o underscore. Per una foto singola puoi omettere `pts_us`.
- In `center` metti est e nord in metri rispetto all’origine di `footprint_m`, poi la quota assoluta in metri come `ground_asl_m`. Evita di usare l’altezza da terra o le coordinate della scena Unity.
- `right` e `forward` sono due vettori unitari perpendicolari nello stesso sistema est, nord, alto. Indicano la destra dell’immagine e la direzione di ripresa.
- Dimensioni, focali e centro ottico sono in pixel, con origine in alto a sinistra. Le dimensioni devono coincidere con il file caricato.

Puoi usare questo formato anche per una posa preparata fuori dallo Studio, ad esempio dopo aver allineato una ricostruzione a riferimenti topografici.

## Cosa rimane quando aggiorno la mappa?

Le otto direzioni sono gli spazi di lavoro attivi per ciascun edificio. Quando sostituisci una vista rilevata, `revisions` conserva la geometria precedente senza la foto. Conserva a parte i media originali. Se condividi le annotazioni, considera che anche la posa contiene la posizione di ripresa.

Ogni spigolo ha un indice sulla pianta e una distinzione tra base e tetto. Il calcolo riparte dalle osservazioni, scarta le viste escluse e controlla che i raggi siano abbastanza separati (circa 15°). Per accettare una correzione cerca almeno due viste e una maggioranza coerente entro l’1,2% dell’altezza dell’immagine. Scarta le soluzioni oltre 5 m dal modello di partenza. Sono soglie di lavoro, non una certificazione della precisione del rilievo.

In `model3d.tracks` trovi i vertici stimati, le viste che li sostengono e l’errore massimo di riproiezione sulle viste coerenti. Servono per proporre angoli nello Studio. Prima di aggiornare gli export pubblici controlla il risultato nella terza foto e integra le correzioni nella geometria di origine. Per la parte successiva vedi [come portare la scena su Unity](UNITY_PASSO_PASSO.md).
