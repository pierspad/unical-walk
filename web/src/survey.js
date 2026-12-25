import "./survey.css";

const params = new URLSearchParams(window.location.search);
const customApi = params.get("api") || "";
const isLocalHost = ["127.0.0.1", "localhost"].includes(window.location.hostname);

const COMPASS = [
  { dir: "N", heading: 0 },
  { dir: "NE", heading: 45 },
  { dir: "E", heading: 90 },
  { dir: "SE", heading: 135 },
  { dir: "S", heading: 180 },
  { dir: "SW", heading: 225 },
  { dir: "W", heading: 270 },
  { dir: "NW", heading: 315 },
];

const EXT_ICON = `<svg viewBox="0 0 24 24"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6M15 3h6v6M10 14L21 3"/></svg>`;

const state = {
  apiBase: "",
  localMode: false,
  mapData: null,
  annotations: { version: "2.0.0", buildings: {}, shapes: [], map_markers: [] },
  localViews: {},
  mode: "buildings", // 'buildings' | 'area'
  layers: { roads: true, footways: true, venues: true, benches: true },
  selectedId: null,
  hoveredId: null,
  view: { cx: 16.226, cy: 39.3612, scale: 62000 },
  areaRect: null,
  // Sub-navbar Tracer
  tracerOpen: false,
  tracerDir: null,
  tracerPose: null,
  tracerImg: null,
  tracerTool: "line",
  lineStart: null,
  doorStart: null,
  cursorNorm: null,
};

const els = {
  back3d: document.querySelector("#back-3d"),
  modeDot: document.querySelector("#mode-dot"),
  modeText: document.querySelector("#mode-text"),
  searchInput: document.querySelector("#search-input"),
  searchResults: document.querySelector("#search-results"),
  btnSave: document.querySelector("#btn-save-local"),
  btnContribute: document.querySelector("#btn-contribute"),
  inputImport: document.querySelector("#input-import-json"),
  toolBuildings: document.querySelector("#tool-buildings"),
  toolArea: document.querySelector("#tool-area"),
  mapCanvas: document.querySelector("#map-canvas"),
  guideBar: document.querySelector("#guide-bar"),
  guideClose: document.querySelector("#guide-close"),
  hoverTip: document.querySelector("#hover-tip"),
  btnZoomIn: document.querySelector("#btn-zoom-in"),
  btnZoomOut: document.querySelector("#btn-zoom-out"),
  btnReset: document.querySelector("#btn-reset-view"),
  areaCard: document.querySelector("#area-card"),
  areaClear: document.querySelector("#area-clear"),
  areaMeta: document.querySelector("#area-meta"),
  areaName: document.querySelector("#area-name"),
  btnFetch: document.querySelector("#btn-fetch-region"),
  fetchLabel: document.querySelector("#fetch-btn-label"),
  areaResult: document.querySelector("#area-result"),
  drawer: document.querySelector("#building-drawer"),
  drawerClose: document.querySelector("#drawer-close"),
  drawerFooter: document.querySelector("#drawer-footer"),
  btnAutoAcquire: document.querySelector("#btn-auto-acquire"),
  acquireLabel: document.querySelector("#acquire-label"),
  bName: document.querySelector("#b-name"),
  bCoords: document.querySelector("#b-coords"),
  compassGrid: document.querySelector("#compass-grid"),
  bLevels: document.querySelector("#b-levels"),
  bNote: document.querySelector("#b-note"),
  btnCleanup: document.querySelector("#btn-cleanup-media"),
  tracerView: document.querySelector("#tracer-view"),
  tracerBack: document.querySelector("#tracer-back"),
  tracerTitle: document.querySelector("#tracer-title"),
  tracerPose: document.querySelector("#tracer-pose"),
  tracerDirBar: document.querySelector("#tracer-dir-bar"),
  tracerEarth: document.querySelector("#tracer-earth-link"),
  tracerEmptyEarth: document.querySelector("#tracer-empty-earth"),
  tracerFile: document.querySelector("#tracer-file-input"),
  tracerStage: document.querySelector("#tracer-stage"),
  tracerCanvas: document.querySelector("#tracer-canvas"),
  tracerEmpty: document.querySelector("#tracer-empty"),
  contribModal: document.querySelector("#contrib-modal"),
  contribClose: document.querySelector("#contrib-close"),
  contribStats: document.querySelector("#contrib-stats"),
  btnCopyJson: document.querySelector("#btn-copy-json"),
  btnExportJson: document.querySelector("#btn-export-json"),
  btnGithubIssue: document.querySelector("#btn-github-issue"),
  toast: document.querySelector("#toast"),
};

function toast(msg, ms = 2400) {
  els.toast.textContent = msg;
  els.toast.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => els.toast.classList.add("hidden"), ms);
}

function getBuilding(id) {
  return state.mapData?.buildings?.find((b) => b.id === id) || null;
}

function ensureBuildingRecord(id) {
  if (!state.annotations.buildings) state.annotations.buildings = {};
  if (!state.annotations.buildings[id]) {
    state.annotations.buildings[id] = { views: {}, levels: null, notes: "" };
  }
  if (!state.annotations.buildings[id].views) state.annotations.buildings[id].views = {};
  return state.annotations.buildings[id];
}

function computePose(b, dir, heading) {
  const dist = Math.round(Math.min(160, Math.max(55, (b.radius_m || 20) * 3.2)));
  const tilt = 60;
  const alt = Math.round((b.ground_asl_m || 210) + ((b.levels || 3) * 3.5) * 0.4);
  const earth_url =
    `https://earth.google.com/web/@${b.lat.toFixed(7)},${b.lon.toFixed(7)},` +
    `${alt}a,${dist}d,35y,${heading}h,${tilt}t,0r`;
  return { dir, lat: b.lat, lon: b.lon, alt_m: alt, dist_m: dist, heading_deg: heading, tilt_deg: tilt, earth_url };
}

