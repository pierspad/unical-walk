// Only the reviewed still leaves this dialog. The MP4 stays on the local server.
export function openOrbis({api, dirs, source, area, save}) {
  const el = key => document.getElementById("orbis-"+key);
  const dialog = document.getElementById("orbis");
  if (dialog.open) return;
  const session = el("session"), start = el("start"), dest = el("dir");
  const status = el("info"), preview = el("preview"), use = el("save");
  const scrub = el("scrub");
  const report = el("report"), height = el("height"), path = el("path");
  const datum = el("datum");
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
    el("solve").disabled = el("posed").disabled = unavailable;
    height.disabled = datum.disabled = busy;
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
  function showPath(points) {
    const ctx = path.getContext("2d");
    const xs=points.map(p=>p[0]), ys=points.map(p=>p[1]);
    const xmin=Math.min(...xs), xmax=Math.max(...xs), ymin=Math.min(...ys), ymax=Math.max(...ys);
    const scale=Math.min((path.width-36)/Math.max(xmax-xmin,.01),(path.height-32)/Math.max(ymax-ymin,.01));
    const xy=([x,y])=>[path.width/2+scale*(x-(xmax+xmin)/2),path.height/2-scale*(y-(ymax+ymin)/2)];
    ctx.clearRect(0,0,path.width,path.height);
    ctx.strokeStyle="#54dcb0";
    ctx.lineWidth=2;
    ctx.beginPath();
    for (const point of points) ctx.lineTo(...xy(point));
    ctx.stroke();
    for (const [point,color] of [[points[0],"#fff"],[points.at(-1),"#ff9b67"]]) {
      ctx.fillStyle=color;
      ctx.beginPath();ctx.arc(...xy(point),5,0,Math.PI*2);ctx.fill();
    }
    path.hidden=false;
  }
  async function trajectory(begin) {
    const id=session.value;
    let job=await post({action:begin?"trajectory":"trajectory-status",session:id});
    while(job.state==="busy" && !abort.signal.aborted) {
      report.textContent=job.message+" · puoi chiudere la finestra";
      await new Promise(resolve=>setTimeout(resolve,1500));
      job=await post({action:"trajectory-status",session:id});
    }
    if (abort.signal.aborted) return;
    if (job.state!=="done") {
      report.textContent=job.message || "Analisi locale con COLMAP";
      return;
    }
    const gps=job.reference==="campus_xy";
    report.textContent=job.count+"/"+job.selected+" pose · "+(job.start/1e6).toFixed(1)+"–"+(job.end/1e6).toFixed(1)+" s · "+
      (gps ? "scarto GPS RMS "+job.diagnostics.gps_rms_m.toFixed(2)+" m" : "metri relativi · GPS insufficiente")+
      " · partenza bianca, arrivo arancione";
    showPath(job.preview);
    el("anchor").classList.toggle("hidden",!gps);
  }
  async function info() {
    report.textContent="";
    path.hidden=true;
    datum.value="terrain";
    datum.onchange();
    el("anchor").classList.add("hidden");
    reset();
    scrub.value = start.value = 0;
    const data = await post({action:"info",session:session.value});
    start.max = scrub.max = Math.floor(data.duration*10)/10;
    status.textContent = data.count+" fotogrammi · "+data.duration.toFixed(1)+" s · "+
      (area && source?.session===session.value ? "Segui l’area nei prossimi 6 secondi." :
       "Cerca nei prossimi 1,2 s. Per seguire una forma, selezionala nella vista OrbisCam di partenza.");
    await trajectory(false);
  }
  function analyze(follow,posed=false) {
    if (follow && area?.originId && (!area.confirmed || (area.measured && area.measured.length<area.pts.length))) {
      status.textContent = "Verifica tutti gli angoli prima di seguire di nuovo una proposta trasferita.";
      return;
    }
    if ((!follow && !start.reportValidity()) || (posed && !height.reportValidity())) return;
    run(async()=>{
      reset();
      status.textContent = follow ? "Seguo i dettagli del muro…" : "Confronto nitidezza e movimento…";

      const data = await post({session:session.value,
        ...(posed ? {action:"posed",height:Number(height.value),absolute:datum.value==="absolute"} : {}),
        ...(follow && source.height!=null ? {action:"track-posed",absolute:source.absolute,height:source.height} : {}),
        ...(follow ? {index:source.index,lens:source.lens,polygon:area.pts,pts_us:source.pts_us} : {seconds:Number(start.value)})});
      if (follow && source.lens) data.lens=source.lens;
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
      let heading="";
      if (data.pose) {
        const [east,north]=data.pose.forward;
        if (Math.hypot(east,north)>.25) {
          const compass=["N","NE","E","SE","S","SW","W","NW"];
          const dir=compass[(Math.round(Math.atan2(east,north)*4/Math.PI)+8)%8];
          if (dirs.includes(dir)) dest.value=dir;
          heading=" · direzione "+dir+(dirs.includes(dir)?"":" già occupata");
        }
      }
      preview.hidden = false;
      result = data;
      tracked = follow;
      status.textContent = "Frame "+data.index+" · "+(data.pts_us/1e6).toFixed(3)+" s · "+
        (data.pose ? "posa stimata · "+data.pose.support+" punti" : follow ? data.support+" punti coerenti" : data.polygons.length+" contorni proposti")+
        (data.gyro==null ? "" : " · "+data.gyro.toFixed(2)+" rad/s")+
        heading+" · Controlla la direzione prima di salvare.";
    });
  }
  dialog.oncancel = e=>{ if (busy && result) e.preventDefault(); };
  dialog.onclose = ()=>abort.abort();
  el("close").onclick = ()=>dialog.close();
  el("solve").onclick = ()=>run(async()=>{ reset(); await trajectory(true); });
  el("posed").onclick = ()=>analyze(false,true);
  datum.onchange = ()=>{
    const absolute=datum.value==="absolute";
    height.min=absolute?100:.2;
    height.max=absolute?450:3;
    height.placeholder=absolute?"es. 222":"es. 1,55";
    height.value="";
    reset();
  };
  height.oninput = reset;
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
    if (!dirs.length) dest.add(new Option("Nessuna vista libera",""));
    const {sessions} = await post({action:"list"});
    if (!sessions.length) throw Error("Copia le sessioni OrbisCam in data/captures e riapri Video OrbisCam.");
    for (const s of sessions) session.add(new Option(s.name,s.id,false,s.id===source?.session));
    await info();
  });
}
