// Learn phase durations on this device. Byte progress applies only to the transfer.
const phases = [
  ["Lettura della mappa", 90],
  ["Download del modello 3D", 350],
  ["Decodifica di geometrie e texture", 750],
  ["Preparazione di percorsi e collisioni", 200],
  ["Posizionamento di alberi ed erba", 150],
  ["Preparazione della vista e della minimappa", 550],
];
const key = "unical.load.v1";
export const paint = () => new Promise(resolve =>
  requestAnimationFrame(() => requestAnimationFrame(resolve)));

export function loadingProgress() {
  const title = document.querySelector("#loading-text");
  const detail = document.querySelector("#loading-detail");
  const bar = document.querySelector("#loading-bar");
  const weights = phases.map(([, ms]) => ms);
  let learned = false;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (saved?.length === phases.length && saved.every(ms => Number.isFinite(ms) && ms > 0)) {
      weights.splice(0, weights.length, ...saved);
      learned = true;
    }
  } catch { /* Storage is optional. */ }

  let index = -1, start, percent = 0, bytes = "", fraction = 0;
  const samples = [];
  const sum = values => values.reduce((a, b) => a+b, 0);
  function update() {
    const elapsed = performance.now()-start;
    const estimate = weights[index];
    const transfer = index === 1 && fraction > 0;
    const progress = transfer ? fraction : elapsed/(elapsed + estimate);
    const remaining = sum(weights.slice(index+1)) +
      (transfer ? elapsed*(1-fraction)/fraction : Math.max(0, estimate-elapsed));
    const completed = sum(weights.slice(0,index)) + estimate*progress;
    percent = Math.max(percent, Math.min(99, Math.floor(100*completed/sum(weights))));
    bar.style.width = percent + "%";
    const eta = learned && (transfer || elapsed < estimate*1.5) && remaining > 1000
      ? " · circa " + Math.ceil(remaining/1000) + " s" : "";
    detail.textContent = percent + "% · fase " + (index+1) + "/" + phases.length + bytes + eta;
  }
  const timer = setInterval(update, 100);
  return {
    async next() {
      if (index >= 0) samples.push(performance.now()-start);
      start = performance.now();
      title.textContent = phases[++index][0];
      bytes = "";
      fraction = 0;
      update();
      await paint();
    },
    download({loaded, total}) {
      fraction = total ? Math.min(1, loaded/total) : 0;
      bytes = " · " + (loaded/1048576).toFixed(1) + " MB";
      update();
    },
    finish(error) {
      clearInterval(timer);
      const overlay = document.querySelector("#loading");
      if (error) {
        document.querySelector("#landing-actions")?.classList.remove("hidden");
        document.querySelector("#btn-enter-explore")?.classList.add("hidden");
        document.querySelector("#loading-progress-wrap")?.classList.remove("hidden");
        title.textContent = "Errore durante la fase “" + phases[index][0] + "”";
        detail.textContent = "Ricarica la pagina per riprovare.";
        return;
      }
      samples.push(performance.now()-start);
      try {
        localStorage.setItem(key, JSON.stringify(samples.map((ms, i) =>
          Math.min(60000, learned ? .65*ms + .35*weights[i] : ms))));
      } catch { /* Private browsing. */ }
      bar.style.width = "100%";
      title.textContent = "Campus pronto";
      detail.textContent = "100%";
      overlay.dataset.ready = "1";
      // Only dismiss automatically if the user already clicked "Esplora UniCal"
      if (overlay.dataset.entered === "1") {
        setTimeout(() => overlay.classList.add("hidden"), 160);
      }
    }
  };
}
