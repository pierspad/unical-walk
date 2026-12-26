# Come mi porto tutta l’UniCal su Unity?

Se vuoi semplicemente aprire il progetto, farti un giro sul ponte e capire se le proporzioni tornano, parti da **terreno, strade, ponte e cubi**. Gli alberi da soli pesano parecchio. Puoi riattivarli dopo.

La cosa comoda è che puoi continuare a lavorare nello Studio Dati, correggere ad esempio il 30A e aggiornare la scena senza riposizionare tutto a mano.

## 1. Dove stanno i file?

Se hai già **`exports/UniCal-Unity.zip`**, salta al punto 2. Altrimenti, dalla cartella di `unical-walk`, con gli export Blender già pronti, esegui

```bash
.venv/bin/python tools/package_unity.py
```

Ti ritrovi lo ZIP in `exports/`. Lo script controlla i GLB, prepara le cartelle che si aspetta Unity e verifica l’archivio. Foto, video e sessioni GPS rimangono fuori.

### Ho appena clonato la repo e non ho nemmeno exports

È normale, gli export pesanti sono in `.gitignore`. Su Linux, con Python 3 e Blender disponibili da terminale, puoi fare così dalla radice della repo

```bash
blender --version
python3 -m venv .venv
.venv/bin/python -m pip install numpy Pillow requests 'shapely>=2.1'
.venv/bin/python tools/build_all.py --no-render
.venv/bin/python tools/package_unity.py
```

Se hai già il tuo ambiente virtuale, riusalo. Il primo giro scarica i dati della mappa. Se hai già la cache in `data/raw/` puoi aggiungere `--skip-fetch` a `build_all.py`. I dati LiDAR derivati sono in `data/ground_truth/`. Per questa operazione non devi riscaricare le strisciate della Calabria. Aspetta **QA RESULT: PASSED** prima di prendere gli export.

Il file `web/public/models/unical_campus.glb` è quello del sito, compresso con Draco e WebP. Per questo percorso usa gli otto file di `exports/unity/`, già divisi per funzione.

## 2. Preparo il progetto

1. Da Unity Hub crea un progetto 3D, ad esempio **Universal 3D**. Salva una scena vuota come `Campus.unity`. Lascia la luce direzionale e la camera.
2. Apri **Window → Package Manager**. In alcune versioni si trova sotto **Package Management**. Dal pulsante **+** scegli l’installazione per nome e incolla `com.unity.cloud.gltfast`. Attendi la fine dell’importazione. Qui trovi la [guida di glTFast](https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.10/manual/installation.html).
3. Estrai lo ZIP **fuori** dal progetto. Copia la cartella `UniCal` contenuta in `Assets` dentro la tua cartella `Assets`. Controlla che il percorso sia proprio `Assets/UniCal/Models/unical_bridge.glb`. Se leggi `Assets/Assets` hai un livello di troppo.
4. Torna su Unity. Aspetta che abbia importato i modelli e compilato gli script in `Assets/UniCal/Editor/`. Se la Console è rossa, risolvi il primo errore prima di andare avanti.

## 3. Metto tutto nella scena

Apri **Tools → UniCal Walk → Assemble Campus**. Nella Hierarchy compare `UniCal_Campus`. Il comando controlla prima che siano presenti tutti gli asset, crea le [istanze collegate ai prefab](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/PrefabUtility.InstantiatePrefab.html) e aggiunge i collider alle mesh delle prime cinque zone della tabella. Puoi annullare l’operazione con Ctrl+Z.

| Zona | Cosa contiene | Collider automatici |
|---|---|---|
| terrain | terreno e pendenze | sì |
| roads | strade, percorsi e piazzali | sì |
| bridge | ponte e relativi impalcati | sì |
| cubi | cubi e passaggi | sì |
| landmarks | edifici principali | sì |
| context | edifici circostanti | no |
| props | arredi e illuminazione | no |
| vegetation | vegetazione già assemblata | no |

