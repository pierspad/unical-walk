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

## Come collego un frame di OrbisCam al modello 3D?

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

L’importazione richiede ancora una posa preparata a parte. Lo Studio non ricostruisce da solo la traiettoria a partire dall’MP4.

## Cosa rimane quando aggiorno la mappa?

Le otto direzioni sono gli spazi di lavoro attivi per ciascun edificio. Quando sostituisci una vista rilevata, `revisions` conserva la geometria precedente senza la foto. Conserva a parte i media originali. Se condividi le annotazioni, considera che anche la posa contiene la posizione di ripresa.

Ogni spigolo ha un indice sulla pianta e una distinzione tra base e tetto. Il calcolo riparte dalle osservazioni, scarta le viste escluse e controlla che i raggi siano abbastanza separati (circa 15°). Per accettare una correzione cerca almeno due viste e una maggioranza coerente entro l’1,2% dell’altezza dell’immagine. Scarta le soluzioni oltre 5 m dal modello di partenza. Sono soglie di lavoro, non una certificazione della precisione del rilievo.

In `model3d.tracks` trovi i vertici stimati, le viste che li sostengono e l’errore massimo di riproiezione sulle viste coerenti. Servono per proporre angoli nello Studio. Prima di aggiornare gli export pubblici controlla il risultato nella terza foto e integra le correzioni nella geometria di origine. Per la parte successiva vedi [come portare la scena su Unity](UNITY_PASSO_PASSO.md).