function viewPhotoRel(id, dir) {
  return state.localViews[id]?.[dir] || state.annotations.buildings?.[id]?.views?.[dir]?.photo || "";
}

function viewState(id, dir) {
  const v = state.annotations.buildings?.[id]?.views?.[dir];
  const hasPhoto = Boolean(viewPhotoRel(id, dir));
  const linesN = (v?.lines?.length || 0) + (v?.doors?.length || 0);
  if (linesN > 0) return { cls: "traced", linesN, hasPhoto };
  if (hasPhoto) return { cls: "has-photo", linesN: 0, hasPhoto };
  return { cls: "", linesN: 0, hasPhoto: false };
}

function buildingStatus(id) {
  let photoCount = 0;
  let tracedCount = 0;
  for (const c of COMPASS) {
    const vs = viewState(id, c.dir);
    if (vs.hasPhoto) photoCount++;
    if (vs.linesN > 0) tracedCount++;
  }
  if (tracedCount >= 4) return { status: "complete", photoCount, tracedCount };
  if (photoCount > 0 || tracedCount > 0) return { status: "partial", photoCount, tracedCount };
  return { status: "empty", photoCount: 0, tracedCount: 0 };
}

function persistLocal() {
  try {
    localStorage.setItem("unical_studio_annotations", JSON.stringify(state.annotations));
  } catch {
    // optional
  }
}

async function saveToRepo(silent = false) {
  if (!state.localMode) {
    if (!silent) openContribModal();
    return;
  }
  const r = await fetch(`${state.apiBase}/api/annotations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(state.annotations),
  });
  if (!r.ok) {
    if (!silent) toast("Errore salvataggio");
    return;
  }
  if (!silent) {
    const res = await r.json();
    toast(`Salvato · ${res.buildings} edifici · ${res.lines} elementi`);
  }
}

function exportJson() {
  const blob = new Blob([JSON.stringify(state.annotations, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "annotations.json";
  a.click();
  URL.revokeObjectURL(a.href);
  toast("Scaricato annotations.json");
}

function openContribModal() {
  const bMap = state.annotations.buildings || {};
  const bCount = Object.keys(bMap).length;
  const lCount = Object.values(bMap).reduce(
    (acc, rec) =>
      acc + Object.values(rec?.views || {}).reduce((a, v) => a + (v?.lines?.length || 0) + (v?.doors?.length || 0), 0),
    0
  );
  els.contribStats.textContent = `${bCount} edifici · ${lCount} linee e porte`;
  const title = encodeURIComponent(`Contributo dati UniCal (${bCount} edifici)`);
  const body = encodeURIComponent(
    `Ho annotato ${bCount} edifici (${lCount} elementi) dalla mappa online di UniCal.\n\nAllega o incolla qui sotto il contenuto di annotations.json:\n\n\`\`\`json\n\n\`\`\``
  );
  els.btnGithubIssue.href = `https://github.com/pierspad/unical-walk/issues/new?title=${title}&body=${body}`;
  els.contribModal.classList.remove("hidden");
}

els.btnContribute.addEventListener("click", openContribModal);
els.contribClose.addEventListener("click", () => els.contribModal.classList.add("hidden"));
els.contribModal.addEventListener("click", (e) => {
  if (e.target === els.contribModal) els.contribModal.classList.add("hidden");
});
els.btnExportJson.addEventListener("click", exportJson);
els.btnCopyJson.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(JSON.stringify(state.annotations, null, 2));
    toast("JSON copiato negli appunti");
  } catch {
    exportJson();
  }
});

if (localStorage.getItem("unical_guide_hidden") === "1") {
  els.guideBar.classList.add("hidden");
}
els.guideClose.addEventListener("click", () => {
  els.guideBar.classList.add("hidden");
  try {
    localStorage.setItem("unical_guide_hidden", "1");
  } catch {
    // optional
  }
});

async function probeLocalApi() {
  const cands = [];
  if (customApi) cands.push(customApi.replace(/\/$/, ""));
  if (window.location.port === "5174") cands.push("");
  if (isLocalHost) cands.push("http://127.0.0.1:5174");
  for (const base of cands) {
    try {
      const r = await fetch(`${base}/api/health`, { signal: AbortSignal.timeout(800) });
      if (r.ok) {
        state.apiBase = base;
        state.localMode = true;
        return true;
      }
    } catch {
      // static fallback
    }
  }
  return false;
}

async function init() {
  if (els.back3d && window.location.port === "5174") {
    els.back3d.href = "http://127.0.0.1:5173/unical-walk/";
  }
  await probeLocalApi();
  els.modeDot.className = `status-pill ${state.localMode ? "local" : "static"}`;
  els.modeText.textContent = state.localMode ? "Locale" : "Online";
  els.btnSave.classList.toggle("hidden", !state.localMode);
  els.btnAutoAcquire.classList.toggle("hidden", !state.localMode);
  els.fetchLabel.textContent = state.localMode ? "Scarica Dati Open" : "Scarica region.json";

  try {
    if (state.localMode) {
      const [sd, cm] = await Promise.all([
        fetch(`${state.apiBase}/api/survey-data`).then((r) => r.json()),
        fetch(`${state.apiBase}/api/campus-map`).then((r) => r.json()),
      ]);
      state.mapData = cm;
      state.annotations = sd.annotations || state.annotations;
      if (!state.annotations.buildings) state.annotations.buildings = {};
      state.localViews = sd.local_building_views || {};
    } else {
      const [sd, cm] = await Promise.all([
        fetch("./survey/survey_data.json").then((r) => r.json()),
        fetch("./survey/campus_map.json").then((r) => r.json()),
      ]);
      state.mapData = cm;
      const draft = localStorage.getItem("unical_studio_annotations");
      state.annotations = draft ? JSON.parse(draft) : sd.annotations || state.annotations;
      if (!state.annotations.buildings) state.annotations.buildings = {};
    }
  } catch (err) {
    console.error(err);
    toast("Errore caricamento mappa");
    return;
  }

  resetMapView();
}