Se vuoi fare a mano, trascina i GLB da `Models` nella Hierarchy sotto un oggetto vuoto. Lascia la radice a posizione e rotazione zero e scala `1,1,1`. I pezzi condividono già l’origine. Evita di centrare ogni singolo modello o di ruotarlo di 90°. Per camminarci sopra aggiungi un [Mesh Collider](https://docs.unity3d.com/6000.0/Documentation/Manual/class-MeshCollider.html) agli oggetti con Mesh Filter del terreno, del ponte e dei percorsi. Lasciali statici e con Convex disattivato. Un inviluppo convesso può chiudere proprio il sottopasso che vuoi attraversare.

## 4. Ok, ma dov’è il ponte?

Seleziona `unical_bridge` e premi **F** nella Scene View. Avvicinati a una testata. La distanza fra le estremità è circa **1.373 m**, cioè poco meno di 1,4 km. Una unità vale un metro.

Per orientarti, nell’export usato per questa guida lo spawn dell’omino in `exports/manifest.json` è `[92.06, 27.12, 705.66]`. Con la [conversione degli assi di glTFast](https://github.com/needle-mirror/com.unity.cloud.gltfast/blob/master/Runtime/Scripts/NodeExtension.cs) diventa circa `(-92.06, 27.12, 705.66)`. La X si inverte quando riporti **a mano** un punto glTF in Unity. Sui GLB ci pensa già l’importatore. Per una camera a livello degli occhi prova Y = 28,82 e rotazione Y di circa 173,5°. Per le build successive controlla sempre `spawns.omino`.

Il GLB contiene la geometria. L’omino, l’auto, la minimappa e i controlli del sito sono in JavaScript. Con Play vedrai quindi la camera che hai sistemato. Per camminare puoi usare un controller in prima persona del tuo progetto. Posiziona i piedi appena sopra il piano scelto e verifica prima il ponte scoperto, poi quello coperto e infine il passaggio sotto il 29B. Se il controller si incastra controlla i collider nell’area, soprattutto parapetti e scale. Le collisioni di Unity vanno collaudate separatamente da quelle web.

## 5. Voglio cambiare tutti i pini in una volta

Lascia pure `unical_vegetation` attivo se ti basta vederli. Per gestirli singolarmente, disattivalo prima, poi apri **Tools → UniCal Walk → Spawn Prefabs**. Trascina `Assets/UniCal/instances.json` nel campo apposito, lascia `Assets/UniCal/Prefabs` come cartella e premi **Spawn All Instances**.

La lista attuale contiene querce, pini e cipressi. Per usare i tuoi modelli crea prefab chiamati `Tree_Oak`, `Tree_Pine` e `Tree_Cypress` nella stessa cartella, con il pivot alla base del tronco. Lo script cerca prima il prefab, poi il GLB. Controlla che gli alberi siano ai lati delle strade. Se vedi due chiome sovrapposte probabilmente hai ancora attiva la vegetazione originale.

## 6. Domani correggo il 30A. Devo rifare tutto?

1. Salva le modifiche nello Studio locale. Le previsioni sugli angoli sono suggerimenti. Il generatore usa i dati supportati dalla pipeline, ad esempio l’altezza verificata. Una sagoma disegnata in foto da sola non riscrive il GLB.
2. Rigenera gli export con `.venv/bin/python tools/build_all.py --skip-fetch --no-render` e ricrea lo ZIP con `.venv/bin/python tools/package_unity.py`.
3. Sostituisci i GLB aggiornati **negli stessi percorsi**, conservando i file `.meta` di Unity. Tieni i tuoi oggetti, luci e script in una gerarchia separata. Non lanciare nuovamente lo spawner sopra le vecchie istanze.
4. Verifica prima l’edificio modificato e i due accessi più vicini. Se cambia la struttura dei nodi ricontrolla i collider. Per ricreare la parte generata, salva una copia della scena, rimuovi solo `UniCal_Campus` e ripeti il punto 3. Se cambia la distribuzione degli alberi aggiorna anche `instances.json` e rigenera il gruppo degli alberi.

Per la VR partirei dalla stessa scena, con scala dell’XR Origin a 1 e vegetazione disattivata. Misura il tempo per fotogramma sul visore prima di aggiungere il resto. Per i dettagli vedi [Unity e VR](UNITY_VR_GUIDE.md). Per le fonti e le attribuzioni conserva i [crediti del progetto](../README.md#credits).
