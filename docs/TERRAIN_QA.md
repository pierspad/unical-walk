# Verifica delle pendenze di Arcavacata

La base è il DTM MASE PST Calabria 1×1 m (CC BY 4.0). La griglia derivata contiene i vertici a passo 10 m e i centri delle celle sfalsati di 5 m su entrambi gli assi. Ogni quota usa la mediana dei pixel validi in un intorno 3×3. Il DSM First serve per chiome ed edifici.

Il modello aggiunge fino a 5.000 vertici dove la diagonale della cella diverge di oltre 45 cm dal DTM, in ordine di scarto decrescente. I bordi restano condivisi. Strade, terreno e oggetti usano gli stessi triangoli. La fascia centrale modellata sotto il ponte si restringe a 12 m per lato più il raccordo. Le testate, le terrazze, Vermicelli e i passaggi a livelli sovrapposti conservano vincoli geometrici espliciti. Sono punti da verificare sul posto.

## Riproduzione

Dalla radice del progetto, con i GeoTIFF estratti in data/raw/lidar_mase e i dati OSM locali, eseguire i comandi seguenti. Il primo serve solo per rigenerare i dati derivati.

```sh
.venv/bin/python tools/ingest_lidar.py
.venv/bin/python tools/build_all.py --skip-fetch --no-render
.venv/bin/python tools/check_terrain.py
.venv/bin/python -m unittest discover -s tests
(cd web && npm test)
```

Per confrontare due build passare i rispettivi terrain.json a check_terrain.py. Su 212.544 campioni a un quarto e tre quarti di cella, lo scarto assoluto medio dal DTM passa da 0,505 a 0,339 m e il 95° percentile da 1,457 a 0,880 m. Lo scarto medio delle pendenze lungo est e nord su tratti di 5 m passa da 5,30 a 4,59 punti percentuali. Il confronto verifica la rappresentazione dello stesso rilievo prima della compressione GLB. Per valutare la precisione reale servono quote indipendenti, soprattutto sotto i cavalcavia e nelle zone modificate dopo il volo.