// --- Search (buildings + named venues + POIs) ---
function runSearch(query) {
  const q = query.trim().toLowerCase();
  if (!q || !state.mapData) {
    els.searchResults.classList.add("hidden");
    return;
  }
  const hits = [];
  for (const b of state.mapData.buildings || []) {
    if (b.name.toLowerCase().includes(q) || b.id.toLowerCase().includes(q)) {
      hits.push({ kind: b.category === "cubo" ? "Cubo" : "Edificio", label: b.name, lat: b.lat, lon: b.lon, building: b });
    }
    if (hits.length >= 12) break;
  }
  if (hits.length < 14) {
    for (const v of state.mapData.venues || []) {
      if (v.name.toLowerCase().includes(q)) {
        hits.push({ kind: v.kind, label: v.name, lat: v.lat, lon: v.lon, building: null });
      }
      if (hits.length >= 14) break;
    }
  }
  if (!hits.length) {
    els.searchResults.innerHTML = `<div class="sr-item"><span class="sr-kind">Nessun risultato</span></div>`;
  } else {
    els.searchResults.innerHTML = hits
      .map((h, i) => `<button class="sr-item" type="button" data-hi="${i}"><span>${h.label}</span><span class="sr-kind">${h.kind}</span></button>`)
      .join("");
    els.searchResults.querySelectorAll("[data-hi]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = hits[Number(btn.dataset.hi)];
        if (state.tracerOpen) closeTracer();
        state.view.cx = item.lon;
        state.view.cy = item.lat;
        state.view.scale = Math.max(state.view.scale, 130000);
        els.searchResults.classList.add("hidden");
        els.searchInput.value = item.label;
        if (item.building) openDrawer(item.building);
        else drawMap();
      });
    });
  }
  els.searchResults.classList.remove("hidden");
}
els.searchInput.addEventListener("input", () => runSearch(els.searchInput.value));
document.addEventListener("click", (e) => {
  if (!e.target.closest(".search-wrap")) els.searchResults.classList.add("hidden");
});

// --- Layer toggles ---
document.querySelectorAll(".layer-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const k = btn.dataset.layer;
    state.layers[k] = !state.layers[k];
    btn.classList.toggle("active", state.layers[k]);
    drawMap();
  });
});

// --- Map projection & rendering ---
function syncCanvas(canvas) {
  const rect = canvas.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.max(80, Math.round(rect.width * dpr));
  const h = Math.max(80, Math.round(rect.height * dpr));
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  return { dpr, rw: rect.width, rh: rect.height };
}

const COS_LAT = Math.cos((39.3622 * Math.PI) / 180);

function llToPx(lon, lat, rw, rh) {
  return [
    rw * 0.5 + (lon - state.view.cx) * COS_LAT * state.view.scale,
    rh * 0.5 - (lat - state.view.cy) * state.view.scale,
  ];
}

function pxToLl(x, y, rw, rh) {
  return [
    state.view.cx + (x - rw * 0.5) / (COS_LAT * state.view.scale),
    state.view.cy - (y - rh * 0.5) / state.view.scale,
  ];
}

function pointInRing(lon, lat, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1];
    const xj = ring[j][0], yj = ring[j][1];
    if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / (yj - yi + 1e-12) + xi) {
      inside = !inside;
    }
  }
  return inside;
}

function hitTestBuilding(lon, lat) {
  let hit = null;
  let bestArea = Infinity;
  for (const b of state.mapData?.buildings || []) {
    if (!b.ring || b.ring.length < 3) continue;
    if (pointInRing(lon, lat, b.ring)) {
      const a = b.area_m2 || 99999;
      if (a < bestArea) {
        bestArea = a;
        hit = b;
      }
    }
  }
  return hit;
}

function resetMapView() {
  const b = state.mapData?.bounds || [39.3527, 16.2185, 39.3695, 16.2333];
  state.view.cx = (b[1] + b[3]) * 0.5;
  state.view.cy = (b[0] + b[2]) * 0.5;
  const rect = els.mapCanvas.getBoundingClientRect();
  const rh = Math.max(300, rect.height || 640);
  state.view.scale = (rh * 0.84) / Math.max(0.004, b[2] - b[0]);
  drawMap();
}

