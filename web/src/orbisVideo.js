// Only the reviewed still leaves this dialog. The MP4 stays on the local server.
export function openOrbis({api, dirs, source, area, save}) {
  const el = key => document.getElementById("orbis-"+key);
  const dialog = document.getElementById("orbis");
  if (dialog.open) return;
  const session = el("session"), start = el("start"), dest = el("dir");
  const status = el("info"), preview = el("preview"), use = el("save");
  const scrub = el("scrub");
  const abort = new AbortController();
  let result, tracked, busy = false;

  async function post(data) {
    const response = await fetch(api+"/api/orbis-video", {
      method:"POST", headers:{"Content-Type":"application/json"},
      signal:abort.signal, body:JSON.stringify(data)
    });
    const body = await response.json();
    if (!response.ok) throw Error(body.error);
    return body;
  }
  function controls() {
    const unavailable = busy || !session.value;
    session.disabled = busy;
    scrub.disabled = start.disabled = el("find").disabled = unavailable;
    el("follow").disabled = unavailable || !area || source?.session !== session.value;
    use.disabled = busy || !result || !dest.value;
    el("close").disabled = busy && Boolean(result);
  }
  function reset() {
    result = null;
    preview.hidden = true;
    controls();
  }
  async function run(task) {
    if (busy) return;
    busy = true;
    controls();
    try { await task(); }
    catch (e) { if (!abort.signal.aborted) status.textContent = e.message; }
    finally { busy = false; if (!abort.signal.aborted) controls(); }
  }
  async function info() {
    reset();
    scrub.value = start.value = 0;
    const data = await post({action:"info",session:session.value});
    start.max = scrub.max = Math.floor(data.duration*10)/10;
    status.textContent = data.count+" fotogrammi · "+data.duration.toFixed(1)+" s · "+
      (area && source?.session===session.value ? "Segui l’area nei prossimi 6 secondi." :
       "Cerca nei prossimi 1,2 s. Per seguire una forma, selezionala nella vista OrbisCam di partenza.");
  }
  function analyze(follow) {
    if (follow && area?.originId && (!area.confirmed || (area.measured && area.measured.length<area.pts.length))) {
      status.textContent = "Verifica tutti gli angoli prima di seguire di nuovo una proposta trasferita.";
      return;
    }
    run(async()=>{
      reset();
      if (!follow && !start.checkValidity()) throw Error("Scegli un tempo tra 0 e "+start.max+" s");
      status.textContent = follow ? "Seguo i dettagli del muro…" : "Confronto nitidezza e movimento…";
      const data = await post({session:session.value,
        ...(follow ? {index:source.index,polygon:area.pts,pts_us:source.pts_us} : {seconds:Number(start.value)})});
      const img = new Image();
      img.src = data.image;
      await img.decode();
      if (abort.signal.aborted) return;
      preview.width = img.width;
      preview.height = img.height;
      const ctx = preview.getContext("2d");
      ctx.drawImage(img,0,0);
      ctx.strokeStyle = "#46ffbb";
      ctx.lineWidth = 3;
      for (const poly of data.polygons) {
        ctx.beginPath();
        for (const [x,y] of poly) ctx.lineTo(x*img.width,y*img.height);
        ctx.closePath();
        ctx.stroke();
      }
      preview.hidden = false;
      result = data;
      tracked = follow;
      status.textContent = "Frame "+data.index+" · "+(data.pts_us/1e6).toFixed(3)+" s · "+
        (follow ? data.support+" punti coerenti" : data.polygons.length+" contorni proposti")+
        (data.gyro==null ? "" : " · "+data.gyro.toFixed(2)+" rad/s")+
        " · Controlla la direzione prima di salvare.";
    });
  }
  dialog.oncancel = e=>{ if (busy && result) e.preventDefault(); };
  dialog.onclose = ()=>abort.abort();
  el("close").onclick = ()=>dialog.close();
  el("find").onclick = ()=>analyze(false);
  el("follow").onclick = ()=>analyze(true);
  session.onchange = ()=>run(info);
  start.oninput = ()=>{ scrub.value=start.value; reset(); };
  scrub.oninput = ()=>{ start.value=scrub.value; reset(); };
  scrub.onchange = ()=>analyze(false);
  use.onclick = ()=>run(async()=>{
    await save(dest.value, session.value, result, tracked ? area : null);
    dialog.close();
  });
  dest.replaceChildren(...dirs.map(dir=>new Option(dir,dir)));
  session.replaceChildren();
  reset();
  dialog.showModal();
  status.textContent = "Cerco le registrazioni locali…";
  run(async()=>{
    if (!dirs.length) throw Error("Tutte le viste sono occupate. Libera una direzione prima di importare.");
    const {sessions} = await post({action:"list"});
    if (!sessions.length) throw Error("Copia le sessioni OrbisCam in data/captures e riapri Video OrbisCam.");
    for (const s of sessions) session.add(new Option(s.name,s.id,false,s.id===source?.session));
    await info();
  });
}