function drawMap() {
  if (!state.mapData || state.tracerOpen) return;
  const { dpr, rw, rh } = syncCanvas(els.mapCanvas);
  const ctx = els.mapCanvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  ctx.fillStyle = "#0b0f14";
  ctx.fillRect(0, 0, rw, rh);

  // 1. Real OSM areas (green, parking, plaza, water)
  for (const a of state.mapData.areas || []) {
    if (!a.ring?.length) continue;
    ctx.beginPath();
    a.ring.forEach(([lo, la], i) => {
      const [x, y] = llToPx(lo, la, rw, rh);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    if (a.kind === "green") ctx.fillStyle = "rgba(38, 72, 52, 0.24)";
    else if (a.kind === "parking") ctx.fillStyle = "rgba(56, 68, 86, 0.34)";
    else if (a.kind === "water") ctx.fillStyle = "rgba(37, 99, 138, 0.36)";
    else ctx.fillStyle = "rgba(100, 116, 139, 0.20)";
    ctx.fill();
  }

  // 2. ALL real OSM roads, service roads, footways & steps
  for (const r of state.mapData.roads || []) {
    const isFoot = r.kind === "footway" || r.kind === "steps";
    if (isFoot && !state.layers.footways) continue;
    if (!isFoot && !state.layers.roads) continue;
    if (!r.line?.length) continue;

    ctx.beginPath();
    r.line.forEach(([lo, la], i) => {
      const [x, y] = llToPx(lo, la, rw, rh);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    if (r.kind === "road") {
      ctx.strokeStyle = "rgba(148, 163, 184, 0.42)";
      ctx.lineWidth = state.view.scale > 95000 ? 4.2 : 2.2;
      ctx.setLineDash([]);
    } else if (r.kind === "service") {
      ctx.strokeStyle = "rgba(120, 135, 155, 0.30)";
      ctx.lineWidth = state.view.scale > 95000 ? 2.4 : 1.2;
      ctx.setLineDash([]);
    } else if (r.kind === "steps") {
      ctx.strokeStyle = "rgba(230, 169, 60, 0.58)";
      ctx.lineWidth = 2.0;
      ctx.setLineDash([2.5, 2.5]);
    } else {
      ctx.strokeStyle = "rgba(203, 213, 225, 0.26)";
      ctx.lineWidth = state.view.scale > 95000 ? 1.5 : 0.9;
      ctx.setLineDash([3, 3]);
    }
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // 3. Ponte Pietro Bucci spine
  if (state.mapData.bridge?.length > 1) {
    ctx.beginPath();
    state.mapData.bridge.forEach(([lo, la], i) => {
      const [x, y] = llToPx(lo, la, rw, rh);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "rgba(230, 169, 60, 0.72)";
    ctx.lineWidth = state.view.scale > 95000 ? 5.0 : 3.2;
    ctx.stroke();
  }

  // 4. ALL real buildings
  for (const b of state.mapData.buildings || []) {
    if (!b.ring?.length) continue;
    const st = buildingStatus(b.id).status;
    const isSel = b.id === state.selectedId;
    const isHov = b.id === state.hoveredId;

    ctx.beginPath();
    b.ring.forEach(([lo, la], i) => {
      const [x, y] = llToPx(lo, la, rw, rh);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();

    if (st === "complete") {
      ctx.fillStyle = isHov ? "rgba(52,195,143,0.44)" : "rgba(52,195,143,0.30)";
      ctx.strokeStyle = isSel ? "#ffffff" : "rgba(52,195,143,0.80)";
    } else if (st === "partial") {
      ctx.fillStyle = isHov ? "rgba(230,169,60,0.42)" : "rgba(230,169,60,0.26)";
      ctx.strokeStyle = isSel ? "#ffffff" : "rgba(230,169,60,0.75)";
    } else if (b.category === "cubo") {
      ctx.fillStyle = isHov ? "rgba(148,163,184,0.36)" : "rgba(100,116,139,0.24)";
      ctx.strokeStyle = isSel ? "#da5f49" : "rgba(148,163,184,0.46)";
    } else {
      ctx.fillStyle = isHov ? "rgba(100,116,139,0.28)" : "rgba(71,85,105,0.18)";
      ctx.strokeStyle = isSel ? "#da5f49" : "rgba(100,116,139,0.30)";
    }
    ctx.fill();
    ctx.lineWidth = isSel ? 2.4 : isHov ? 1.6 : 1;
    ctx.stroke();

    if (state.view.scale > 95000 && (b.category === "cubo" || isSel || isHov)) {
      const [cx, cy] = llToPx(b.lon, b.lat, rw, rh);
      ctx.font = `${isSel ? "700" : "500"} 10px Inter, system-ui, sans-serif`;
      ctx.fillStyle = isSel ? "#fff" : "rgba(238,242,246,0.82)";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(b.name, cx, cy);
    }
  }

  // 5. Real OSM benches
  if (state.layers.benches && state.view.scale > 70000) {
    ctx.fillStyle = "rgba(226, 232, 240, 0.72)";
    for (const [lo, la] of state.mapData.benches || []) {
      const [x, y] = llToPx(lo, la, rw, rh);
      ctx.fillRect(x - 2, y - 2, 4, 4);
    }
  }

  // 6. Real OSM named venues (bars, mensas, libraries, offices, bus stops)
  if (state.layers.venues) {
    for (const v of state.mapData.venues || []) {
      const [x, y] = llToPx(v.lon, v.lat, rw, rh);
      if (x < -40 || x > rw + 40 || y < -20 || y > rh + 20) continue;
      ctx.fillStyle = "rgba(238, 242, 246, 0.85)";
      ctx.strokeStyle = "#0b0f14";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(x, y, state.view.scale > 85000 ? 3.2 : 2.3, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      if (state.view.scale > 66000) {
        ctx.font = "500 10px Inter, system-ui, sans-serif";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillStyle = "rgba(11, 15, 20, 0.82)";
        const shortName = v.name.length > 26 ? `${v.name.slice(0, 25)}…` : v.name;
        const tw = ctx.measureText(shortName).width;
        ctx.fillRect(x + 5, y - 7, tw + 6, 14);
        ctx.fillStyle = "rgba(226, 232, 240, 0.88)";
        ctx.fillText(shortName, x + 8, y + 0.5);
      }
    }
  }

  // 7. Drawn Area rectangle
  if (state.areaRect) {
    const { s, w, n, e } = state.areaRect;
    const [x0, y0] = llToPx(w, n, rw, rh);
    const [x1, y1] = llToPx(e, s, rw, rh);
    ctx.fillStyle = "rgba(199, 81, 61, 0.14)";
    ctx.strokeStyle = "#da5f49";
    ctx.lineWidth = 2;
    ctx.setLineDash([6, 4]);
    ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
    ctx.setLineDash([]);
  }
}

// --- Building drawer (Piani + Nota only — NO Altezza!) ---
function openDrawer(b) {
  state.selectedId = b.id;
  const rec = ensureBuildingRecord(b.id);
  els.bName.textContent = b.name;
  els.bCoords.textContent = `${b.lat.toFixed(5)}, ${b.lon.toFixed(5)} · ${b.ground_asl_m}m`;
  els.bLevels.value = rec.levels ?? b.levels ?? "";
  els.bNote.value = rec.notes || "";

  els.compassGrid.innerHTML = COMPASS.map((c) => {
    const pose = computePose(b, c.dir, c.heading);
    const vs = viewState(b.id, c.dir);
    return `
      <div class="angle-cell ${vs.cls}" data-dir="${c.dir}">
        <div class="angle-top">
          <span class="angle-dir">${c.dir}</span>
          <span class="angle-dot"></span>
        </div>
        <div class="angle-bot">
          <span>${vs.linesN > 0 ? `${vs.linesN}` : `${pose.heading_deg}°`}</span>
          <a class="angle-ext" href="${pose.earth_url}" target="_blank" rel="noopener" title="Apri ${c.dir} in Google Earth" data-ext="1">${EXT_ICON}</a>
        </div>
      </div>
    `;
  }).join("");

  els.compassGrid.querySelectorAll(".angle-ext").forEach((a) => {
    a.addEventListener("click", (e) => e.stopPropagation());
  });
  els.compassGrid.querySelectorAll(".angle-cell").forEach((cell) => {
    cell.addEventListener("click", () => {
      const dir = cell.dataset.dir;
      const meta = COMPASS.find((c) => c.dir === dir);
      openTracer(b, computePose(b, dir, meta.heading));
    });
  });

  const hasLocalPhotos = Object.keys(state.localViews[b.id] || {}).length > 0;
  els.drawerFooter.classList.toggle("hidden", !(state.localMode && hasLocalPhotos));
  els.drawer.classList.remove("hidden");
  drawMap();
}

function closeDrawer() {
  state.selectedId = null;
  els.drawer.classList.add("hidden");
  drawMap();
}
els.drawerClose.addEventListener("click", closeDrawer);

els.bLevels.addEventListener("input", () => {
  if (!state.selectedId) return;
  const rec = ensureBuildingRecord(state.selectedId);
  rec.levels = els.bLevels.value === "" ? null : parseInt(els.bLevels.value, 10);
  persistLocal();
});
els.bNote.addEventListener("input", () => {
  if (!state.selectedId) return;
  const rec = ensureBuildingRecord(state.selectedId);
  rec.notes = els.bNote.value;
  persistLocal();
});

// 1-Click Auto-Acquire local open Mapillary street-level views matched by GPS bearing!
els.btnAutoAcquire.addEventListener("click", async () => {
  if (!state.localMode || !state.selectedId) return;
  const b = getBuilding(state.selectedId);
  if (!b) return;
  els.btnAutoAcquire.disabled = true;
  els.acquireLabel.textContent = "Ricerca viste...";
  try {
    const r = await fetch(`${state.apiBase}/api/auto-acquire-views`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ building_id: b.id, lat: b.lat, lon: b.lon, radius_m: b.radius_m || 20 }),
    });
    const res = await r.json();
    if (!r.ok || !res.ok) throw new Error(res.error || "Errore");
    const rec = ensureBuildingRecord(b.id);
    for (const [d, info] of Object.entries(res.matched || {})) {
      const existing = rec.views[d] || {};
      if (existing.photo && String(existing.photo).includes("photos_private")) continue;
      rec.views[d] = {
        ...existing,
        photo: info.path,
        source: info.source,
        pose: { ...(existing.pose || {}), cam_lat: info.lat, cam_lon: info.lon, compass_angle: info.compass_angle, dist_m: info.dist_m },
        lines: existing.lines || [],
        doors: existing.doors || [],
      };
    }
    toast(res.count > 0 ? `Trovate ${res.count}/8 viste open (Mapillary)` : "Nessuna foto Mapillary vicina — usa Earth + Ctrl+V");
    openDrawer(b);
  } catch (err) {
    toast(String(err.message || err));
  } finally {
    els.btnAutoAcquire.disabled = false;
    els.acquireLabel.textContent = "Acquisisci viste open";
  }
});

els.btnCleanup.addEventListener("click", async () => {
  if (!state.localMode || !state.selectedId) return;
  const b = getBuilding(state.selectedId);
  const r = await fetch(`${state.apiBase}/api/cleanup-building`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ building_id: state.selectedId }),
  });
  if (r.ok) {
    const res = await r.json();
    delete state.localViews[state.selectedId];
    toast(`Rimosse ${res.removed_files} foto grezze`);
    if (b) openDrawer(b);
  }
});

// --- Map Pointer Interactions ---
let mapDrag = null;
let areaStartLL = null;

els.mapCanvas.addEventListener("pointerdown", (e) => {
  const rect = els.mapCanvas.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  if (state.mode === "area") {
    const [lon, lat] = pxToLl(mx, my, rect.width, rect.height);
    areaStartLL = { lon, lat };
    state.areaRect = { s: lat, w: lon, n: lat, e: lon };
    drawMap();
    return;
  }
  mapDrag = { x: e.clientX, y: e.clientY, cx: state.view.cx, cy: state.view.cy, moved: 0 };
});

window.addEventListener("pointermove", (e) => {
  const rect = els.mapCanvas.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;

  if (areaStartLL) {
    const [lon, lat] = pxToLl(mx, my, rect.width, rect.height);
    state.areaRect = {
      s: Math.min(areaStartLL.lat, lat),
      n: Math.max(areaStartLL.lat, lat),
      w: Math.min(areaStartLL.lon, lon),
      e: Math.max(areaStartLL.lon, lon),
    };
    drawMap();
    return;
  }

  if (mapDrag) {
    const dx = e.clientX - mapDrag.x;
    const dy = e.clientY - mapDrag.y;
    mapDrag.moved += Math.hypot(dx, dy);
    state.view.cx = mapDrag.cx - dx / (COS_LAT * state.view.scale);
    state.view.cy = mapDrag.cy + dy / state.view.scale;
    drawMap();
    return;
  }

  if (!state.tracerOpen && state.mode === "buildings" && e.target === els.mapCanvas) {
    const [lon, lat] = pxToLl(mx, my, rect.width, rect.height);
    const hit = hitTestBuilding(lon, lat);
    const nextId = hit?.id || null;
    if (nextId !== state.hoveredId) {
      state.hoveredId = nextId;
      drawMap();
    }
    if (hit) {
      const st = buildingStatus(hit.id);
      els.hoverTip.textContent = `${hit.name} · ${st.tracedCount}/8`;
      els.hoverTip.style.left = `${e.clientX + 12}px`;
      els.hoverTip.style.top = `${e.clientY + 12}px`;
      els.hoverTip.classList.remove("hidden");
    } else {
      els.hoverTip.classList.add("hidden");
    }
  } else {
    els.hoverTip.classList.add("hidden");
  }
});

window.addEventListener("pointerup", (e) => {
  if (areaStartLL) {
    areaStartLL = null;
    const r = state.areaRect;
    if (r && r.n - r.s > 0.0003 && r.e - r.w > 0.0003) {
      const hKm = (r.n - r.s) * 111.32;
      const wKm = (r.e - r.w) * 111.32 * COS_LAT;
      els.areaMeta.textContent =
        `${r.s.toFixed(4)}, ${r.w.toFixed(4)} → ${r.n.toFixed(4)}, ${r.e.toFixed(4)} · ${(hKm * wKm).toFixed(2)} km²`;
      els.areaResult.classList.add("hidden");
      els.areaCard.classList.remove("hidden");
    } else {
      state.areaRect = null;
      els.areaCard.classList.add("hidden");
    }
    drawMap();
    return;
  }

  if (!mapDrag) return;
  const moved = mapDrag.moved;
  mapDrag = null;
  if (moved >= 6) return;

  const rect = els.mapCanvas.getBoundingClientRect();
  const [lon, lat] = pxToLl(e.clientX - rect.left, e.clientY - rect.top, rect.width, rect.height);
  const hit = hitTestBuilding(lon, lat);
  if (hit) openDrawer(hit);
});

els.mapCanvas.addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    const factor = e.deltaY > 0 ? 0.84 : 1.19;
    state.view.scale = Math.min(420000, Math.max(10000, state.view.scale * factor));
    drawMap();
  },
  { passive: false }
);

els.btnZoomIn.addEventListener("click", () => {
  state.view.scale = Math.min(420000, state.view.scale * 1.28);
  drawMap();
});
els.btnZoomOut.addEventListener("click", () => {
  state.view.scale = Math.max(10000, state.view.scale * 0.78);
  drawMap();
});
els.btnReset.addEventListener("click", resetMapView);

function setMapMode(next) {
  state.mode = next;
  if (state.tracerOpen) closeTracer();
  els.toolBuildings.classList.toggle("active", next === "buildings");
  els.toolArea.classList.toggle("active", next === "area");
  els.mapCanvas.classList.toggle("mode-area", next === "area");
  if (next === "area") {
    closeDrawer();
  } else {
    state.areaRect = null;
    els.areaCard.classList.add("hidden");
  }
  drawMap();
}
els.toolBuildings.addEventListener("click", () => setMapMode("buildings"));
els.toolArea.addEventListener("click", () => setMapMode("area"));

els.areaClear.addEventListener("click", () => {
  state.areaRect = null;
  els.areaCard.classList.add("hidden");
  drawMap();
});

els.btnFetch.addEventListener("click", async () => {
  if (!state.areaRect) return;
  const name = els.areaName.value.trim() || "custom_region";
  const bbox = state.areaRect;
  if (!state.localMode) {
    const blob = new Blob([JSON.stringify({ name, bbox }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${name}.region.json`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast(`Esportato ${name}.region.json`);
    return;
  }
  els.btnFetch.disabled = true;
  els.fetchLabel.textContent = "Scaricamento...";
  try {
    const r = await fetch(`${state.apiBase}/api/fetch-region`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, bbox }),
    });
    const res = await r.json();
    if (!r.ok || !res.ok) throw new Error(res.error || "Errore");
    const s = res.sources;
    els.areaResult.textContent =
      `${res.region_dir} · OSM ${s.osm_elements} · DEM ${s.dem_tiles} · Wiki ${s.wikimedia_count} · Mly ${s.mapillary_count}`;
    els.areaResult.classList.remove("hidden");
    toast("Dati regione scaricati");
  } catch (err) {
    els.areaResult.textContent = String(err.message || err);
    els.areaResult.classList.remove("hidden");
  } finally {
    els.btnFetch.disabled = false;
    els.fetchLabel.textContent = "Scarica Dati Open";
  }
});

// --- Sub-Navbar Inline 8-Angle Tracer ---
function getActiveViewRec() {
  if (!state.selectedId || !state.tracerDir) return null;
  const rec = ensureBuildingRecord(state.selectedId);
  if (!rec.views[state.tracerDir]) {
    rec.views[state.tracerDir] = { pose: state.tracerPose, photo: "", lines: [], doors: [] };
  }
  rec.views[state.tracerDir].pose = state.tracerPose;
  return rec.views[state.tracerDir];
}

function renderDirBar(b) {
  els.tracerDirBar.innerHTML = COMPASS.map((c) => {
    const vs = viewState(b.id, c.dir);
    return `
      <button class="dir-pill ${vs.cls} ${c.dir === state.tracerDir ? "active" : ""}" data-swdir="${c.dir}" type="button">
        <i></i><span>${c.dir}</span>
      </button>
    `;
  }).join("");
  els.tracerDirBar.querySelectorAll("[data-swdir]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const d = btn.dataset.swdir;
      const meta = COMPASS.find((c) => c.dir === d);
      openTracer(b, computePose(b, d, meta.heading));
    });
  });
}

function openTracer(b, pose) {
  state.tracerOpen = true;
  state.tracerDir = pose.dir;
  state.tracerPose = {
    lat: pose.lat, lon: pose.lon, alt_m: pose.alt_m,
    dist_m: pose.dist_m, heading_deg: pose.heading_deg, tilt_deg: pose.tilt_deg,
  };
  state.tracerImg = null;
  state.lineStart = null;
  state.doorStart = null;

  els.tracerTitle.textContent = `${b.name}`;
  els.tracerPose.textContent = `${pose.dir} · H ${pose.heading_deg}° · T ${pose.tilt_deg}° · ${pose.dist_m}m`;
  els.tracerEarth.href = pose.earth_url;
  els.tracerEmptyEarth.href = pose.earth_url;
  els.tracerEmpty.classList.remove("hidden");
  els.tracerView.classList.remove("hidden");
  renderDirBar(b);

  const rel = viewPhotoRel(b.id, pose.dir);
  if (state.localMode && rel) {
    loadTracerImg(`${state.apiBase}/api/photo/${encodeURIComponent(rel)}`);
  } else {
    drawTracer();
  }
}

function closeTracer() {
  state.tracerOpen = false;
  state.lineStart = null;
  state.doorStart = null;
  els.tracerView.classList.add("hidden");
  persistLocal();
  if (state.localMode) saveToRepo(true);
  const b = getBuilding(state.selectedId);
  if (b) openDrawer(b);
  drawMap();
}
els.tracerBack.addEventListener("click", closeTracer);

function loadTracerImg(src) {
  const img = new Image();
  img.onload = () => {
    state.tracerImg = img;
    els.tracerEmpty.classList.add("hidden");
    drawTracer();
  };
  img.onerror = () => toast("Immagine non disponibile");
  img.src = src;
}

async function ingestTracerImage(file) {
  if (!file || !file.type.startsWith("image/") || !state.tracerOpen) return;
  const reader = new FileReader();
  reader.onload = async () => {
    const dataUrl = String(reader.result);
    let pathKey = `local:${state.selectedId}_${state.tracerDir}`;
    if (state.localMode && state.selectedId) {
      const r = await fetch(`${state.apiBase}/api/upload-building-view`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          building_id: state.selectedId,
          dir: state.tracerDir,
          ...state.tracerPose,
          data_url: dataUrl,
        }),
      });
      if (r.ok) {
        const res = await r.json();
        pathKey = res.path;
        if (!state.localViews[state.selectedId]) state.localViews[state.selectedId] = {};
        state.localViews[state.selectedId][state.tracerDir] = res.path;
        toast(`Salvata ${res.name}`);
      }
    }
    const vrec = getActiveViewRec();
    if (vrec) {
      vrec.photo = pathKey;
      vrec.source = "google_earth_paste";
    }
    persistLocal();
    const b = getBuilding(state.selectedId);
    if (b) renderDirBar(b);
    loadTracerImg(dataUrl);
  };
  reader.readAsDataURL(file);
}

els.tracerFile.addEventListener("change", (e) => ingestTracerImage(e.target.files?.[0]));
els.tracerStage.addEventListener("dragover", (e) => e.preventDefault());
els.tracerStage.addEventListener("drop", (e) => {
  e.preventDefault();
  ingestTracerImage(e.dataTransfer?.files?.[0]);
});
window.addEventListener("paste", (e) => {
  if (!state.tracerOpen) return;
  const item = [...(e.clipboardData?.items || [])].find((it) => it.type.startsWith("image/"));
  if (item) ingestTracerImage(item.getAsFile());
});

document.querySelectorAll("[data-ttool]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-ttool]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.tracerTool = btn.dataset.ttool;
    state.lineStart = null;
    state.doorStart = null;
    drawTracer();
  });
});

function tracerBox(rw, rh) {
  const img = state.tracerImg;
  if (!img) return null;
  const pad = 18;
  const s = Math.min((rw - pad * 2) / img.width, (rh - pad * 2) / img.height);
  const w = img.width * s;
  const h = img.height * s;
  return { x: (rw - w) * 0.5, y: (rh - h) * 0.5, w, h };
}

function normFromEvent(e) {
  const rect = els.tracerCanvas.getBoundingClientRect();
  const box = tracerBox(rect.width, rect.height);
  if (!box) return null;
  return [
    Math.min(1, Math.max(0, (e.clientX - rect.left - box.x) / box.w)),
    Math.min(1, Math.max(0, (e.clientY - rect.top - box.y) / box.h)),
  ];
}

function snapAngle(p0, p1, shiftKey) {
  if (!shiftKey || !p0) return p1;
  const dx = p1[0] - p0[0];
  const dy = p1[1] - p0[1];
  const len = Math.hypot(dx, dy);
  if (len < 1e-4) return p1;
  const snapped = Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) * (Math.PI / 4);
  return [
    Math.min(1, Math.max(0, p0[0] + Math.cos(snapped) * len)),
    Math.min(1, Math.max(0, p0[1] + Math.sin(snapped) * len)),
  ];
}

function drawTracer() {
  if (!state.tracerOpen) return;
  const { dpr, rw, rh } = syncCanvas(els.tracerCanvas);
  const ctx = els.tracerCanvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = "#080b0f";
  ctx.fillRect(0, 0, rw, rh);
  if (!state.tracerImg) return;

  const box = tracerBox(rw, rh);
  ctx.drawImage(state.tracerImg, box.x, box.y, box.w, box.h);

  const vrec = state.annotations.buildings?.[state.selectedId]?.views?.[state.tracerDir];
  const toPx = ([nx, ny]) => [box.x + nx * box.w, box.y + ny * box.h];

  for (const ln of vrec?.lines || []) {
    const [x0, y0] = toPx(ln.p0);
    const [x1, y1] = toPx(ln.p1);
    ctx.strokeStyle = ln.kind === "stair" ? "#e6a93c" : "#eef2f6";
    ctx.lineWidth = ln.kind === "stair" ? 3 : 2.2;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    for (const [px, py] of [[x0, y0], [x1, y1]]) {
      ctx.fillStyle = ctx.strokeStyle;
      ctx.beginPath(); ctx.arc(px, py, 3, 0, Math.PI * 2); ctx.fill();
    }
  }
  for (const d of vrec?.doors || []) {
    const [x0, y0] = toPx([d.x0, d.y0]);
    const [x1, y1] = toPx([d.x1, d.y1]);
    ctx.fillStyle = "rgba(52, 195, 143, 0.25)";
    ctx.strokeStyle = "#34c38f";
    ctx.lineWidth = 2;
    ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
  }
  if (state.lineStart && state.cursorNorm) {
    const [x0, y0] = toPx(state.lineStart);
    const [x1, y1] = toPx(state.cursorNorm);
    ctx.strokeStyle = state.tracerTool === "stair" ? "#e6a93c" : "#da5f49";
    ctx.lineWidth = 2;
    ctx.setLineDash([5, 4]);
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    ctx.setLineDash([]);
  }
  if (state.doorStart && state.cursorNorm) {
    const [x0, y0] = toPx(state.doorStart);
    const [x1, y1] = toPx(state.cursorNorm);
    ctx.fillStyle = "rgba(52,195,143,0.18)";
    ctx.strokeStyle = "#34c38f";
    ctx.lineWidth = 2;
    ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
  }
}

function pointSegDist(px, py, x0, y0, x1, y1) {
  const dx = x1 - x0, dy = y1 - y0;
  const l2 = dx * dx + dy * dy;
  if (l2 < 1e-9) return Math.hypot(px - x0, py - y0);
  const t = Math.min(1, Math.max(0, ((px - x0) * dx + (py - y0) * dy) / l2));
  return Math.hypot(px - (x0 + t * dx), py - (y0 + t * dy));
}

els.tracerCanvas.addEventListener("pointerdown", (e) => {
  if (!state.tracerImg) return;
  const rawPt = normFromEvent(e);
  if (!rawPt) return;

  if (state.tracerTool === "erase") {
    const vrec = getActiveViewRec();
    if (!vrec) return;
    const [px, py] = rawPt;
    const li = vrec.lines.findIndex((ln) => pointSegDist(px, py, ln.p0[0], ln.p0[1], ln.p1[0], ln.p1[1]) < 0.02);
    if (li >= 0) {
      vrec.lines.splice(li, 1);
      persistLocal();
      const b = getBuilding(state.selectedId);
      if (b) renderDirBar(b);
      drawTracer();
      return;
    }
    const di = vrec.doors.findIndex((d) => px >= Math.min(d.x0, d.x1) && px <= Math.max(d.x0, d.x1) && py >= Math.min(d.y0, d.y1) && py <= Math.max(d.y0, d.y1));
    if (di >= 0) {
      vrec.doors.splice(di, 1);
      persistLocal();
      const b = getBuilding(state.selectedId);
      if (b) renderDirBar(b);
      drawTracer();
    }
    return;
  }

  if (state.tracerTool === "door") {
    state.doorStart = rawPt;
    state.cursorNorm = rawPt;
    return;
  }

  if (!state.lineStart) {
    state.lineStart = rawPt;
    state.cursorNorm = rawPt;
  } else {
    const endPt = snapAngle(state.lineStart, rawPt, e.shiftKey);
    const vrec = getActiveViewRec();
    vrec.lines.push({
      kind: state.tracerTool === "stair" ? "stair" : "edge",
      p0: [Number(state.lineStart[0].toFixed(4)), Number(state.lineStart[1].toFixed(4))],
      p1: [Number(endPt[0].toFixed(4)), Number(endPt[1].toFixed(4))],
    });
    state.lineStart = null;
    persistLocal();
    const b = getBuilding(state.selectedId);
    if (b) renderDirBar(b);
  }
  drawTracer();
});

els.tracerCanvas.addEventListener("pointermove", (e) => {
  if (!state.tracerImg) return;
  const rawPt = normFromEvent(e);
  if (!rawPt) return;
  state.cursorNorm = state.lineStart ? snapAngle(state.lineStart, rawPt, e.shiftKey) : rawPt;
  if (state.lineStart || state.doorStart) drawTracer();
});

els.tracerCanvas.addEventListener("pointerup", () => {
  if (!state.doorStart || !state.cursorNorm) return;
  const [x0, y0] = state.doorStart;
  const [x1, y1] = state.cursorNorm;
  if (Math.hypot(x1 - x0, y1 - y0) > 0.01) {
    const vrec = getActiveViewRec();
    vrec.doors.push({
      x0: Number(Math.min(x0, x1).toFixed(4)),
      y0: Number(Math.min(y0, y1).toFixed(4)),
      x1: Number(Math.max(x0, x1).toFixed(4)),
      y1: Number(Math.max(y0, y1).toFixed(4)),
    });
    persistLocal();
    const b = getBuilding(state.selectedId);
    if (b) renderDirBar(b);
  }
  state.doorStart = null;
  drawTracer();
});

els.btnSave.addEventListener("click", () => saveToRepo(false));
els.inputImport.addEventListener("change", async (e) => {
  const f = e.target.files?.[0];
  if (!f) return;
  try {
    state.annotations = JSON.parse(await f.text());
    if (!state.annotations.buildings) state.annotations.buildings = {};
    persistLocal();
    drawMap();
    if (state.selectedId) {
      const b = getBuilding(state.selectedId);
      if (b) openDrawer(b);
    }
    toast("Importato");
  } catch {
    toast("JSON non valido");
  }
});

window.addEventListener("resize", () => {
  drawMap();
  drawTracer();
});

window.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (!els.contribModal.classList.contains("hidden")) {
      els.contribModal.classList.add("hidden");
    } else if (state.tracerOpen) {
      if (state.lineStart) {
        state.lineStart = null;
        drawTracer();
      } else {
        closeTracer();
      }
    } else if (!els.drawer.classList.contains("hidden")) {
      closeDrawer();
    }
  }
});

init();
