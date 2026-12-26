import {cornerFinder} from "./imageCorners.js";
import {openOrbis} from "./orbisVideo.js";
import "./survey.css";
import {projectView,rectify,sides,suggestedSide,surfaceColors,toWorld,unrectify} from "./registration.js";
import {readFrame, regionCorner} from "./projection3d.js";
import {archiveView, matchVideoWalls, markMeasured, refreshRegions, refit, transferAreas} from "./viewEvidence.js";

const params = new URLSearchParams(window.location.search);
const customApi = params.get("api") || "";
const isLocalHost = ["127.0.0.1", "localhost"].includes(window.location.hostname);

import {COMPASS, computePose, plan} from "./orbits.js";
import {
  EARTH_TAB_NAME,
  asUrl,
  captureTab,
  closeEarthTab,
  hasActiveCaptureSession,
  localImage,
  onCaptureStateChange,
  openEarthTab,
  review,
  stopCaptureSession,
} from "./screenshots.js";

const COPY_ICON = `<svg viewBox="0 0 24 24"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`;
const CHECK_ICON = `<svg viewBox="0 0 24 24"><path d="M20 6L9 17l-5-5"/></svg>`;

const EXT_ICON = `<svg viewBox="0 0 24 24"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6M15 3h6v6M10 14L21 3"/></svg>`;

const state = {
  apiBase: "",
  localMode: false,
  mapData: null,
  annotations: { version: "2.0.0", buildings: {}, shapes: [], map_markers: [] },
  localViews: {},
  mode: "buildings", // 'buildings' | 'area'
  layers: { lidar: false, parking: true, trees: true, roads: true, footways: true, venues: true, benches: true },
  selectedId: null,
  hoveredId: null,
  view: { cx: 16.226, cy: 39.3612, scale: 62000 },
  areaRect: null,
  // Sub-navbar Tracer
  tracerOpen: false,
  tracerDir: null,
  tracerPose: null,
  tracerImg: null,
  tracerTool: "select",
  selectedRegionId: null,
  polyDraft: [],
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
  btnTriage: document.querySelector("#btn-triage-photos"),
  triageBadge: document.querySelector("#triage-badge"),
  cursorCoords: document.querySelector("#cursor-coords"),
  coveragePill: document.querySelector("#coverage-pill"),
  btnCopyBldgJson: document.querySelector("#btn-copy-bldg-json"),
  btnDlBldgJson: document.querySelector("#btn-dl-bldg-json"),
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
  bName: document.querySelector("#b-name"),
  bDept: document.querySelector("#b-dept"),
  bHostBtn: document.querySelector("#b-host-btn"),
  bDetailsFields: document.querySelector("#b-details-fields"),
  bCoords: document.querySelector("#b-coords"),
  bShare3d: document.querySelector("#b-share-3d"),
  bShareOsm: document.querySelector("#b-share-osm"),
  bShareGmaps: document.querySelector("#b-share-gmaps"),
  bShareCopy: document.querySelector("#b-share-copy"),
  compassGrid: document.querySelector("#compass-grid"),
  bLevels: document.querySelector("#b-levels"),
  bLevelsVerified: document.querySelector("#b-levels-verified"),
  bLevelsBadge: document.querySelector("#b-levels-badge"),
  bArchetype: document.querySelector("#b-archetype"),
  bHeightOverride: document.querySelector("#b-height-override"),
  bIgnoreLidar: document.querySelector("#b-ignore-lidar"),
  bLidarBadge: document.querySelector("#b-lidar-badge"),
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

function getEntity(id) {
  if (!id || !state.mapData) return null;
  return (
    state.mapData.buildings?.find((b) => b.id === id) ||
    state.mapData.areas?.find((a) => a.id === id) ||
    state.mapData.venues?.find((v) => v.id === id && v.traceable !== false) ||
    null
  );
}

function getBuilding(id) {
  return getEntity(id);
}

function currentPoseOptions() {
  const tiltRaw = document.querySelector("#capture-tilt")?.value ?? "";
  const distRaw = document.querySelector("#capture-dist")?.value ?? "";
  return {
    buildings: state.mapData?.buildings || null,
    tilt_deg: tiltRaw === "" ? null : Number(tiltRaw),
    dist_m: distRaw === "" ? null : Number(distRaw),
  };
}

function ensureBuildingRecord(id) {
  if (!state.annotations.buildings) state.annotations.buildings = {};
  if (!state.annotations.buildings[id]) {
    state.annotations.buildings[id] = { views: {}, levels: null, notes: "" };
  }
  const ent = getEntity(id);
  if (ent) {
    if (!state.annotations.buildings[id].name && ent.name) state.annotations.buildings[id].name = ent.name;
    if (!state.annotations.buildings[id].entity_type) state.annotations.buildings[id].entity_type = ent.entity_type || "building";
  }
  if (!state.annotations.buildings[id].views) state.annotations.buildings[id].views = {};
  return state.annotations.buildings[id];
}

function viewPhotoRel(id, dir) {
  return state.localViews[id]?.[dir] || state.annotations.buildings?.[id]?.views?.[dir]?.photo || "";
}

function viewState(id, dir) {
  const v = state.annotations.buildings?.[id]?.views?.[dir];
  const hasPhoto = Boolean(viewPhotoRel(id, dir));
  const linesN = (v?.lines?.length || 0) + (v?.doors?.length || 0) + (v?.windows?.length || 0);
  if (v?.occluded) return { cls: "occluded", linesN, hasPhoto, occluded: true };
  const hasConfirmedRegion = (v?.regions || []).some((r) => r?.confirmed);
  if (!hasPhoto) return { cls: "", linesN, hasPhoto: false };
  if (v?.confirmed || linesN > 0 || hasConfirmedRegion) return { cls: "traced", linesN, hasPhoto: true };
  return { cls: "has-photo", linesN: 0, hasPhoto: true };
}

function buildingStatus(id) {
  let photoCount = 0;
  let tracedCount = 0, checkedCount = 0;
  for (const c of COMPASS) {
    const vs = viewState(id, c.dir);
    if (vs.hasPhoto) photoCount++;
    if (vs.linesN > 0) tracedCount++;
    if (vs.linesN && state.annotations.buildings[id].views[c.dir].registration?.status==="checked") checkedCount++;
  }
  if (checkedCount >= 4) return { status: "complete", photoCount, tracedCount };
  if (photoCount > 0 || tracedCount > 0) return { status: "partial", photoCount, tracedCount };
  return { status: "empty", photoCount: 0, tracedCount: 0 };
}

function persistLocal() {
  try {
    localStorage.setItem("unical_studio_annotations", JSON.stringify(state.annotations));
  } catch {
    toast("Memoria locale piena. Esporta le annotazioni prima di chiudere.", 6000);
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
  }).catch(() => null);
  if (!r?.ok) {
    toast("Annotazioni non salvate. Riprova con Salva.", 4500);
    return false;
  }
  if (!silent) {
    const res = await r.json();
    toast(`Salvato · ${res.buildings} edifici · ${res.lines} elementi`);
  }
  return true;
}

function contribution() {
  return JSON.stringify(state.annotations,(key,value)=>key==="photo"?undefined:value,2);
}
function exportJson() {
  const blob = new Blob([contribution()], { type: "application/json" });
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
  els.btnGithubIssue.href = `https://github.com/terrawalk-labs/unical-walk/issues/new?title=${title}&body=${body}`;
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
    await navigator.clipboard.writeText(contribution());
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
  els.btnTriage?.classList.toggle("hidden", !state.localMode);
  els.fetchLabel.textContent = state.localMode ? "Scarica Dati Open" : "Scarica region.json";
  if (state.localMode) refreshTriageBadge();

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
  const qBuilding = params.get("building");
  const qLat = parseFloat(params.get("lat"));
  const qLon = parseFloat(params.get("lon"));
  if (qBuilding) {
    const target = state.mapData.buildings?.find(
      (b) => b.id === qBuilding || b.name.toLowerCase() === qBuilding.toLowerCase()
    );
    if (target) {
      state.view.cx = target.lon;
      state.view.cy = target.lat;
      state.view.scale = Math.max(state.view.scale, 260000);
      openDrawer(target);
    }
  } else if (Number.isFinite(qLat) && Number.isFinite(qLon)) {
    state.view.cx = qLon;
    state.view.cy = qLat;
    state.view.scale = Math.max(state.view.scale, 180000);
    drawMap();
  }
  if (els.searchInput.value) runSearch(els.searchInput.value);
}

// --- Built-in UniCal Department <-> Cubo lookup (merged with campus_map.json directory) ---
const BUILTIN_DEPTS = [
  { code: "DISPES", name: "Scienze Politiche e Sociali", aliases: ["politiche", "sociali", "sociologia"], cubi: ["0B", "1A", "1B", "11C", "11D"] },
  { code: "DESF", name: "Economia, Statistica e Finanza", aliases: ["economia", "statistica", "finanza"], cubi: ["0C", "1C", "1D", "3D"] },
  { code: "DISAG", name: "Scienze Aziendali e Giuridiche", aliases: ["giurisprudenza", "aziendale", "legge"], cubi: ["3A", "3B", "3C"] },
  { code: "DiBEST", name: "Biologia, Ecologia e Scienze della Terra", aliases: ["biologia", "ecologia", "geologia"], cubi: ["4A", "4B", "4C", "4D", "6B", "6C", "12B", "14B", "15A", "15B"] },
  { code: "CTC", name: "Chimica e Tecnologie Chimiche", aliases: ["chimica"], cubi: ["12C", "12D", "14C", "14D", "15C", "15D", "17C", "17D", "18D"] },
  { code: "DiCES", name: "Culture, Educazione e Società", aliases: ["educazione", "pedagogia", "dies"], cubi: ["18B", "20A", "20B"] },
  { code: "DISU", name: "Studi Umanistici", aliases: ["lettere", "filosofia", "umanistici", "storia", "lingue"], cubi: ["17B", "18C", "21B", "27B", "28A", "28B", "28C", "28D"] },
  { code: "Fisica", name: "Dipartimento di Fisica", aliases: ["fisica", "astrofisica"], cubi: ["30C", "30D", "31C", "31D", "33B", "33C"] },
  { code: "DeMaCS", name: "Matematica e Informatica", aliases: ["informatica", "matematica", "demacs"], cubi: ["30A", "30B", "31A", "31B"] },
  { code: "DINCI", name: "Ingegneria Civile", aliases: ["civile", "architettura"], cubi: ["37B", "38B", "38C", "38D", "38E", "39B", "41Z", "42B", "44B", "45B", "46B"] },
  { code: "DIMES", name: "Ingegneria Informatica, Elettronica e Sistemistica", aliases: ["elettronica", "ingegneria informatica", "automazione"], cubi: ["39C", "41B", "41C", "41D", "42C", "42D", "44Z"] },
  { code: "DIMEG", name: "Ingegneria Meccanica, Energetica e Gestionale", aliases: ["imeg", "meccanica", "gestionale", "energetica"], cubi: ["44C", "44D", "45C", "45D", "46C"] },
  { code: "DIAM", name: "Ingegneria dell'Ambiente", aliases: ["ambiente", "ambientale"], cubi: ["8C", "9C", "41A", "42A", "44A", "45A"] },
  { code: "DiFSA", name: "Farmacia e Scienze della Salute", aliases: ["farmacia", "nutrizione", "medicina", "polifunzionale"], cubi: ["Polifunzionale"] },
];

function normText(s) {
  return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

function getDeptForBuilding(b) {
  if (b?.department) return { code: b.department, name: b.dept_full || b.department };
  const dirs = state.mapData?.directory?.length ? state.mapData.directory : BUILTIN_DEPTS;
  const key = String(b?.name || "").trim().toUpperCase();
  const d = dirs.find((x) => (x.cubi || []).some((c) => String(c).toUpperCase() === key));
  return d ? { code: d.code, name: d.name } : null;
}

// --- Enhanced Search (buildings, departments, aliases, venues, roads, coordinates) ---
let searchHits = [];
let searchIdx = -1;

function selectSearchHit(item) {
  if (!item) return;
  if (state.tracerOpen) closeTracer();
  setMapMode("buildings");
  state.view.cx = item.lon;
  state.view.cy = item.lat;
  const targetEnt = item.entity || item.building;
  state.view.scale = Math.max(state.view.scale, targetEnt ? 240000 : 145000);
  els.searchResults.classList.add("hidden");
  els.searchInput.value = item.label;
  if (targetEnt) openDrawer(targetEnt);
  else drawMap();
}

function runSearch(query) {
  const qRaw = query.trim();
  const q = normText(qRaw);
  searchHits = [];
  searchIdx = -1;
  if (!q || !state.mapData) {
    els.searchResults.classList.add("hidden");
    return;
  }

  // Direct coordinate jump (e.g. "39.3632, 16.2264")
  const coordMatch = qRaw.match(/^\s*(-?\d{1,2}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*$/);
  if (coordMatch) {
    const lat = parseFloat(coordMatch[1]);
    const lon = parseFloat(coordMatch[2]);
    if (Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180) {
      searchHits.push({ kind: "Coord", label: `${lat.toFixed(6)}, ${lon.toFixed(6)}`, lat, lon, building: null, score: 100 });
    }
  }

  const tokens = q.split(/\s+/).filter(Boolean);
  const dirs = state.mapData.directory?.length ? state.mapData.directory : BUILTIN_DEPTS;
  const deptByCubo = new Map();
  for (const d of dirs) {
    for (const c of d.cubi || []) deptByCubo.set(String(c).toUpperCase(), d);
  }

  const scoreMatch = (primary, extra = "") => {
    const p = normText(primary);
    const hay = `${p} ${normText(extra)}`;
    if (!tokens.every((t) => hay.includes(t))) return 0;
    if (p === q) return 90;
    if (p.startsWith(q)) return 70;
    if (p.includes(q)) return 50;
    return 30;
  };

  for (const b of state.mapData.buildings || []) {
    const d = deptByCubo.get(String(b.name || "").trim().toUpperCase());
    const extra = `${b.id} ${b.department || d?.code || ""} ${b.dept_full || d?.name || ""} ${(d?.aliases || []).join(" ")}`;
    const sc = scoreMatch(b.name, extra);
    if (sc > 0) {
      searchHits.push({
        kind: d ? d.code : b.category === "cubo" ? "Cubo" : "Edificio",
        label: b.name,
        lat: b.lat,
        lon: b.lon,
        building: b,
        score: sc + (b.category === "cubo" ? 5 : 0),
      });
    }
  }

  for (const a of state.mapData.areas || []) {
    if (!a.id || (a.entity_type !== "parking" && a.entity_type !== "plaza")) continue;
    const kindLbl = a.entity_type === "plaza" ? "Piazza" : "Parcheggio";
    const sc = scoreMatch(a.name, `${kindLbl} ${a.id}`);
    if (sc > 0) {
      searchHits.push({ kind: kindLbl, label: a.name, lat: a.lat, lon: a.lon, entity: a, score: sc + 1 });
    }
  }

  for (const v of state.mapData.venues || []) {
    const sc = scoreMatch(v.name, `${v.kind || ""} ${v.building_name || ""}`);
    if (sc > 0) {
      searchHits.push({
        kind: v.kind,
        label: v.name,
        lat: v.lat,
        lon: v.lon,
        entity: v.traceable !== false ? v : null,
        building: null,
        score: sc + 2,
      });
    }
  }

  const seenRoads = new Set();
  for (const r of state.mapData.roads || []) {
    if (!r.name || seenRoads.has(r.name)) continue;
    const sc = scoreMatch(r.name, r.kind || "");
    if (sc > 0 && r.line?.length) {
      seenRoads.add(r.name);
      const mid = r.line[Math.floor(r.line.length / 2)];
      searchHits.push({ kind: r.kind === "footway" ? "Vialetto" : "Via", label: r.name, lat: mid[1], lon: mid[0], building: null, score: sc - 5 });
    }
  }

  searchHits.sort((a, b) => b.score - a.score || a.label.localeCompare(b.label, "it"));
  searchHits = searchHits.slice(0, 18);

  if (!searchHits.length) {
    els.searchResults.innerHTML = `<div class="sr-item"><span class="sr-kind">Nessun risultato</span></div>`;
  } else {
    els.searchResults.innerHTML = searchHits
      .map((h, i) => `<button class="sr-item" type="button" data-hi="${i}"><span>${h.label}</span><span class="sr-kind">${h.kind}</span></button>`)
      .join("");
    els.searchResults.querySelectorAll("[data-hi]").forEach((btn) => {
      btn.addEventListener("click", () => selectSearchHit(searchHits[Number(btn.dataset.hi)]));
    });
  }
  els.searchResults.classList.remove("hidden");
}

els.searchInput.addEventListener("input", () => runSearch(els.searchInput.value));
els.searchInput.addEventListener("keydown", (e) => {
  if (!searchHits.length || els.searchResults.classList.contains("hidden")) return;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    searchIdx = e.key === "ArrowDown"
      ? (searchIdx + 1) % searchHits.length
      : (searchIdx - 1 + searchHits.length) % searchHits.length;
    els.searchResults.querySelectorAll(".sr-item").forEach((el, i) => {
      el.classList.toggle("kbd-active", i === searchIdx);
    });
  } else if (e.key === "Enter") {
    e.preventDefault();
    selectSearchHit(searchHits[searchIdx >= 0 ? searchIdx : 0]);
  }
});
document.addEventListener("click", (e) => {
  if (!e.target.closest(".search-wrap")) els.searchResults.classList.add("hidden");
});

// --- Layer toggles ---
function syncLegendPill() {
  const el = document.querySelector("#legend-pill");
  if (!el) return;
  if (state.layers.lidar) {
    el.innerHTML = `<span><i class="swatch lidar-high"></i>Alta</span><span><i class="swatch lidar-step"></i>Multi</span><span><i class="swatch lidar-low"></i>Incerta</span><span><i class="swatch lidar-fix"></i>Corretto</span>`;
  } else {
    el.innerHTML = `<span><i class="swatch osm"></i>OSM</span><span><i class="swatch partial"></i>Foto</span><span><i class="swatch done"></i>Tracciato</span>`;
  }
}
document.querySelectorAll(".layer-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const k = btn.dataset.layer;
    state.layers[k] = !state.layers[k];
    btn.classList.toggle("active", state.layers[k]);
    if (k === "lidar") syncLegendPill();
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
  // 1. Clickable venues (bars, mensas, libraries, etc.) when visible and zoomed in enough
  if (state.layers.venues && state.view.scale > 66000) {
    const tol = 12 / state.view.scale;
    let bestV = null;
    let bestD = Infinity;
    for (const v of state.mapData?.venues || []) {
      if (v.traceable === false) continue;
      const d = Math.hypot((lon - v.lon) * COS_LAT, lat - v.lat);
      if (d <= tol && d < bestD) {
        bestD = d;
        bestV = v;
      }
    }
    if (bestV) return bestV;
  }

  // 2. Buildings (prefer smallest overlapping footprint)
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
  if (hit) return hit;

  // 3. Clickable parking lots & plazas
  if (state.layers.parking) {
    let bestP = null;
    let bestPArea = Infinity;
    for (const a of state.mapData?.areas || []) {
      if (!a.id || (a.entity_type !== "parking" && a.entity_type !== "plaza") || !a.ring || a.ring.length < 3) continue;
      if (pointInRing(lon, lat, a.ring)) {
        const area = a.area_m2 || 99999;
        if (area < bestPArea) {
          bestPArea = area;
          bestP = a;
        }
      }
    }
    if (bestP) return bestP;
  }
  return null;
}

function resetMapView() {
  const b = state.mapData?.bounds || [39.3527, 16.2185, 39.3695, 16.2333];
  state.view.cx = (b[1] + b[3]) * 0.5;
  state.view.cy = (b[0] + b[2]) * 0.5;
  const rect = els.mapCanvas.getBoundingClientRect();
  state.view.scale = 0.9 * Math.min(
    rect.height / Math.max(0.004, b[2] - b[0]),
    rect.width / (COS_LAT * Math.max(0.004, b[3] - b[1]))
  );
  drawMap();
}

let ortho=null;
document.querySelector("#orthophoto").onchange=async e=>{
  const file=e.target.files[0];
  const bounds=state.areaRect;
  if (!file || !bounds) return;
  e.target.value="";
  try {
    const img=await createImageBitmap(file);
    ortho?.img.close();
    ortho={img,...bounds};
    byId("ortho-panel").classList.remove("hidden");
    setMapMode("surface");
  } catch {toast("Ortofoto non leggibile");}
};
document.querySelector("#opacity").oninput=drawMap;
document.querySelector("#clear-ortho").onclick=()=>{
  ortho?.img.close(); ortho=null;
  byId("ortho-panel").classList.add("hidden");
  drawMap();
};
function updateCoveragePill() {
  if (!els.coveragePill || !state.mapData) return;
  const bldgs = state.mapData.buildings || [];
  let photos = 0;
  let traced = 0;
  let verifiedLevels = 0;
  for (const b of bldgs) {
    const st = buildingStatus(b.id);
    if (st.photoCount > 0) photos++;
    if (st.tracedCount > 0) traced++;
    if (state.annotations.buildings?.[b.id]?.levels_verified) verifiedLevels++;
  }
  const suffix = state.highlightMissing ? " · Filtro cubi da verificare ATTIVO" : "";
  els.coveragePill.textContent = `${bldgs.length} edifici · ${photos} foto · ${traced} tracciati · ${verifiedLevels} piani verificati${suffix}`;
  els.coveragePill.classList.toggle("active", Boolean(state.highlightMissing));
}
els.coveragePill?.addEventListener("click", () => {
  state.highlightMissing = !state.highlightMissing;
  updateCoveragePill();
  drawMap();
});

function syncLevelsBadge(rec) {
  if (!els.bLevelsBadge || !els.bLevelsVerified) return;
  const ok = Boolean(rec?.levels_verified);
  els.bLevelsVerified.checked = ok;
  els.bLevelsBadge.textContent = ok ? "Verificato" : "Stimato";
  els.bLevelsBadge.classList.toggle("verified", ok);
}

function drawMap() {
  if (!state.mapData || state.tracerOpen) return;
  updateCoveragePill();
  const { dpr, rw, rh } = syncCanvas(els.mapCanvas);
  const ctx = els.mapCanvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  ctx.fillStyle = "#0b0f14";
  ctx.fillRect(0, 0, rw, rh);

  if (ortho) {
    const [x,y]=llToPx(ortho.w,ortho.n,rw,rh);
    const [x1,y1]=llToPx(ortho.e,ortho.s,rw,rh);
    ctx.globalAlpha=Number(byId("opacity").value);
    ctx.drawImage(ortho.img,x,y,x1-x,y1-y);
    ctx.globalAlpha=1;
  }
  // 1. Real OSM areas (green, parking, plaza, water) — parking & plaza are clickable!
  for (const a of state.mapData.areas || []) {
    if (!a.ring?.length) continue;
    const isTraceArea = Boolean(a.id && (a.entity_type === "parking" || a.entity_type === "plaza"));
    if (isTraceArea && !state.layers.parking) continue;
    ctx.beginPath();
    a.ring.forEach(([lo, la], i) => {
      const [x, y] = llToPx(lo, la, rw, rh);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    if (a.kind === "green") {
      ctx.fillStyle = "rgba(38, 72, 52, 0.24)";
      ctx.fill();
    } else if (a.kind === "water") {
      ctx.fillStyle = "rgba(37, 99, 138, 0.36)";
      ctx.fill();
    } else if (isTraceArea) {
      const isSel = a.id === state.selectedId;
      const isHov = a.id === state.hoveredId;
      const st = buildingStatus(a.id).status;
      if (st === "complete") ctx.fillStyle = isHov ? "rgba(52,195,143,0.40)" : "rgba(52,195,143,0.24)";
      else if (st === "partial") ctx.fillStyle = isHov ? "rgba(230,169,60,0.36)" : "rgba(230,169,60,0.22)";
      else if (a.kind === "parking") ctx.fillStyle = isHov ? "rgba(56,189,248,0.28)" : "rgba(56,68,86,0.38)";
      else ctx.fillStyle = isHov ? "rgba(148,163,184,0.32)" : "rgba(100,116,139,0.22)";
      ctx.fill();
      ctx.strokeStyle = isSel ? "#ffffff" : isHov ? "#38bdf8" : "rgba(148,163,184,0.32)";
      ctx.lineWidth = isSel ? 2.2 : isHov ? 1.5 : 0.9;
      ctx.stroke();
      if (a.kind === "parking" && state.view.scale > 105000) {
        const [px, py] = llToPx(a.lon, a.lat, rw, rh);
        ctx.font = "700 10px Inter, system-ui, sans-serif";
        ctx.fillStyle = isSel ? "#fff" : "rgba(125,211,252,0.72)";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("P", px, py);
      }
    } else {
      ctx.fillStyle = "rgba(100, 116, 139, 0.20)";
      ctx.fill();
    }
  }

  if (state.layers.trees) {
    for (const [lo, la, mapped, source] of state.mapData.trees || []) {
      const [x,y] = llToPx(lo, la, rw, rh);
      if (x < 0 || y < 0 || x > rw || y > rh) continue;
      const r = Math.min(mapped ? 5.2 : 3.8, Math.max(mapped ? 2 : 1, state.view.scale * 0.000016));
      ctx.fillStyle = mapped ? "rgba(98, 206, 146, 0.56)" : source==="worldcover" ? "#57845488" : "#25513f77";
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI*2);
      ctx.fill();
    }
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
  const placedLabels = [];
  const labelHits = (box) => placedLabels.some((p) => !(box.x1 < p.x0 || box.x0 > p.x1 || box.y1 < p.y0 || box.y0 > p.y1));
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

    const rec = state.annotations.buildings?.[b.id];
    const hasOverride = Boolean(rec?.ignore_lidar || rec?.height_override_m != null);
    const lq = b.lidar?.quality || "low";
    if (state.layers.lidar) {
      if (hasOverride) {
        ctx.fillStyle = isHov ? "rgba(56,189,248,0.52)" : "rgba(56,189,248,0.34)";
        ctx.strokeStyle = isSel ? "#ffffff" : "rgba(56,189,248,0.92)";
      } else if (lq === "high") {
        ctx.fillStyle = isHov ? "rgba(52,195,143,0.48)" : "rgba(52,195,143,0.32)";
        ctx.strokeStyle = isSel ? "#ffffff" : "rgba(52,195,143,0.82)";
      } else if (lq === "stepped") {
        ctx.fillStyle = isHov ? "rgba(230,169,60,0.48)" : "rgba(230,169,60,0.30)";
        ctx.strokeStyle = isSel ? "#ffffff" : "rgba(230,169,60,0.82)";
      } else {
        ctx.fillStyle = isHov ? "rgba(226,85,99,0.50)" : "rgba(226,85,99,0.30)";
        ctx.strokeStyle = isSel ? "#ffffff" : "rgba(226,85,99,0.85)";
      }
    } else if (st === "complete") {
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
    const needsCheck = state.highlightMissing && b.category === "cubo" && !state.annotations.buildings?.[b.id]?.levels_verified;
    if (needsCheck && !isSel) {
      ctx.strokeStyle = "#e6a93c";
      ctx.lineWidth = 2.0;
      ctx.setLineDash([4, 3]);
    } else {
      ctx.lineWidth = isSel ? 2.4 : isHov ? 1.6 : 1;
      ctx.setLineDash([]);
    }
    ctx.stroke();
    ctx.setLineDash([]);

    if (state.view.scale > 95000 && (b.category === "cubo" || isSel || isHov)) {
      const [cx, cy] = llToPx(b.lon, b.lat, rw, rh);
      ctx.font = `${isSel ? "700" : "500"} 10px Inter, system-ui, sans-serif`;
      const tw = ctx.measureText(b.name).width;
      placedLabels.push({ x0: cx - tw * 0.5 - 3, y0: cy - 7, x1: cx + tw * 0.5 + 3, y1: cy + 7 });
      ctx.fillStyle = isSel ? "#fff" : "rgba(238,242,246,0.90)";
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
      const isSelV = v.id === state.selectedId;
      const isHovV = v.id === state.hoveredId;
      const vSt = buildingStatus(v.id).status;
      ctx.fillStyle = isSelV ? "#ffffff" : vSt === "complete" ? "#34c38f" : vSt === "partial" ? "#e6a93c" : isHovV ? "#38bdf8" : "rgba(238, 242, 246, 0.88)";
      ctx.strokeStyle = isSelV ? "#da5f49" : "#0b0f14";
      ctx.lineWidth = isSelV ? 2.2 : 1.4;
      ctx.beginPath();
      ctx.arc(x, y, isSelV || isHovV ? 5.2 : state.view.scale > 85000 ? 3.5 : 2.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      if (state.view.scale > 66000) {
        ctx.font = "500 10px Inter, system-ui, sans-serif";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        const shortName = v.name.length > 26 ? `${v.name.slice(0, 25)}…` : v.name;
        const tw = ctx.measureText(shortName).width;
        const box = { x0: x + 5, y0: y - 7, x1: x + 11 + tw, y1: y + 7 };
        if (!labelHits(box)) {
          placedLabels.push(box);
          ctx.fillStyle = "rgba(11, 15, 20, 0.82)";
          ctx.fillRect(box.x0, box.y0, tw + 6, 14);
          ctx.fillStyle = "rgba(226, 232, 240, 0.88)";
          ctx.fillText(shortName, x + 8, y + 0.5);
        }
      }
    }
  }

  drawSurfaces(ctx,rw,rh);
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
  const isFlatEnt = b.entity_type === "parking" || b.entity_type === "plaza";
  const isVenueEnt = b.entity_type === "venue";
  const dept = !isFlatEnt && !isVenueEnt ? getDeptForBuilding(b) : null;
  if (els.bDept) {
    if (isFlatEnt) {
      els.bDept.textContent = b.entity_type === "plaza" ? "Piazza" : "Parcheggio";
      els.bDept.classList.remove("hidden");
    } else if (isVenueEnt) {
      els.bDept.textContent = `Locale · ${b.kind || "POI"}`;
      els.bDept.classList.remove("hidden");
    } else {
      els.bDept.textContent = dept ? `${dept.code} · ${dept.name}` : "";
      els.bDept.classList.toggle("hidden", !dept);
    }
  }
  if (els.bHostBtn) {
    if (isVenueEnt && b.building_id) {
      els.bHostBtn.textContent = `Apri edificio ospite (${b.building_name || b.building_id})`;
      els.bHostBtn.classList.remove("hidden");
      els.bHostBtn.onclick = () => {
        const host = getEntity(b.building_id);
        if (host) openDrawer(host);
      };
    } else {
      els.bHostBtn.classList.add("hidden");
    }
  }
  if (els.bDetailsFields) {
    els.bDetailsFields.classList.toggle("hidden", isFlatEnt);
  }
  if (els.bShare3d) {
    const base3d = window.location.port === "5174" ? "http://127.0.0.1:5173/unical-walk/" : "./";
    els.bShare3d.href = `${base3d}?lat=${b.lat.toFixed(6)}&lon=${b.lon.toFixed(6)}&mode=orbit`;
  }
  if (els.bShareOsm) {
    els.bShareOsm.href = `https://www.openstreetmap.org/?mlat=${b.lat.toFixed(6)}&mlon=${b.lon.toFixed(6)}#map=18/${b.lat.toFixed(6)}/${b.lon.toFixed(6)}`;
  }
  if (els.bShareGmaps) {
    els.bShareGmaps.href = `https://www.google.com/maps/search/?api=1&query=${b.lat.toFixed(6)},${b.lon.toFixed(6)}`;
  }
  if (els.bShareCopy) {
    els.bShareCopy.onclick = () => {
      const shareUrl = new URL(window.location.href);
      shareUrl.search = "";
      shareUrl.searchParams.set("building", b.name);
      copyText(shareUrl.toString(), `Link di ${b.name} copiato`);
    };
  }
  const metrics = [
    {
      label: "Coordinate",
      value: `${b.lat.toFixed(6)}, ${b.lon.toFixed(6)}`,
      copy: `${b.lat.toFixed(6)}, ${b.lon.toFixed(6)}`,
      wide: true,
    },
  ];
  if (b.area_m2 != null) {
    const areaTxt = `${Math.round(b.area_m2)} m²`;
    metrics.push({ label: "Superficie", value: areaTxt, copy: areaTxt });
  }
  if (!b.extra_osm) {
    const dtmVal = b.lidar?.dtm_m ?? b.ground_asl_m;
    if (dtmVal != null) {
      const src = b.lidar?.dtm_m != null ? "LiDAR" : "DEM";
      metrics.push({
        label: "Suolo",
        tag: src,
        value: `${dtmVal} m s.l.m.`,
        copy: `${dtmVal}`,
      });
    }
    if (b.height_m != null) {
      const hTag = b.height_source === "lidar_mase" || b.height_source === "lidar_mase_stepped"
        ? "LiDAR"
        : b.height_source === "osm"
          ? "OSM"
          : b.height_source === "survey"
            ? "Verificata"
            : "Stimata";
      metrics.push({
        label: "Altezza",
        tag: hTag,
        value: `${b.height_m} m`,
        copy: `${b.height_m}`,
      });
    }
    const roofVal = b.lidar?.dsm_m != null
      ? b.lidar.dsm_m
      : (b.ground_asl_m != null && b.height_m != null ? Number((b.ground_asl_m + b.height_m).toFixed(1)) : null);
    if (roofVal != null) {
      const tag = b.lidar?.height_m != null ? `Δ ${b.lidar.height_m} m` : "";
      metrics.push({
        label: "Tetto",
        tag,
        value: `${roofVal} m s.l.m.`,
        copy: `${roofVal}`,
        wide: true,
      });
    }
  } else {
    metrics.push({ label: "Sagoma", value: "OSM senza volume", copy: b.id });
  }
  if (b.osm_levels) metrics.push({ label: "Piani OSM", value: String(b.osm_levels), copy: String(b.osm_levels) });
  if (b.osm_height) metrics.push({ label: "Altezza OSM", value: String(b.osm_height), copy: String(b.osm_height) });

  els.bCoords.innerHTML = metrics
    .map(
      (m) => `
      <button type="button" class="metric-chip${m.wide ? " span-2" : ""}" data-copy="${String(m.copy).replace(/"/g, "&quot;")}" data-label="${m.label}" title="Clicca per copiare ${m.label}">
        <span class="metric-top">
          <span class="metric-label">${m.label}${m.tag ? ` <em>${m.tag}</em>` : ""}</span>
          <span class="metric-ico">${COPY_ICON}</span>
        </span>
        <span class="metric-val">${m.value}</span>
      </button>
    `
    )
    .join("");
  els.bCoords.querySelectorAll(".metric-chip").forEach((chip) => {
    chip.addEventListener("click", async () => {
      const val = chip.dataset.copy;
      const label = chip.dataset.label;
      await copyText(val, `${label} copiato: ${val}`);
      chip.classList.add("copied");
      const ico = chip.querySelector(".metric-ico");
      if (ico) ico.innerHTML = CHECK_ICON;
      clearTimeout(chip._t);
      chip._t = setTimeout(() => {
        chip.classList.remove("copied");
        if (ico) ico.innerHTML = COPY_ICON;
      }, 1200);
    });
  });

  els.bLevels.value = rec.levels ?? "";
  els.bLevels.placeholder = b.levels ? `${b.levels} nel modello · da verificare` : "Da rilevare";
  syncLevelsBadge(rec);
  if (els.bArchetype) els.bArchetype.value = rec.archetype || "";
  if (els.bHeightOverride) {
    els.bHeightOverride.value = rec.height_override_m ?? "";
    els.bHeightOverride.placeholder = b.height_m != null ? `${b.height_m}` : "Auto";
  }
  if (els.bIgnoreLidar) els.bIgnoreLidar.checked = Boolean(rec.ignore_lidar);
  if (els.bLidarBadge) {
    const q = b.lidar?.quality;
    if (rec.ignore_lidar || rec.height_override_m != null) {
      els.bLidarBadge.textContent = "Corretto";
      els.bLidarBadge.className = "status-tag fix";
    } else if (q === "high") {
      els.bLidarBadge.textContent = "LiDAR alta";
      els.bLidarBadge.className = "status-tag verified";
    } else if (q === "stepped") {
      els.bLidarBadge.textContent = "LiDAR multi";
      els.bLidarBadge.className = "status-tag";
    } else if (q === "low") {
      els.bLidarBadge.textContent = "LiDAR incerta";
      els.bLidarBadge.className = "status-tag low";
    } else {
      els.bLidarBadge.className = "status-tag hidden";
    }
  }
  els.bNote.value = rec.notes || "";

  els.compassGrid.innerHTML = COMPASS.map((c) => {
    const pose = computePose(b, c.dir, c.heading, currentPoseOptions());
    const vs = viewState(b.id, c.dir);
    return `
      <div class="angle-cell ${vs.cls}" data-dir="${c.dir}" title="${pose.occluded_by ? `Inclinata a ${pose.tilt_deg}° per evitare ${pose.occluded_by}` : `${c.dir} · ${pose.tilt_deg}°`}">
        <div class="angle-top">
          <span class="angle-dir">${c.dir}</span>
          <span class="angle-dot"></span>
        </div>
        <div class="angle-bot">
          <span>${vs.occluded ? "Coperta" : vs.linesN > 0 ? `${vs.linesN}` : `${pose.tilt_deg}°`}</span>
          <a class="angle-ext" href="${pose.earth_url}" target="${EARTH_TAB_NAME}" title="Apri ${c.dir} in Google Earth" data-ext="1">${EXT_ICON}</a>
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
      openTracer(b, computePose(b, dir, meta.heading, currentPoseOptions()));
    });
  });

  const hasLocalPhotos = COMPASS.some(c => viewPhotoRel(b.id, c.dir));
  els.drawerFooter.classList.toggle("hidden", !hasLocalPhotos);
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
  if (rec.levels === null) rec.levels_verified = false;
  syncLevelsBadge(rec);
  persistLocal();
  updateCoveragePill();
});
els.bLevelsVerified?.addEventListener("change", () => {
  if (!state.selectedId) return;
  const rec = ensureBuildingRecord(state.selectedId);
  rec.levels_verified = Boolean(els.bLevelsVerified.checked);
  syncLevelsBadge(rec);
  persistLocal();
  updateCoveragePill();
  drawMap();
});
els.bArchetype?.addEventListener("change", () => {
  if (!state.selectedId) return;
  const rec = ensureBuildingRecord(state.selectedId);
  rec.archetype = els.bArchetype.value || null;
  persistLocal();
});
els.bHeightOverride?.addEventListener("input", () => {
  if (!state.selectedId) return;
  const rec = ensureBuildingRecord(state.selectedId);
  const v = parseFloat(els.bHeightOverride.value);
  rec.height_override_m = els.bHeightOverride.value === "" || !Number.isFinite(v) ? null : v;
  persistLocal();
  drawMap();
});
els.bIgnoreLidar?.addEventListener("change", () => {
  if (!state.selectedId) return;
  const rec = ensureBuildingRecord(state.selectedId);
  rec.ignore_lidar = Boolean(els.bIgnoreLidar.checked);
  persistLocal();
  drawMap();
});
els.bNote.addEventListener("input", () => {
  if (!state.selectedId) return;
  const rec = ensureBuildingRecord(state.selectedId);
  rec.notes = els.bNote.value;
  persistLocal();
});

function buildingPayload(b) {
  const origin = state.mapData?.origin || { lat: 39.3622, lon: 16.226 };
  const [east, south] = toWorld([b.lon, b.lat], origin);
  const rawAnn = state.annotations.buildings?.[b.id] || null;
  const ann = rawAnn && !state.localMode
    ? JSON.parse(JSON.stringify(rawAnn, (k, v) => (k === "photo" ? undefined : v)))
    : rawAnn;
  return {
    id: b.id,
    name: b.name,
    category: b.category,
    role: b.role || "",
    coordinates: {
      lat: b.lat,
      lon: b.lon,
      origin,
      local_enu_m: [Number(east.toFixed(2)), Number((-south).toFixed(2))],
    },
    elevation: {
      ground_asl_m: b.ground_asl_m ?? null,
      ground_local_m: b.ground_m ?? null,
      height_m: b.height_m ?? null,
      height_source: b.height_source || "estimated",
      top_asl_m: b.ground_asl_m != null && b.height_m != null ? Number((b.ground_asl_m + b.height_m).toFixed(1)) : null,
      levels_model: b.levels ?? null,
      osm_levels: b.osm_levels ?? null,
      osm_height: b.osm_height ?? null,
      lidar_mase: b.lidar ? {
        source: "MASE Geoportale Nazionale PST LiDAR 1x1m (CC BY 4.0)",
        dtm_asl_m: b.lidar.dtm_m ?? null,
        dsm_asl_m: b.lidar.dsm_m ?? null,
        height_m: b.lidar.height_m ?? null,
        dsm_iqr_m: b.lidar.iqr_m ?? null,
        quality: b.lidar.quality ?? null,
        roof_hint: b.lidar.roof ?? null,
      } : null,
    },
    geometry: {
      area_m2: b.area_m2 ?? null,
      radius_m: b.radius_m ?? null,
      ring_lonlat: b.ring || [],
      footprint_m: b.footprint_m || null,
    },
    orbital_views: COMPASS.map((c) => computePose(b, c.dir, c.heading, currentPoseOptions())),
    annotation: ann,
  };
}

async function copyText(text, okMsg) {
  try {
    await navigator.clipboard.writeText(text);
    toast(okMsg);
  } catch {
    toast("Copia negli appunti non disponibile");
  }
}

els.btnCopyBldgJson?.addEventListener("click", () => {
  const b = getBuilding(state.selectedId);
  if (!b) return;
  copyText(JSON.stringify(buildingPayload(b), null, 2), `JSON di ${b.name} copiato`);
});

els.btnDlBldgJson?.addEventListener("click", () => {
  const b = getBuilding(state.selectedId);
  if (!b) return;
  const safe = String(b.name || b.id).toLowerCase().replace(/[^a-z0-9_-]+/g, "_").replace(/^_|_$/g, "") || b.id;
  const blob = new Blob([JSON.stringify(buildingPayload(b), null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${safe}.json`;
  a.click();
  URL.revokeObjectURL(a.href);
  toast(`Scaricato ${safe}.json`);
});

function copyCursorCoordsJson() {
  if (!state.cursorLL || !state.mapData?.origin) return;
  const [x, z] = toWorld([state.cursorLL.lon, state.cursorLL.lat], state.mapData.origin);
  const payload = {
    lat: Number(state.cursorLL.lat.toFixed(6)),
    lon: Number(state.cursorLL.lon.toFixed(6)),
    origin: state.mapData.origin,
    local_enu_m: [Number(x.toFixed(2)), Number((-z).toFixed(2))],
  };
  copyText(JSON.stringify(payload, null, 2), "Coordinate JSON copiate");
}
els.cursorCoords?.addEventListener("click", copyCursorCoordsJson);

document.querySelector("#open-tracer-btn").onclick = () => {
  const b = getBuilding(state.selectedId);
  if (!b) return;
  const next = COMPASS.find(c => !viewPhotoRel(b.id, c.dir) && !viewState(b.id, c.dir).linesN && !viewState(b.id, c.dir).occluded) || COMPASS[0];
  const pose = computePose(b, next.dir, next.heading, currentPoseOptions());
  openTracer(b, pose);
};
document.querySelector("#export-plan").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(plan(state.mapData.buildings, currentPoseOptions()))], {type:"application/json"}));
  a.download = "earth-views.json";
  a.click();
  URL.revokeObjectURL(a.href);
};

const removeButton = document.querySelector("#remove-view");
async function removePhotos(dir) {
  const id = state.selectedId;
  const b = getBuilding(id);
  const dirs = dir ? [dir] : COMPASS.map(c => c.dir);
  if (!confirm(`${b.name} · Rimuovere ${dir ? "la foto " + dir : "tutte le foto"}? Linee e porte saranno conservate. Le foto Mapillary verranno solo scollegate.`)) return;
  try {
    if (state.localMode) {
      const qs = new URLSearchParams({id});
      if (dir) qs.set("dir", dir);
      const r = await fetch(`${state.apiBase}/api/building-media?${qs}`, {method:"DELETE"});
      if (!r.ok) throw Error("Rimozione fallita");
    }
    for (const d of dirs) {
      const v = ensureBuildingRecord(id).views[d];
      if (v?.photo?.startsWith("local:")) await localImage(v.photo, "remove");
      if (v) {
        archiveView(ensureBuildingRecord(id),d);
        delete v.photo;
        delete v.imageSize;
        delete v.pose;
        delete v.hiddenRegions;
        delete v.orbis;
        delete v.unposed;
        delete v.occluded;
        v.confirmed = false;
        delete v.regions;
      }
      if (state.localViews[id]) delete state.localViews[id][d];
    }
    refit(b, ensureBuildingRecord(id));
    persistLocal();
    if (state.localMode && !await saveToRepo(true)) return;
    if (id !== state.selectedId) return;
    if (!state.tracerOpen) openDrawer(b);
    else if (dir === state.tracerDir) openTracer(b, computePose(b, dir, state.tracerPose.heading_deg, currentPoseOptions()));
    toast("Foto rimosse");
  } catch (err) { toast(err.message); }
}
removeButton.onclick = () => removePhotos(state.tracerDir);
els.btnCleanup.onclick = () => removePhotos(null);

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

  if (!state.tracerOpen && !triage.open && e.target === els.mapCanvas && state.mapData?.origin) {
    const [lon, lat] = pxToLl(mx, my, rect.width, rect.height);
    state.cursorLL = { lon, lat };
    if (els.cursorCoords) {
      const [ex, ez] = toWorld([lon, lat], state.mapData.origin);
      const enuE = `${ex >= 0 ? "+" : ""}${ex.toFixed(1)}m`;
      const enuN = `${-ez >= 0 ? "+" : ""}${(-ez).toFixed(1)}m`;
      els.cursorCoords.textContent = `${lat.toFixed(6)}, ${lon.toFixed(6)} · E ${enuE}, N ${enuN}`;
      els.cursorCoords.classList.remove("hidden");
    }
  }

  if (!state.tracerOpen && !triage.open && state.mode === "buildings" && e.target === els.mapCanvas) {
    const [lon, lat] = pxToLl(mx, my, rect.width, rect.height);
    const hit = hitTestBuilding(lon, lat);
    const nextId = hit?.id || null;
    if (nextId !== state.hoveredId) {
      state.hoveredId = nextId;
      drawMap();
    }
    let road;
    if (!hit && state.view.scale>70000) {
      const tolerance=6/state.view.scale;
      road=state.mapData.roads.find(r=>r.line.some(([x,y],i)=>{
        if (!i) return false;
        const [a,b]=r.line[i-1];
        return pointSegDist(lon*COS_LAT,lat,a*COS_LAT,b,x*COS_LAT,y)<tolerance;
      }));
    }
    if (hit || road) {
      const st = hit && buildingStatus(hit.id);
      if (hit && state.layers.lidar) {
        const rec = state.annotations.buildings?.[hit.id];
        const lq = rec?.ignore_lidar || rec?.height_override_m != null
          ? "corretto manualmente"
          : hit.lidar?.quality === "high" ? "alta" : hit.lidar?.quality === "stepped" ? "multilivello" : "incerta";
        const dStr = hit.lidar?.height_m != null ? ` · Δ ${hit.lidar.height_m} m` : "";
        els.hoverTip.textContent = `${hit.name} · ${hit.height_m ?? "?"} m · LiDAR ${lq}${dStr}`;
      } else {
        els.hoverTip.textContent = hit ? `${hit.name} · ${st.tracedCount}/8` :
          `${road.name || road.id} · ${road.width} m (${road.width_source==="osm"?"OSM":"stima"}) · ${road.surface || "fondo ignoto"}`;
      }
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
    if (r && r.n - r.s > 0.00004 && r.e - r.w > 0.00004) {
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
  if (state.mode==="surface") {
    if (groundPoints.length>=128) return toast("Massimo 128 vertici");
    groundPoints.push([lon,lat]);
    drawMap();
    return;
  }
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
  byId("tool-surface").classList.toggle("active",next==="surface");
  byId("surface-panel").classList.toggle("hidden",next!=="surface");
  els.guideBar.classList.toggle("hidden", next==="surface" || localStorage.getItem("unical_guide_hidden")==="1");
  if (next==="surface") closeDrawer();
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
document.querySelector("#tool-surface").onclick=()=>setMapMode("surface");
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
  rec.views[state.tracerDir].pose ??= state.tracerPose;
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
      openTracer(b, computePose(b, d, meta.heading, currentPoseOptions()));
    });
  });
}

const byId = id => document.getElementById(id);
let corners = null;
const groundPoints = [];
const wall = byId("wall"), height = byId("wall-height");
const checkWall = byId("checked-wall");

const undoStack = [];
const undoBtn = document.querySelector("#tracer-undo");
const moreMenuEl = document.querySelector("#tracer-more-menu");

function syncUndoBtn() {
  if (undoBtn) undoBtn.disabled = undoStack.length === 0;
}

function pushUndo() {
  const v = state.annotations.buildings?.[state.selectedId]?.views?.[state.tracerDir];
  if (!v) return;
  undoStack.push(JSON.parse(JSON.stringify({
    lines: v.lines || [],
    doors: v.doors || [],
    windows: v.windows || [],
    regions: v.regions || [],
    hiddenRegions: v.hiddenRegions || [],
    confirmed: Boolean(v.confirmed),
    registration: v.registration || null,
  })));
  if (undoStack.length > 30) undoStack.shift();
  syncUndoBtn();
}

function performUndo() {
  if (!undoStack.length || !state.tracerOpen) return;
  const snap = undoStack.pop();
  const v = getActiveViewRec();
  if (!v) return;
  v.lines = snap.lines;
  v.doors = snap.doors;
  v.windows = snap.windows;
  v.regions = snap.regions;
  v.hiddenRegions = snap.hiddenRegions;
  v.confirmed = Boolean(snap.confirmed);
  if (snap.registration) v.registration = snap.registration;
  else delete v.registration;
  syncUndoBtn();
  refit(getBuilding(state.selectedId),ensureBuildingRecord(state.selectedId));
  persistLocal();
  alignmentStatus();
  const b = getBuilding(state.selectedId);
  if (b) {
    renderDirBar(b);
    showSide(b);
  }
  drawTracer();
  toast("Azione annullata");
}
undoBtn?.addEventListener("click", performUndo);

function closeTracerMenus() {
  moreMenuEl?.removeAttribute("open");
  byId("interior")?.removeAttribute("open");
}

document.addEventListener("click", (e) => {
  if (!e.target.closest("#tracer-more-menu")) moreMenuEl?.removeAttribute("open");
  if (!e.target.closest("#interior")) byId("interior")?.removeAttribute("open");
});

function syncConfirmBtn() {
  const btn = document.querySelector("#confirm-next");
  if (btn) {
    btn.classList.toggle("hidden", !state.tracerImg);
    btn.disabled = Boolean(state.annotations.buildings?.[state.selectedId]?.views?.[state.tracerDir]?.occluded);
  }
  byId("align-bar").classList.toggle("hidden", !state.tracerImg);
  for (const id of ["orbis-open","orbis-empty"]) byId(id).classList.toggle("hidden", !state.localMode);
  byId("tracer-save").classList.toggle("hidden", !state.localMode);
}

function syncWallRegFromRegion(b, vrec, r, generated = false) {
  if (!b || !vrec || !r || r.kind !== "wall" || r.side == null || !Array.isArray(r.pts) || r.pts.length !== 4) return;
  if (!rectify(r.pts)) return;
  // A different wall must not inherit features drawn on the registered plane.
  if (vrec.registration?.manual || (vrec.registration && vrec.registration.side !== r.side &&
      (vrec.lines?.length || vrec.doors?.length || vrec.windows?.length || vrec.registration.status === "checked"))) return;
  const effH = Number(byId("wall-height").value) || b.height_m || (b.levels || 3) * 3.6;
  vrec.registration = {
    generated,
    corners: r.pts.map(([x, y]) => [Number(x.toFixed(4)), Number(y.toFixed(4))]),
    side: r.side,
    height: effH,
    floor: Number(vrec.registration?.floor ?? byId("floor").value) || 0,
    inset: Number(vrec.registration?.inset ?? byId("inset").value) || 0,
    status: vrec.registration?.status || "draft",
  };
  if (byId("wall")) byId("wall").value = String(r.side);
  showSide(b);
}

function ensurePredictedRegions(b, vrec, img, forceReset = false) {
  if (!b || !vrec || !img) return;
  vrec.imageSize = [img.naturalWidth,img.naturalHeight];
  vrec.pose ??= state.tracerPose;
  if (forceReset) vrec.hiddenRegions = [];
  refreshRegions(b, vrec, state.tracerDir, ensureBuildingRecord(b.id).model3d);
  if (!vrec.registration?.corners) {
    const firstWall = vrec.regions?.find(r => r.kind === "wall" && rectify(r.pts));
    if (firstWall) syncWallRegFromRegion(b, vrec, firstWall, true);
  }
}

byId("tracer-save").onclick = () => saveToRepo(false);
byId("refine-image").onclick = () => {
  const v = getActiveViewRec();
  if (!state.tracerImg || !v || v.occluded) return;
  const snap = cornerFinder(state.tracerImg);
  const changes = [];
  try {
    for (const r of v.regions || []) {
      if (state.selectedRegionId && r.id!==state.selectedRegionId) continue;
      const pts = r.pts.map((p,i)=>r.confirmed && (!r.measured || r.measured.includes(i)) ? p : snap(p));
      if (pts.some((p,i)=>p!==r.pts[i]) && (pts.length!==4 || rectify(pts))) changes.push([r,pts]);
    }
  } catch { return toast("Impossibile leggere i pixel di questa immagine"); }
  if (!changes.length) return toast("Nessun nuovo angolo netto vicino alle proposte");
  pushUndo();
  for (const [region,pts] of changes) region.pts=pts;
  closeTracerMenus();
  persistLocal();
  drawTracer();
  toast("Controlla i punti proposti prima di verificarli. Ctrl+Z per annullare.");
};

byId("verify-region").onclick = () => {
  const view = getActiveViewRec();
  const region = view?.regions?.find(r => r.id === state.selectedRegionId);
  if (!region) return toast("Seleziona prima un’area");
  pushUndo();
  markMeasured(region);
  view.confirmed = false;
  refit(getBuilding(state.selectedId),ensureBuildingRecord(state.selectedId));
  closeTracerMenus();
  changedTrace(view);
  drawTracer();
  toast("Angoli verificati. Conferma la vista per aggiornare le altre foto.");
};

byId("transfer-areas").onclick = () => {
  const record = ensureBuildingRecord(state.selectedId);
  const copies = transferAreas(record.views,state.tracerDir);
  if (!copies.length) return toast("Nessuna nuova area. Allinea lo stesso muro nelle due foto e conferma la prima.");
  pushUndo();
  const view = getActiveViewRec();
  (view.regions ??= []).push(...copies);
  closeTracerMenus();
  persistLocal();
  alignmentStatus();
  drawTracer();
  toast(copies.length+" aree proposte. Verifica gli angoli prima di usarle.");
};

byId("frame-pose").onchange = async e => {
  const input = e.target, file = input.files[0];
  const view = getActiveViewRec(), img = state.tracerImg, b = getBuilding(state.selectedId);
  input.value = "";
  if (!file || !img || !view) return toast("Carica prima il fotogramma");
  try {
    if (file.size > 16384) throw Error("File di posa troppo grande");
    const frame = readFrame(JSON.parse(await file.text()),b,[img.naturalWidth,img.naturalHeight]);
    if (view.orbis && frame.pts_us !== view.orbis.pts_us) throw Error("Il PTS non corrisponde al frame OrbisCam");
    if (state.tracerImg !== img || !state.tracerOpen) return;
    const record = ensureBuildingRecord(b.id);
    archiveView(record,state.tracerDir);
    undoStack.length = 0;
    syncUndoBtn();
    for (const r of view.regions || []) {
      if (!r.videoOutline || r.confirmed) continue;
      Object.assign(r,{id:r.videoOutline,kind:"custom"});
      delete r.side;
      delete r.videoOutline;
    }
    view.pose = {frame,dir:state.tracerDir};
    view.unposed = false;
    view.confirmed = false;
    refit(b,record);
    ensurePredictedRegions(b,view,img);
    matchVideoWalls(view);
    closeTracerMenus();
    persistLocal();
    alignmentStatus();
    drawTracer();
    toast("Posa collegata a " + frame.frame_id);
  } catch (error) { toast(error.message); }
};

function alignmentStatus() {
  const b = getBuilding(state.selectedId);
  const v = state.annotations.buildings?.[b?.id]?.views?.[state.tracerDir];
  const result = v && projectView(b,v);
  const regBtn = byId("register");
  const fit = state.annotations.buildings?.[b?.id]?.fit;
  const summary = v?.occluded ? "Vista esclusa" : v?.unposed ? "Foto senza posa · allinea il muro o importa la posa" :
    fit?.views ? fit.views+" viste · "+fit.observations+" misure · "+fit.corners+" angoli 3D" : "Trascina un angolo e conferma la vista";
  byId("fit-info").textContent = summary;
  byId("fit-info").title = fit?.rmse != null ? "Errore RMS del modello di base in coordinate normalizzate: "+fit.rmse : summary;
  const regCount = (v?.regions || []).length;
  const confCount = (v?.regions || []).filter((r) => r.confirmed).length;
  byId("alignment").textContent = corners ?
    "Clic " + (corners.length+1) + "/4 · " + ["basso-sx","basso-dx","alto-dx","alto-sx"][corners.length] :
    result?.features.length ? result.features.length + " elementi 3D" + (result.rejected ? " · " + result.rejected + " fuori" : "") :
    regCount ? `${confCount}/${regCount} aree con misure` :
    "";
  regBtn.classList.toggle("pulse-cta", !result && !corners && !regCount && Boolean(state.tracerImg));
  checkWall.disabled = !result || !!corners || !!result.rejected;
  checkWall.checked = v?.registration?.status === "checked";
  regBtn.textContent = corners ? "Annulla" : "Calibra muro manuale";
}

function showSide(b) {
  const edges = sides(b);
  const svg = byId("footprint");
  svg.replaceChildren();
  if (!edges.length) return;
  const xs=b.footprint_m.map(p=>p[0]), ys=b.footprint_m.map(p=>p[1]);
  const x0=Math.min(...xs), y0=Math.max(...ys);
  const scale=Math.min(82/(Math.max(...xs)-x0),52/(y0-Math.min(...ys)));
  for (const edge of edges) {
    const line=document.createElementNS(svg.namespaceURI,"line");
    const active = Number(wall.value) === edge.index;
    const x=7+(edge.x-x0)*scale, y=6+(y0-edge.y)*scale;
    for (const [k,v] of Object.entries({x1:x,y1:y,x2:x+edge.dx*edge.width*scale,y2:y-edge.dy*edge.width*scale,
      stroke:active?"#ffbb57":"#9dabbc","stroke-width":active?5:3})) line.setAttribute(k,v);
    line.style.cursor="pointer";
    line.onclick=()=>{wall.value=edge.index; wall.onchange();};
    svg.append(line);
  }
}

function resetAlignment(b,pose) {
  corners = null;
  const v=state.annotations.buildings[b.id]?.views?.[pose.dir];
  const reg=v?.registration;
  const options=sides(b);
  wall.replaceChildren(...options.map(s=>new Option("Lato "+(s.index+1)+" · "+s.width.toFixed(1)+" m",s.index)));
  wall.value=reg?.side ?? suggestedSide(b,pose.heading_deg)?.index;
  byId("floor").value=reg?.floor??0;
  byId("inset").value=reg?.inset??0;
  height.value=reg?.height ?? b.height_m ?? "";
  byId("register").disabled=!options.length;
  showSide(b);
  alignmentStatus();
}

function updateRegistration() {
  const v=getActiveViewRec();
  if (v.registration) {
    Object.assign(v.registration,{generated:false,side:Number(wall.value),height:Number(height.value),floor:Number(byId("floor").value),inset:Number(byId("inset").value),status:"draft"});
    persistLocal();
  }
  showSide(getBuilding(state.selectedId));
  alignmentStatus();
}
wall.onchange=height.onchange=byId("floor").onchange=byId("inset").onchange=updateRegistration;
checkWall.onchange=()=>{
  const reg=getActiveViewRec().registration;
  if (reg) reg.status=checkWall.checked?"checked":"draft";
  persistLocal();
};
byId("register").onclick=()=>{
  if (!state.tracerImg) return toast("Carica prima una foto");
  if (!height.checkValidity() || !Number(height.value)) return toast("Controlla l’altezza");
  corners=corners?null:[];
  state.lineStart=state.doorStart=null;
  alignmentStatus();
  drawTracer();
};
function markCorner(point) {
  corners.push(point);
  if (corners.length===4) {
    if (rectify(corners)) {
      getActiveViewRec().registration={manual:true,corners,side:Number(wall.value),height:Number(height.value),floor:Number(byId("floor").value),inset:Number(byId("inset").value),status:"draft"};
      persistLocal();
    } else toast("Angoli non validi. Riparti dalla base sinistra.");
    corners=null;
  }
  alignmentStatus();
  drawTracer();
}
function changedTrace(v) {
  if (v.registration) v.registration.status="draft";
  persistLocal();
  alignmentStatus();
}

function drawSurfaces(ctx,rw,rh) {
  for (const patch of [...(state.annotations.surfaces || []),{points:groundPoints,kind:byId("material").value,label:byId("surface-label")?.value || ""}]) {
    const color=surfaceColors[patch.kind];
    if (!color || !patch.points.length) continue;
    ctx.beginPath();
    let sx = 0, sy = 0;
    for (const p of patch.points) {
      const [px, py] = llToPx(...p, rw, rh);
      ctx.lineTo(px, py);
      sx += px; sy += py;
    }
    ctx.closePath();
    ctx.fillStyle=color+"99";
    ctx.fill();
    ctx.lineWidth=2;
    ctx.strokeStyle=patch.status==="checked"?"#4be4bd":"#ffc06c";
    ctx.stroke();
    if (patch.label && patch.points.length >= 3 && state.view.scale > 55000) {
      const cx = sx / patch.points.length, cy = sy / patch.points.length;
      ctx.font = "600 10px Inter, system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      const tag = patch.height_m > 0 ? `${patch.label} (${patch.height_m} m)` : patch.label;
      const tw = ctx.measureText(tag).width;
      ctx.fillStyle = "rgba(11, 15, 20, 0.80)";
      ctx.fillRect(cx - tw * 0.5 - 4, cy - 7, tw + 8, 14);
      ctx.fillStyle = "#eef2f6";
      ctx.fillText(tag, cx, cy + 0.5);
    }
  }
  ctx.fillStyle="#fff";
  for (const p of groundPoints) {
    const [x,y]=llToPx(...p,rw,rh);
    ctx.fillRect(x-3,y-3,6,6);
  }
  byId("point-count").textContent=groundPoints.length+" vertici · "+(state.annotations.surfaces?.length||0)+" forme";
}
byId("undo-point").onclick=()=>{groundPoints.pop(); drawMap();};
const defaultSurfaceHeight = { sidewalk: 0.15, asphalt: 0, parking: 0, paving: 0, grass: 0, walkway: 3.0, structure: 3.0 };
byId("material").onchange=()=>{
  const hEl = byId("surface-height");
  if (hEl) hEl.value = String(defaultSurfaceHeight[byId("material").value] ?? 0);
  drawMap();
};
byId("finish-ground").onclick=()=>{
  if (groundPoints.length<3) return toast("Indica almeno tre vertici");
  const ring=groundPoints.map(p=>toWorld(p,state.mapData.origin));
  const cross=([x,y],[a,b],[c,d])=>(a-x)*(d-y)-(b-y)*(c-x);
  const next=i=>ring[(i+1)%ring.length];
  let area=0;
  for (const [i,a] of ring.entries()) {
    const b=next(i);
    area+=cross([0,0],a,b);
    for (let j=i+1;j<ring.length;j++) {
      const c=ring[j],d=next(j);
      if (cross(a,b,c)*cross(a,b,d)<0 && cross(c,d,a)*cross(c,d,b)<0) return toast("Il contorno si incrocia");
    }
  }
  if (Math.abs(area)<.5 || Math.abs(area)>80000) return toast("Area non valida. Disegna zone da 0,25 a 40.000 m²");
  const label = byId("surface-label")?.value.trim() || "";
  const heightM = Math.max(0, Math.min(40, parseFloat(byId("surface-height")?.value) || 0));
  (state.annotations.surfaces??=[]).push({
    kind:byId("material").value,
    label: label || undefined,
    height_m: heightM || 0,
    points:groundPoints.splice(0),
    status:byId("checked-ground").checked?"checked":"draft",
    source:"manual"
  });
  byId("checked-ground").checked=false;
  if (byId("surface-label")) byId("surface-label").value = "";
  persistLocal(); drawMap();
};
byId("delete-ground").onclick=()=>{
  if (state.annotations.surfaces?.length && confirm("Rimuovere l’ultima superficie?")) {
    state.annotations.surfaces.pop(); persistLocal(); drawMap();
  }
};
for (const button of document.querySelectorAll(".open-model")) button.onclick=()=>{
  const target=new URL(location.port==="5174"?"/unical-walk/index.html":"./index.html",location.href);
  const id=state.tracerOpen?state.selectedId:"ground";
  const v=state.annotations.buildings?.[id]?.views?.[state.tracerDir];
  if (id!=="ground" && !projectView(getBuilding(id),v||{})?.features.length)
    return toast("Allinea il muro e traccia almeno un elemento valido");
  if (id==="ground" && !state.annotations.surfaces?.length) return toast("Chiudi prima il poligono");
  target.searchParams.set("preview",id);
  if (id!=="ground") target.searchParams.set("dir",state.tracerDir);
  try { localStorage.setItem("unical_preview",JSON.stringify(state.annotations)); }
  catch { return toast("Spazio browser insufficiente"); }
  window.open(target,"_blank","noopener");
};

const galleryEl = document.querySelector("#tracer-gallery");
const galleryBtn = document.querySelector("#tracer-gallery-btn");
const galleryLabel = document.querySelector("#tracer-gallery-label");
let galleryOpen = false;

function updateGalleryLabel(b) {
  if (!galleryLabel || !b) return;
  const n = COMPASS.filter((c) => viewPhotoRel(b.id, c.dir)).length;
  galleryLabel.textContent = `Galleria (${n}/8)`;
}

async function renderGallery(b) {
  if (!galleryEl || !b) return;
  updateGalleryLabel(b);
  galleryEl.innerHTML = COMPASS.map((c) => {
    const vs = viewState(b.id, c.dir);
    const badgeCls = vs.linesN > 0 ? "done" : vs.hasPhoto ? "photo" : "";
    const badgeTxt = vs.linesN > 0 ? `${vs.linesN} el.` : vs.hasPhoto ? "Pronta" : "Vuota";
    return `
      <button type="button" class="gallery-card${c.dir === state.tracerDir ? " active" : ""}" data-gdir="${c.dir}">
        <div class="gallery-thumb" data-gthumb="${c.dir}">${vs.hasPhoto ? "Caricamento…" : "Da acquisire"}</div>
        <div class="gallery-meta">
          <strong>${c.dir} · ${c.heading}°</strong>
          <span class="gallery-badge ${badgeCls}">${badgeTxt}</span>
        </div>
      </button>
    `;
  }).join("");
  galleryEl.querySelectorAll("[data-gdir]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const dir = btn.dataset.gdir;
      const meta = COMPASS.find((c) => c.dir === dir);
      setGalleryOpen(false);
      openTracer(b, computePose(b, dir, meta.heading, currentPoseOptions()));
    });
  });
  for (const c of COMPASS) {
    const rel = viewPhotoRel(b.id, c.dir);
    if (!rel) continue;
    const holder = galleryEl.querySelector(`[data-gthumb="${c.dir}"]`);
    if (!holder) continue;
    try {
      const src = rel.startsWith("local:") ? await asUrl(await localImage(rel)) : `${state.apiBase}/api/photo/${encodeURIComponent(rel)}?t=${Date.now()}`;
      if (!galleryOpen || state.selectedId !== b.id) return;
      const img = document.createElement("img");
      img.src = src;
      img.alt = `${b.name} ${c.dir}`;
      holder.replaceChildren(img);
    } catch {
      holder.textContent = "Errore foto";
    }
  }
}

function setGalleryOpen(next) {
  galleryOpen = Boolean(next);
  galleryEl?.classList.toggle("hidden", !galleryOpen);
  galleryBtn?.classList.toggle("active", galleryOpen);
  if (galleryOpen) {
    const b = getBuilding(state.selectedId);
    if (b) renderGallery(b);
  }
}
galleryBtn?.addEventListener("click", () => setGalleryOpen(!galleryOpen));

function openTracer(b, pose) {
  state.tracerOpen = true;
  state.tracerDir = pose.dir;
  const savedPose = state.annotations.buildings?.[b.id]?.views?.[pose.dir]?.pose;
  state.tracerPose = {
    dir:pose.dir, lat: pose.lat, lon: pose.lon, alt_m: pose.alt_m,
    dist_m: pose.dist_m, heading_deg: pose.heading_deg, tilt_deg: pose.tilt_deg,
    ...(savedPose?.actual ? { actual: savedPose.actual } : pose.actual ? { actual: pose.actual } : {}),
  };
  state.tracerImg = null;
  dragHandle = null;
  state.lineStart = null;
  state.doorStart = null;
  state.selectedRegionId = null;
  state.polyDraft = [];
  undoStack.length = 0;
  syncUndoBtn();
  syncConfirmBtn();
  closeTracerMenus();

  resetAlignment(b,pose);
  const occBtn = document.querySelector("#toggle-occluded");
  const isOcc = Boolean(state.annotations.buildings?.[b.id]?.views?.[pose.dir]?.occluded);
  if (occBtn) occBtn.querySelector("span").textContent = isOcc ? "Segna vista come visibile" : "Segna vista coperta / Salta";
  els.tracerTitle.textContent = `${b.name}`;
  const occNote = pose.occluded_by ? ` · inclinata per evitare ${pose.occluded_by}` : "";
  els.tracerTitle.title = `${pose.dir} · H ${pose.heading_deg}° · T ${pose.tilt_deg}° · ${pose.dist_m}m${occNote}`;
  if (els.tracerPose) els.tracerPose.textContent = `${pose.dir} · H ${pose.heading_deg}° · T ${pose.tilt_deg}° · ${pose.dist_m}m`;
  els.tracerEarth.href = pose.earth_url;
  els.tracerEmptyEarth.href = pose.earth_url;
  els.tracerEmpty.classList.remove("hidden");
  els.tracerView.classList.remove("hidden");
  renderDirBar(b);
  updateGalleryLabel(b);

  const rel = viewPhotoRel(b.id, pose.dir);
  removeButton.classList.toggle("hidden", !rel);
  drawTracer();
  if (rel) loadTracerImg(b.id, pose.dir, rel);
}

function closeTracer() {
  batchCancel = true;
  setGalleryOpen(false);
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

function current(id, dir) {
  return state.tracerOpen && state.selectedId === id && state.tracerDir === dir;
}

async function loadTracerImg(id, dir, rel) {
  try {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.src = rel.startsWith("local:") ? await asUrl(await localImage(rel)) :
      `${state.apiBase}/api/photo/${encodeURIComponent(rel)}?t=${Date.now()}`;
    await img.decode();
    if (!current(id,dir) || viewPhotoRel(id,dir) !== rel) return;
    state.tracerImg = img;
    els.tracerEmpty.classList.add("hidden");
    const b = getBuilding(id);
    const vrec = getActiveViewRec();
    if (b && vrec) ensurePredictedRegions(b, vrec, img, false);
    syncConfirmBtn();
    alignmentStatus();
    drawTracer();
  } catch { if (current(id,dir)) toast("Immagine non disponibile"); }
}

const confirmNextBtn = document.querySelector("#confirm-next");
const resetPredictionsBtn = document.querySelector("#reset-predictions");

resetPredictionsBtn?.addEventListener("click", () => {
  const b = getBuilding(state.selectedId);
  const vrec = getActiveViewRec();
  if (!b || !vrec || !state.tracerImg) return;
  pushUndo();
  ensurePredictedRegions(b, vrec, state.tracerImg, true);
  closeTracerMenus();
  changedTrace(vrec);
  renderDirBar(b);
  drawTracer();
  toast("Predizioni 3D ricalcolate");
});

confirmNextBtn?.addEventListener("click", async () => {
  const b = getBuilding(state.selectedId);
  const vrec = getActiveViewRec();
  if (!b || !vrec || !state.tracerImg) return;
  const rec = ensureBuildingRecord(b.id);
  if (vrec.occluded) return;
  const confirmedDir = state.tracerDir;
  vrec.confirmed = true;
  vrec.reviewedAt = new Date().toISOString();
  const fit = refit(b, rec);
  persistLocal();
  if (state.localMode && !await saveToRepo(true)) return;
  if (!current(b.id,confirmedDir)) return;
  renderDirBar(b);

  const curIdx = COMPASS.findIndex((c) => c.dir === state.tracerDir);
  let nextMeta = null;
  let best = -Infinity;
  for (let step = 1; step <= COMPASS.length; step++) {
    const cand = COMPASS[(curIdx + step) % COMPASS.length];
    if (viewPhotoRel(b.id, cand.dir) && !rec.views[cand.dir]?.confirmed && !rec.views[cand.dir]?.occluded) {
      // Prefer a new baseline, then clockwise order. Opposite views share fewer walls.
      const separation = Math.min(step,8-step);
      const score = fit.viewCount ? -Math.abs(separation-2) : -step;
      if (score > best) { best = score; nextMeta = cand; }
    }
  }
  const result = fit.viewCount ? `${fit.viewCount} viste · ${rec.fit.corners} angoli triangolati` : "nessun angolo misurato";
  if (nextMeta) {
    toast(`✓ ${state.tracerDir} confermata · ${result}`);
    openTracer(b, computePose(b, nextMeta.dir, nextMeta.heading, currentPoseOptions()));
  } else {
    toast(`Viste disponibili completate · ${result}`);
    setGalleryOpen(true);
  }
});

let acquiring = false;
let batchRunning = false;
let batchCancel = false;
let batchAbortController = null;
const captureStatusEl = document.querySelector("#capture-status");
const disconnectCaptureBtn = document.querySelector("#disconnect-capture");
const captureTabLabel = document.querySelector("#capture-tab-label");
const captureTabBtn = document.querySelector("#capture-tab");
const captureAllBtn = document.querySelector("#capture-all");
const captureAllLabel = document.querySelector("#capture-all-label");
const tracerEmptyCaptureBtn = document.querySelector("#tracer-empty-capture");
const tracerEmptyCaptureAllBtn = document.querySelector("#tracer-empty-capture-all");

onCaptureStateChange((active) => {
  captureStatusEl?.classList.toggle("hidden", !active);
  if (!active && batchRunning) batchCancel = true;
});
disconnectCaptureBtn?.addEventListener("click", () => {
  batchCancel = true;
  stopCaptureSession();
  toast("Condivisione scheda terminata");
});

byId("orbis-empty").onclick = byId("orbis-open").onclick = () => {
  closeTracerMenus();
  const id = state.selectedId, from = state.tracerDir;
  const b = getBuilding(id), record = ensureBuildingRecord(id);
  const v = record.views[from];
  const area = !v?.occluded && (v?.regions?.find(r=>r.id===state.selectedRegionId) ||
    (v?.regions?.length===1 ? v.regions[0] : null));
  const free = dir => {
    const view = record.views[dir];
    return !viewPhotoRel(id,dir) && !view?.confirmed && !view?.registration &&
      !view?.regions?.length && !view?.lines?.length && !view?.doors?.length && !view?.windows?.length;
  };
  const dirs = [from,...COMPASS.map(c=>c.dir).filter(d=>d!==from)].filter(free);
  openOrbis({api:state.apiBase,dirs,source:v?.orbis,area,
    async save(dir,session,frame,seed) {
      if (!current(id,from) || !free(dir)) throw Error("La vista è cambiata. Riapri Video OrbisCam.");
      if (Object.values(record.views).some(other=>other?.orbis?.session===session && other.orbis.pts_us===frame.pts_us))
        throw Error("Questo fotogramma è già presente.");
      const pose = computePose(b,dir,COMPASS.find(c=>c.dir===dir).heading,currentPoseOptions());
      const blob = await (await fetch(frame.image)).blob();
      const orbis = {session,index:frame.index,pts_us:frame.pts_us,lens:frame.lens,height:frame.height,absolute:frame.absolute,
        ...(seed ? {from,seed:seed.id,sourcePts:v.orbis.pts_us,support:frame.support} : {})};
      const regions = frame.polygons.map((pts,i)=>({
        id:"video_"+session+"_"+frame.index+"_"+i, kind:"custom",pts,
        label:seed?.label || "Contorno "+(i+1), predicted:true,confirmed:false,
        ...(seed ? {originId:seed.originId || seed.id, sourceDir:from} : {})
      }));
      const extra={orbis,regions};
      if (frame.pose) {
        const imageSize=[frame.lens.width,frame.lens.height];
        const calibrated=readFrame({...frame.pose,building_id:id},b,imageSize);
        Object.assign(extra,{imageSize,unposed:false,pose:{dir,frame:calibrated}});
        refreshRegions(b,extra,dir,record.model3d);
        matchVideoWalls(extra);
      }
      await saveCapturedBlob(id,dir,pose,blob,"orbis",extra);
      openTracer(b,pose);
      await saveToRepo(true);
    }
  });
};

async function saveCapturedBlob(id, dir, pose, file, source, extra = {}) {
  const url = await asUrl(file);
  let path = `local:${id}_${dir}`;
  if (state.localMode) {
    const r = await fetch(`${state.apiBase}/api/upload-building-view`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ building_id: id, dir, ...pose, only_empty:source==="orbis", data_url: url }),
    });
    if (!r.ok) throw Error("Caricamento non riuscito");
    path = (await r.json()).path;
    (state.localViews[id] ??= {})[dir] = path;
  } else {
    await localImage(path, "put", file);
  }
  const record = ensureBuildingRecord(id);
  archiveView(record,dir);
  const planned = {...pose,dir};
  delete planned.actual;
  delete planned.frame;
  record.views[dir] = {photo:path,source,pose:planned,unposed:source==="file" || source==="orbis",lines:[],doors:[],windows:[],...extra};
  refit(getBuilding(id),record);
  persistLocal();
}

async function captureViaLocalBrowser(b, targets, delayMs, onLabel) {
  batchAbortController = new AbortController();
  let captured = 0;
  const poseOpts = currentPoseOptions();
  const viewsPayload = targets.map((c) => {
    const pose = computePose(b, c.dir, c.heading, poseOpts);
    return {
      dir: c.dir,
      heading_deg: pose.heading_deg,
      tilt_deg: pose.tilt_deg,
      earth_url: pose.earth_url,
    };
  });

  const res = await fetch(`${state.apiBase}/api/capture-earth-views`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      building_id: b.id,
      delay_ms: delayMs,
      views: viewsPayload,
    }),
    signal: batchAbortController.signal,
  });

  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.error) msg = data.error;
    } catch { /* ignore */ }
    throw Error(msg);
  }
  if (!res.body) throw Error("Risposta di streaming non disponibile");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let nl;
    while ((nl = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, nl).trim();
      buffer = buffer.slice(nl + 1);
      if (!line) continue;
      let ev;
      try { ev = JSON.parse(line); } catch { continue; }

      if (ev.event === "progress") {
        onLabel?.(`Stop (${ev.index}/${ev.total} · ${ev.dir})`);
      } else if (ev.event === "captured" && ev.path) {
        (state.localViews[b.id] ??= {})[ev.dir] = ev.path;
        const t = targets.find((x) => x.dir === ev.dir);
        const basePose = t ? computePose(b, t.dir, t.heading, poseOpts) : computePose(b, ev.dir, 0, poseOpts);
        const pose = ev.actual_pose ? { ...basePose, actual: ev.actual_pose } : basePose;
        const record = ensureBuildingRecord(b.id);
        archiveView(record,ev.dir);
        record.views[ev.dir] = {
          photo: ev.path,
          source: "earth_auto",
          pose,
          lines: [],
          doors: [],
          windows: [],
        };
        refit(b,record);
        captured++;
        persistLocal();
        renderDirBar(b);
        updateGalleryLabel(b);
        onLabel?.(`Stop (${ev.index}/${ev.total} · ${ev.dir})`);
        if (state.tracerOpen && state.selectedId === b.id && state.tracerDir === ev.dir) {
          loadTracerImg(b.id, ev.dir, ev.path);
        }
      } else if (ev.event === "error") {
        throw Error(ev.error || "Acquisizione automatica non riuscita");
      }
    }
  }
  return captured;
}

async function runBatchCapture() {
  if (batchRunning) {
    batchCancel = true;
    batchAbortController?.abort();
    return;
  }
  if (acquiring || !state.tracerOpen) return;
  const b = getBuilding(state.selectedId);
  if (!b) return;
  const missing = COMPASS.filter((c) => !viewPhotoRel(b.id, c.dir));
  const targets = missing.length ? missing : (confirm("Tutte le 8 viste esistono già. Riacquisirle tutte? Le linee e porte verranno azzerate.") ? COMPASS : []);
  if (!targets.length) return;

  batchRunning = true;
  batchCancel = false;
  setGalleryOpen(false);
  closeTracerMenus();
  const delayMs = byId("delay").checked ? 2000 : 0;
  let captured = 0;
  let completedCleanly = false;

  try {
    if (state.localMode) {
      toast("Acquisizione automatica avviata con Chromium in background…", 3500);
      if (captureAllLabel) captureAllLabel.textContent = `Stop (0/${targets.length})`;
      captured = await captureViaLocalBrowser(b, targets, delayMs, (label) => {
        if (captureAllLabel) captureAllLabel.textContent = label;
      });
      completedCleanly = !batchCancel;
      if (captured) await saveToRepo(true);
      if (state.tracerOpen && state.selectedId === b.id && captured) {
        toast(`Acquisite ${captured}/${targets.length} viste da Google Earth`);
        setGalleryOpen(true);
      }
    } else {
      let lastSig = null;
      if (!hasActiveCaptureSession()) {
        toast("Seleziona la finestra popup «Google Earth» (permesso richiesto una sola volta)", 4000);
      }
      for (let i = 0; i < targets.length; i++) {
        if (batchCancel || !state.tracerOpen || state.selectedId !== b.id) break;
        const c = targets[i];
        const pose = computePose(b, c.dir, c.heading, currentPoseOptions());
        openTracer(b, pose);
        if (captureAllLabel) captureAllLabel.textContent = `Stop (${i + 1}/${targets.length} · ${c.dir})`;
        const blob = await captureTab({
          url: pose.earth_url,
          delayMs,
          previousSignature: lastSig,
          onCountdown: (s) => {
            if (!captureAllLabel) return;
            captureAllLabel.textContent = typeof s === "string"
              ? `Stop (${i + 1}/${targets.length} · ${c.dir} · ${s})`
              : `Stop (${i + 1}/${targets.length} · ${c.dir} · ${s} s)`;
          },
        });
        if (batchCancel || !state.tracerOpen || state.selectedId !== b.id) break;
        if (!blob?.type.startsWith("image/")) continue;
        lastSig = blob.frameSignature || lastSig;
        await saveCapturedBlob(b.id, c.dir, pose, blob, "tab");
        captured++;
        renderDirBar(b);
        updateGalleryLabel(b);
      }
      completedCleanly = !batchCancel;
      if (state.tracerOpen && state.selectedId === b.id && captured) {
        toast(`Acquisite ${captured}/${targets.length} viste · finestra Earth chiusa`);
        setGalleryOpen(true);
      }
    }
  } catch (err) {
    if (err.name === "AbortError") {
      toast("Acquisizione interrotta");
    } else {
      toast(err.name === "NotAllowedError" ? "Acquisizione annullata o non consentita" : err.message, 4500);
    }
  } finally {
    if (!state.localMode && completedCleanly) closeEarthTab();
    batchAbortController = null;
    batchRunning = false;
    batchCancel = false;
    if (captureAllLabel) captureAllLabel.textContent = "Acquisisci 8 viste";
  }
}

async function ingestTracerImage(file, source = "file") {
  if (acquiring || batchRunning || !state.tracerOpen) return;
  acquiring = true;
  const {selectedId:id, tracerDir:dir, tracerPose:pose} = state;
  const b = getBuilding(id);
  const previous = viewState(id,dir);
  try {
    if (source === "tab") {
      if (previous.linesN > 0 && !confirm("Sostituire la foto? Le linee e porte di questa vista verranno azzerate.")) {
        return;
      }
      const delayMs = byId("delay").checked ? 2000 : 0;
      if (state.localMode) {
        const activeMeta = COMPASS.find((c) => c.dir === dir) || { dir, heading: pose?.heading_deg || 0 };
        if (captureTabLabel) captureTabLabel.textContent = `Acquisizione ${dir}…`;
        toast(`Cattura automatica vista ${dir} in background…`, 3000);
        const captured = await captureViaLocalBrowser(b, [activeMeta], delayMs, () => {
          if (captureTabLabel) captureTabLabel.textContent = `Cattura ${dir}…`;
        });
        if (captured > 0) {
          await saveToRepo(true);
          toast(`Vista ${dir} acquisita · pronta per disegnare`);
        }
        return;
      }
      const alreadyConnected = hasActiveCaptureSession();
      if (!alreadyConnected) {
        toast("Seleziona la finestra popup «Google Earth» (permesso richiesto una sola volta)", 3500);
      }
      if (captureTabLabel) captureTabLabel.textContent = delayMs ? `Attesa ${Math.ceil(delayMs / 1000)} s…` : "Acquisizione…";
      file = await captureTab({
        url: els.tracerEarth.href,
        delayMs,
        onCountdown: (s) => {
          if (captureTabLabel) captureTabLabel.textContent = s > 0 ? `Attesa ${s} s…` : "Acquisizione…";
        },
      });
    }
    if (!file?.type.startsWith("image/")) throw Error("Scegli un’immagine");
    const url = await asUrl(file);
    if (!current(id,dir)) return;
    if (source !== "tab" && !await review(url, b.name + " · " + dir, previous.hasPhoto || previous.linesN)) return;
    if (!current(id,dir)) return;
    await saveCapturedBlob(id, dir, pose, file, source);
    if (current(id,dir)) openTracer(b, {...pose,dir,earth_url:els.tracerEarth.href});
    if (state.localMode && !await saveToRepo(true)) return;
    if (source === "tab") {
      toast("Vista acquisita · pronta per disegnare");
    } else {
      toast(state.localMode ? "Foto salvata in locale" : "Foto salvata solo in questo browser");
    }
  } catch (err) {
    if (err.name === "AbortError") {
      toast("Acquisizione interrotta");
    } else {
      toast(err.name === "NotAllowedError" ? "Acquisizione annullata o non consentita" : err.message);
    }
  } finally {
    batchAbortController = null;
    acquiring = false;
    if (captureTabLabel) captureTabLabel.textContent = "Riacquisisci questa vista";
    closeTracerMenus();
  }
}

const captureTiltEl = document.querySelector("#capture-tilt");
const captureDistEl = document.querySelector("#capture-dist");
const toggleOccludedBtn = document.querySelector("#toggle-occluded");
const refreshCurrentFraming = () => {
  if (!state.tracerOpen) return;
  const b = getBuilding(state.selectedId);
  if (!b) return;
  const meta = COMPASS.find((c) => c.dir === state.tracerDir);
  if (!meta) return;
  const pose = computePose(b, meta.dir, meta.heading, currentPoseOptions());
  els.tracerEarth.href = pose.earth_url;
  els.tracerEmptyEarth.href = pose.earth_url;
  els.tracerTitle.title = `${pose.dir} · H ${pose.heading_deg}° · T ${pose.tilt_deg}° · ${pose.dist_m}m${pose.occluded_by ? ` · inclinata per evitare ${pose.occluded_by}` : ""}`;
  toast(`Inquadratura ${pose.dir}: tilt ${pose.tilt_deg}°, dist ${pose.dist_m} m`);
};
captureTiltEl?.addEventListener("change", refreshCurrentFraming);
captureDistEl?.addEventListener("change", refreshCurrentFraming);
toggleOccludedBtn?.addEventListener("click", async () => {
  const b = getBuilding(state.selectedId);
  const vrec = getActiveViewRec();
  if (!b || !vrec) return;
  vrec.occluded = !vrec.occluded;
  refit(b,ensureBuildingRecord(b.id));
  syncConfirmBtn();
  alignmentStatus();
  drawTracer();
  persistLocal();
  if (state.localMode) await saveToRepo(true);
  renderDirBar(b);
  closeTracerMenus();
  const span = toggleOccludedBtn.querySelector("span");
  if (span) span.textContent = vrec.occluded ? "Segna vista come visibile" : "Segna vista coperta / Salta";
  toast(vrec.occluded ? `Vista ${state.tracerDir} segnata come coperta (esclusa dal solver)` : `Vista ${state.tracerDir} di nuovo attiva`);
});

captureTabBtn.onclick = () => ingestTracerImage(null, "tab");
if (captureAllBtn) captureAllBtn.onclick = () => runBatchCapture();
if (tracerEmptyCaptureBtn) tracerEmptyCaptureBtn.onclick = () => ingestTracerImage(null, "tab");
if (tracerEmptyCaptureAllBtn) tracerEmptyCaptureAllBtn.onclick = () => runBatchCapture();
els.tracerFile.onchange = e => {
  ingestTracerImage(e.target.files?.[0]);
  e.target.value = "";
};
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

const traceLabelInput = byId("trace-label");
traceLabelInput?.addEventListener("input", () => {
  if (!state.selectedRegionId) return;
  const vrec = getActiveViewRec();
  const r = (vrec?.regions || []).find((x) => x.id === state.selectedRegionId);
  if (!r) return;
  r.label = traceLabelInput.value;
  r.renamed = true;
  persistLocal();
  drawTracer();
});

document.querySelectorAll("[data-ttool]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-ttool]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.tracerTool = btn.dataset.ttool;
    corners=null;
    state.polyDraft = [];
    alignmentStatus();
    byId("volume-options").classList.toggle("hidden",state.tracerTool!=="volume");
    byId("door-options").classList.toggle("hidden",state.tracerTool!=="door");
    byId("step-options").classList.toggle("hidden",!["ramp","stair"].includes(state.tracerTool));
    byId("count-wrap").classList.toggle("hidden",state.tracerTool==="ramp");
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

function itemQuad(item) {
  if (Array.isArray(item.quad) && item.quad.length === 4) return item.quad;
  return [
    [item.x0, item.y1],
    [item.x1, item.y1],
    [item.x1, item.y0],
    [item.x0, item.y0],
  ];
}

function syncQuadBounds(item) {
  const q = itemQuad(item);
  item.x0 = Number(Math.min(...q.map((p) => p[0])).toFixed(4));
  item.y0 = Number(Math.min(...q.map((p) => p[1])).toFixed(4));
  item.x1 = Number(Math.max(...q.map((p) => p[0])).toFixed(4));
  item.y1 = Number(Math.max(...q.map((p) => p[1])).toFixed(4));
}

function makeQuadFromDrag(startPt, endPt, regCorners) {
  if (Array.isArray(regCorners) && regCorners.length === 4) {
    const proj = rectify(regCorners);
    const inv = unrectify(regCorners);
    if (proj && inv) {
      const a = proj(startPt);
      const b = proj(endPt);
      if (a && b) {
        const u0 = Math.min(a[0], b[0]), u1 = Math.max(a[0], b[0]);
        const v0 = Math.min(a[1], b[1]), v1 = Math.max(a[1], b[1]);
        const pts = [[u0, v0], [u1, v0], [u1, v1], [u0, v1]].map(inv);
        if (pts.every((p) => p && p.every((n) => Number.isFinite(n)))) {
          return pts.map(([x, y]) => [Number(x.toFixed(4)), Number(y.toFixed(4))]);
        }
      }
    }
  }
  const x0 = Math.min(startPt[0], endPt[0]), x1 = Math.max(startPt[0], endPt[0]);
  const y0 = Math.min(startPt[1], endPt[1]), y1 = Math.max(startPt[1], endPt[1]);
  return [
    [Number(x0.toFixed(4)), Number(y1.toFixed(4))],
    [Number(x1.toFixed(4)), Number(y1.toFixed(4))],
    [Number(x1.toFixed(4)), Number(y0.toFixed(4))],
    [Number(x0.toFixed(4)), Number(y0.toFixed(4))],
  ];
}

function pointInQuad(px, py, quad) {
  let inside = false;
  for (let i = 0, j = quad.length - 1; i < quad.length; j = i++) {
    const xi = quad[i][0], yi = quad[i][1];
    const xj = quad[j][0], yj = quad[j][1];
    if ((yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi + 1e-12) + xi) {
      inside = !inside;
    }
  }
  return inside;
}

let dragHandle = null;

function findHandleAt(clientX, clientY) {
  const vrec = state.annotations.buildings?.[state.selectedId]?.views?.[state.tracerDir];
  if (!vrec || !state.tracerImg) return null;
  const rect = els.tracerCanvas.getBoundingClientRect();
  const box = tracerBox(rect.width, rect.height);
  if (!box) return null;
  const mx = clientX - rect.left;
  const my = clientY - rect.top;
  const hitR = 11;
  const checkPt = ([nx, ny]) => Math.hypot(mx - (box.x + nx * box.w), my - (box.y + ny * box.h)) <= hitR;

  const regs = vrec.regions || [];
  const hasWallRegion = regs.some((r) => r.kind === "wall");
  const regCorners = vrec.registration?.corners;
  if ((!hasWallRegion || vrec.registration?.manual) && Array.isArray(regCorners) && regCorners.length === 4) {
    for (let i = 0; i < 4; i++) {
      if (checkPt(regCorners[i])) return { type: "corner", idx: i };
    }
  }
  for (let i = 0; i < (vrec.windows || []).length; i++) {
    const q = itemQuad(vrec.windows[i]);
    for (let j = 0; j < 4; j++) {
      if (checkPt(q[j])) return { type: "window", idx: i, corner: j };
    }
  }
  for (let i = 0; i < (vrec.doors || []).length; i++) {
    const q = itemQuad(vrec.doors[i]);
    for (let j = 0; j < 4; j++) {
      if (checkPt(q[j])) return { type: "door", idx: i, corner: j };
    }
  }
  for (let i = 0; i < (vrec.lines || []).length; i++) {
    const ln = vrec.lines[i];
    if (checkPt(ln.p0)) return { type: "line", idx: i, end: "p0" };
    if (checkPt(ln.p1)) return { type: "line", idx: i, end: "p1" };
  }
  // Prefer currently selected region's vertices first
  const ordered = [
    ...regs.map((r, i) => ({ r, i })).filter(({ r }) => r.id === state.selectedRegionId),
    ...regs.map((r, i) => ({ r, i })).filter(({ r }) => r.id !== state.selectedRegionId),
  ];
  for (const { r, i } of ordered) {
    for (let j = 0; j < (r.pts || []).length; j++) {
      if (checkPt(r.pts[j])) return { type: "region_pt", idx: i, ptIdx: j };
    }
  }
  return null;
}

function regionPalette(r) {
  const lbl = (r.label || "").toLowerCase();
  if (r.kind === "ground" || lbl.includes("parcheggio") || lbl.includes("piazza")) return { fill: "rgba(56,189,248,0.16)", fillSel: "rgba(56,189,248,0.28)", stroke: "#38bdf8" };
  if (r.kind === "roof" || lbl.includes("tetto")) return { fill: "rgba(245,180,65,0.16)", fillSel: "rgba(245,180,65,0.26)", stroke: "#f5b441" };
  if (r.kind === "wall" || lbl.includes("parete") || lbl.includes("facciata")) return { fill: "rgba(224,108,84,0.14)", fillSel: "rgba(224,108,84,0.25)", stroke: "#e8846c" };
  return { fill: "rgba(232,121,249,0.17)", fillSel: "rgba(232,121,249,0.28)", stroke: "#e879f9" };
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

  // 1. Named 3D-predicted / user-confirmed translucent regions (Tetto, Parete 1..N, custom areas)
  for (const r of vrec?.regions || []) {
    if (!Array.isArray(r.pts) || r.pts.length < 3) continue;
    const pal = regionPalette(r);
    const isSel = r.id === state.selectedRegionId;
    ctx.save();
    ctx.beginPath();
    r.pts.forEach((pt, idx) => idx === 0 ? ctx.moveTo(...toPx(pt)) : ctx.lineTo(...toPx(pt)));
    ctx.closePath();
    ctx.fillStyle = isSel ? pal.fillSel : pal.fill;
    ctx.fill();
    ctx.strokeStyle = isSel ? "#ffffff" : pal.stroke;
    ctx.lineWidth = isSel ? 2.4 : r.confirmed ? 2.0 : 1.6;
    if (!r.confirmed) ctx.setLineDash([6, 4]);
    ctx.stroke();
    ctx.setLineDash([]);

    // Draw corner handles
    for (const [j,pt] of r.pts.entries()) {
      const [hx, hy] = toPx(pt);
      const measured = r.confirmed && (!r.measured || r.measured.includes(j));
      ctx.fillStyle = measured ? "#34c38f" : "#0b0f14";
      ctx.strokeStyle = isSel ? "#ffffff" : pal.stroke;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(hx, hy, isSel ? 5.2 : 4.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }

    // Centroid pill label
    let cx = 0, cy = 0;
    for (const pt of r.pts) {
      const [px, py] = toPx(pt);
      cx += px; cy += py;
    }
    cx /= r.pts.length; cy /= r.pts.length;
    const prefix = r.measured && r.measured.length < r.pts.length ? r.measured.length+"/"+r.pts.length+" " : r.confirmed ? "✓ " : "~ ";
    const tag = prefix + (r.label || "Area");
    ctx.font = "600 11px Inter, system-ui, sans-serif";
    const tw = ctx.measureText(tag).width;
    ctx.fillStyle = "rgba(11, 15, 20, 0.84)";
    ctx.strokeStyle = isSel ? "#ffffff" : pal.stroke;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(cx - tw * 0.5 - 7, cy - 10, tw + 14, 20, 10);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#ffffff";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(tag, cx, cy + 0.5);
    ctx.restore();
  }

  // 2. Active + Area polygon draft
  if (state.polyDraft.length) {
    ctx.save();
    ctx.strokeStyle = "#e879f9";
    ctx.fillStyle = "rgba(232,121,249,0.18)";
    ctx.lineWidth = 2;
    ctx.setLineDash([5, 3]);
    ctx.beginPath();
    state.polyDraft.forEach((pt, idx) => idx === 0 ? ctx.moveTo(...toPx(pt)) : ctx.lineTo(...toPx(pt)));
    if (state.cursorNorm) ctx.lineTo(...toPx(state.cursorNorm));
    ctx.stroke();
    ctx.setLineDash([]);
    state.polyDraft.forEach((pt, idx) => {
      const [hx, hy] = toPx(pt);
      ctx.fillStyle = idx === 0 ? "#ffffff" : "#e879f9";
      ctx.strokeStyle = "#0b0f14";
      ctx.beginPath();
      ctx.arc(hx, hy, idx === 0 ? 5.5 : 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    });
    ctx.restore();
  }

  const hasWallRegion = (vrec?.regions || []).some((r) => r.kind === "wall");
  const showManualReg = Boolean(corners) || !hasWallRegion || vrec?.registration?.manual;
  const outline = showManualReg ? (corners || vrec?.registration?.corners || []) : [];
  // Subtle perspective verification grid inside the calibrated wall quad
  if (showManualReg && outline.length === 4) {
    const gridInv = unrectify(outline);
    if (gridInv) {
      ctx.save();
      ctx.strokeStyle = "rgba(255, 186, 89, 0.28)";
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      for (const u of [0.25, 0.5, 0.75]) {
        const a = gridInv([u, 0]), b = gridInv([u, 1]);
        if (a && b) { ctx.beginPath(); ctx.moveTo(...toPx(a)); ctx.lineTo(...toPx(b)); ctx.stroke(); }
      }
      for (const v of [0.33, 0.67]) {
        const a = gridInv([0, v]), b = gridInv([1, v]);
        if (a && b) { ctx.beginPath(); ctx.moveTo(...toPx(a)); ctx.lineTo(...toPx(b)); ctx.stroke(); }
      }
      ctx.restore();
    }
  }
  if (showManualReg && outline.length) {
    ctx.strokeStyle="#ffba59";
    ctx.lineWidth=2;
    ctx.beginPath();
    outline.forEach(p=>ctx.lineTo(...toPx(p)));
    if (outline.length===4) ctx.closePath();
    ctx.stroke();
    outline.forEach((p,i)=>{
      const [x,y]=toPx(p);
      ctx.fillStyle="#ffba59"; ctx.fillRect(x-8,y-8,16,16);
      ctx.fillStyle="#111"; ctx.font="bold 12px sans-serif"; ctx.fillText(i+1,x-4,y+4);
    });
  }
  // Cross-view guide projection: show features traced on OTHER angles for the same aligned building side
  const bCur = getBuilding(state.selectedId);
  if (bCur && vrec?.registration?.corners) {
    const inv = unrectify(vrec.registration.corners);
    const activeSide = vrec.registration.side;
    const regH = Number(vrec.registration.height) || 0;
    const sideObj = sides(bCur).find((s) => s.index === activeSide);
    if (inv && sideObj && sideObj.width > 0 && regH > 0) {
      ctx.save();
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = "rgba(56, 189, 248, 0.72)";
      ctx.lineWidth = 1.6;
      for (const [oDir, oView] of Object.entries(state.annotations.buildings?.[bCur.id]?.views || {})) {
        if (oDir === state.tracerDir || oView.registration?.side !== activeSide) continue;
        const proj = projectView(bCur, oView);
        if (!proj) continue;
        for (const feat of proj.features) {
          const u0 = feat.start[0] / sideObj.width, v0 = feat.start[1] / regH;
          const u1 = feat.end[0] / sideObj.width, v1 = feat.end[1] / regH;
          if (feat.kind === "door" || feat.kind === "window") {
            const pts = [[u0, v0], [u1, v0], [u1, v1], [u0, v1]].map(inv);
            if (!pts.every(Boolean)) continue;
            ctx.beginPath();
            pts.forEach((p, idx) => idx === 0 ? ctx.moveTo(...toPx(p)) : ctx.lineTo(...toPx(p)));
            ctx.closePath();
            ctx.stroke();
          } else {
            const p0 = inv([u0, v0]), p1 = inv([u1, v1]);
            if (!p0 || !p1) continue;
            ctx.beginPath(); ctx.moveTo(...toPx(p0)); ctx.lineTo(...toPx(p1)); ctx.stroke();
          }
        }
      }
      ctx.restore();
    }
  }

  for (const ln of vrec?.lines || []) {
    const [x0, y0] = toPx(ln.p0);
    const [x1, y1] = toPx(ln.p1);
    ctx.strokeStyle = ln.kind==="volume" ? "#ff85ba" : ln.kind==="ramp" ? "#69c5ff" : ln.kind === "stair" ? "#e6a93c" : "#eef2f6";
    ctx.lineWidth = ln.kind === "stair" ? 3 : 2.2;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    for (const [px, py] of [[x0, y0], [x1, y1]]) {
      ctx.fillStyle = ctx.strokeStyle;
      ctx.beginPath(); ctx.arc(px, py, 4, 0, Math.PI * 2); ctx.fill();
    }
    if (ln.label) {
      ctx.font = "600 10px Inter, system-ui, sans-serif";
      ctx.fillStyle = ctx.strokeStyle;
      ctx.fillText(ln.label, (x0 + x1) * 0.5 + 4, (y0 + y1) * 0.5 - 5);
    }
  }

  const drawQuadItem = (item, fill, stroke, lblColor, lblText) => {
    const q = itemQuad(item);
    ctx.fillStyle = fill;
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 2;
    ctx.beginPath();
    q.forEach((pt, idx) => idx === 0 ? ctx.moveTo(...toPx(pt)) : ctx.lineTo(...toPx(pt)));
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    for (const pt of q) {
      const [hx, hy] = toPx(pt);
      ctx.fillStyle = stroke;
      ctx.strokeStyle = "#0b0f14";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.arc(hx, hy, 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    if (lblText) {
      const [lx, ly] = toPx(q[3]);
      ctx.font = "600 10px Inter, system-ui, sans-serif";
      ctx.fillStyle = lblColor;
      ctx.fillText(lblText, lx + 3, ly - 5);
    }
  };
  for (const d of vrec?.doors || []) {
    drawQuadItem(d, "rgba(52, 195, 143, 0.25)", "#34c38f", "#b7f3da", d.label || d.room);
  }
  for (const w of vrec?.windows || []) {
    drawQuadItem(w, "rgba(56, 189, 248, 0.22)", "#38bdf8", "#bae6fd", w.label);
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
    const isWin = state.tracerTool === "window";
    const previewQuad = makeQuadFromDrag(state.doorStart, state.cursorNorm, vrec?.registration?.corners);
    ctx.fillStyle = isWin ? "rgba(56,189,248,0.18)" : "rgba(52,195,143,0.18)";
    ctx.strokeStyle = isWin ? "#38bdf8" : "#34c38f";
    ctx.lineWidth = 2;
    ctx.beginPath();
    previewQuad.forEach((pt, idx) => idx === 0 ? ctx.moveTo(...toPx(pt)) : ctx.lineTo(...toPx(pt)));
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }
  if (dragHandle?.point && dragHandle.type !== "region_move" && Math.min(rw,rh)>160) {
    const [x,y] = toPx(dragHandle.point);
    const cx = x < rw/2 ? x+78 : x-78;
    const cy = Math.max(56,Math.min(rh-56,y-60));
    ctx.save();
    ctx.translate(cx,cy);
    ctx.beginPath();
    ctx.arc(0,0,49,0,Math.PI*2);
    ctx.fillStyle="#080b0f";
    ctx.fill();
    ctx.clip();
    ctx.drawImage(state.tracerImg,3*(box.x-x),3*(box.y-y),3*box.w,3*box.h);
    ctx.beginPath();
    ctx.arc(0,0,47,0,Math.PI*2);
    for (const sign of [-1,1]) {
      ctx.moveTo(sign*4,0); ctx.lineTo(sign*16,0);
      ctx.moveTo(0,sign*4); ctx.lineTo(0,sign*16);
    }
    ctx.lineWidth=3; ctx.strokeStyle="#111"; ctx.stroke();
    ctx.lineWidth=1.5; ctx.strokeStyle="#fff"; ctx.stroke();
    ctx.restore();
  }
}

function pointSegDist(px, py, x0, y0, x1, y1) {
  const dx = x1 - x0, dy = y1 - y0;
  const l2 = dx * dx + dy * dy;
  if (l2 < 1e-9) return Math.hypot(px - x0, py - y0);
  const t = Math.min(1, Math.max(0, ((px - x0) * dx + (py - y0) * dy) / l2));
  return Math.hypot(px - (x0 + t * dx), py - (y0 + t * dy));
}

function deleteAtPoint(rawPt, clientX, clientY) {
  const vrec = getActiveViewRec();
  if (!vrec) return false;
  const [px, py] = rawPt;
  const wi = (vrec.windows || []).findIndex((w) => pointInQuad(px, py, itemQuad(w)));
  if (wi >= 0) {
    pushUndo();
    vrec.windows.splice(wi, 1);
    changedTrace(vrec);
    const b = getBuilding(state.selectedId);
    if (b) renderDirBar(b);
    drawTracer();
    toast("Finestra eliminata · Ctrl+Z annulla");
    return true;
  }
  const di = (vrec.doors || []).findIndex((d) => pointInQuad(px, py, itemQuad(d)));
  if (di >= 0) {
    pushUndo();
    vrec.doors.splice(di, 1);
    changedTrace(vrec);
    const b = getBuilding(state.selectedId);
    if (b) renderDirBar(b);
    drawTracer();
    toast("Porta eliminata · Ctrl+Z annulla");
    return true;
  }
  const li = (vrec.lines || []).findIndex((ln) => pointSegDist(px, py, ln.p0[0], ln.p0[1], ln.p1[0], ln.p1[1]) < 0.02);
  if (li >= 0) {
    pushUndo();
    vrec.lines.splice(li, 1);
    changedTrace(vrec);
    const b = getBuilding(state.selectedId);
    if (b) renderDirBar(b);
    drawTracer();
    toast("Elemento eliminato · Ctrl+Z annulla");
    return true;
  }
  const h = findHandleAt(clientX, clientY);
  if (h?.type === "corner") {
    pushUndo();
    delete vrec.registration;
    changedTrace(vrec);
    drawTracer();
    toast("Calibrazione parete rimossa · Ctrl+Z annulla");
    return true;
  }
  const ri = (vrec.regions || []).findIndex((r) => Array.isArray(r.pts) && r.pts.length >= 3 && pointInQuad(px, py, r.pts));
  if (ri >= 0) {
    pushUndo();
    const removed = vrec.regions.splice(ri, 1)[0];
    if (removed.kind !== "custom") {
      (vrec.hiddenRegions ??= []).push(removed.id);
      vrec.confirmed = false;
      refit(getBuilding(state.selectedId),ensureBuildingRecord(state.selectedId));
    }
    if (state.selectedRegionId === removed.id) state.selectedRegionId = null;
    changedTrace(vrec);
    drawTracer();
    toast(`Area "${removed.label || "Area"}" eliminata · Ctrl+Z annulla`);
    return true;
  }
  return false;
}

function finishPolyDraft() {
  if (state.polyDraft.length < 3) return;
  const vrec = getActiveViewRec();
  if (!vrec) return;
  pushUndo();
  const label = traceLabelInput?.value.trim() || "Area";
  const id = `custom_${Date.now()}`;
  (vrec.regions ??= []).push({
    id,
    kind: "custom",
    label,
    pts: state.polyDraft.map(([x, y]) => [Number(x.toFixed(4)), Number(y.toFixed(4))]),
    confirmed: true,
    predicted: false,
  });
  state.selectedRegionId = id;
  state.polyDraft = [];
  changedTrace(vrec);
  renderDirBar(getBuilding(state.selectedId));
  drawTracer();
  toast(`Area "${label}" salvata`);
}

els.tracerCanvas.addEventListener("dblclick", () => {
  if (state.tracerTool === "poly" && state.polyDraft.length >= 3) finishPolyDraft();
});

els.tracerCanvas.addEventListener("contextmenu", (e) => {
  e.preventDefault();
  if (!state.tracerImg) return;
  const rawPt = normFromEvent(e);
  if (rawPt) deleteAtPoint(rawPt, e.clientX, e.clientY);
});

els.tracerCanvas.addEventListener("pointerdown", (e) => {
  if (!state.tracerImg || e.button === 2) return;
  els.tracerCanvas.setPointerCapture(e.pointerId);
  const rawPt = normFromEvent(e);
  if (!rawPt) return;

  if (corners) return markCorner(rawPt);
  if (state.tracerTool === "erase") {
    deleteAtPoint(rawPt, e.clientX, e.clientY);
    return;
  }

  if (state.tracerTool === "poly") {
    if (state.polyDraft.length >= 3) {
      const rect = els.tracerCanvas.getBoundingClientRect();
      const box = tracerBox(rect.width, rect.height);
      if (box) {
        const d0 = Math.hypot((rawPt[0] - state.polyDraft[0][0]) * box.w, (rawPt[1] - state.polyDraft[0][1]) * box.h);
        if (d0 <= 14) return finishPolyDraft();
      }
    }
    state.polyDraft.push([Number(rawPt[0].toFixed(4)), Number(rawPt[1].toFixed(4))]);
    drawTracer();
    return;
  }

  // Allow dragging any existing vertex/corner handle directly without switching tools!
  const handle = !state.lineStart && findHandleAt(e.clientX, e.clientY);
  if (handle) {
    pushUndo();
    if (handle.type === "region_pt") {
      const vrec = getActiveViewRec();
      const r = vrec?.regions?.[handle.idx];
      if (r) {
        state.selectedRegionId = r.id;
        if (traceLabelInput) traceLabelInput.value = r.label || "";
        // Couple shared vertices across regions (e.g. roof + adjacent walls) unless Alt is held
        const coupled = [];
        if (!e.altKey && state.tracerImg) {
          const rect = els.tracerCanvas.getBoundingClientRect();
          const box = tracerBox(rect.width, rect.height);
          if (box) {
            const n = getBuilding(state.selectedId).footprint_m.length;
            const key = regionCorner(r,handle.ptIdx,n);
            (vrec.regions || []).forEach((other, rIdx) => {
              (other.pts || []).forEach((opt, pIdx) => {
                if (rIdx === handle.idx && pIdx === handle.ptIdx) return;
                if (key && key === regionCorner(other,pIdx,n)) {
                  coupled.push({ rIdx, pIdx });
                }
              });
            });
          }
        }
        handle.coupled = coupled;
      }
    }
    dragHandle = handle;
    return;
  }

  if (state.tracerTool === "select") {
    const vrec = getActiveViewRec();
    const regs = vrec?.regions || [];
    let hitIdx = -1;
    // Prefer custom or wall over roof when nested
    for (let i = regs.length - 1; i >= 0; i--) {
      if (Array.isArray(regs[i].pts) && regs[i].pts.length >= 3 && pointInQuad(rawPt[0], rawPt[1], regs[i].pts)) {
        hitIdx = i;
        break;
      }
    }
    if (hitIdx >= 0) {
      const r = regs[hitIdx];
      state.selectedRegionId = r.id;
      if (traceLabelInput) traceLabelInput.value = r.label || "";
      pushUndo();
      dragHandle = {
        type: "region_move",
        idx: hitIdx,
        startPt: rawPt,
        origPts: r.pts.map((p) => [...p]),
      };
      drawTracer();
    } else {
      state.selectedRegionId = null;
      drawTracer();
    }
    return;
  }

  if (state.tracerTool === "door" || state.tracerTool === "window") {
    const vrec = getActiveViewRec();
    const b = getBuilding(state.selectedId);
    // Smart wall selection: align door/window to whichever Parete region contains the drag start
    const wallHit = (vrec?.regions || []).find(
      (r) => r.kind === "wall" && Array.isArray(r.pts) && r.pts.length === 4 && pointInQuad(rawPt[0], rawPt[1], r.pts)
    );
    if (wallHit && b && vrec) syncWallRegFromRegion(b, vrec, wallHit);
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
    pushUndo();
    const label = byId("trace-label")?.value.trim() || "";
    vrec.lines.push({
      kind: state.tracerTool === "line" ? "edge" : state.tracerTool,
      ...(label ? { label } : {}),
      ...(state.tracerTool==="volume"?{depth:Number(byId("depth").value)}:state.tracerTool==="line"?{}:{finish:byId("finish").value, width:Number(byId("run-width").value)||null,
        steps:state.tracerTool==="stair"?Number(byId("steps").value)||null:null}),
      p0: [Number(state.lineStart[0].toFixed(4)), Number(state.lineStart[1].toFixed(4))],
      p1: [Number(endPt[0].toFixed(4)), Number(endPt[1].toFixed(4))],
    });
    state.lineStart = null;
    changedTrace(vrec);
    const b = getBuilding(state.selectedId);
    if (b) renderDirBar(b);
  }
  drawTracer();
});

els.tracerCanvas.addEventListener("pointermove", (e) => {
  if (!state.tracerImg) return;
  const rawPt = normFromEvent(e);
  if (!rawPt) return;

  if (dragHandle) {
    dragHandle.edited = true;
    const vrec = getActiveViewRec();
    if (!vrec) return;
    const pt = [Number(rawPt[0].toFixed(4)), Number(rawPt[1].toFixed(4))];
    dragHandle.point = pt;
    if (dragHandle.type === "corner" && vrec.registration?.corners) {
      const next = vrec.registration.corners.map((c, idx) => idx === dragHandle.idx ? pt : c);
      if (rectify(next)) vrec.registration.corners = next;
    } else if (dragHandle.type === "region_pt" && vrec.regions?.[dragHandle.idx]) {
      const b = getBuilding(state.selectedId);
      const r = vrec.regions[dragHandle.idx];
      r.pts[dragHandle.ptIdx] = pt;
      markMeasured(r,dragHandle.ptIdx);
      vrec.confirmed = false;
      if (r.kind === "wall" && r.pts.length === 4 && b) syncWallRegFromRegion(b, vrec, r);
      for (const c of dragHandle.coupled || []) {
        const cr = vrec.regions[c.rIdx];
        if (!cr || !cr.pts?.[c.pIdx]) continue;
        cr.pts[c.pIdx] = [...pt];
        markMeasured(cr,c.pIdx);
        if (cr.kind === "wall" && cr.pts.length === 4 && b) syncWallRegFromRegion(b, vrec, cr);
      }
    } else if (dragHandle.type === "region_move" && vrec.regions?.[dragHandle.idx]) {
      const r = vrec.regions[dragHandle.idx];
      const dx = rawPt[0] - dragHandle.startPt[0];
      const dy = rawPt[1] - dragHandle.startPt[1];
      r.pts = dragHandle.origPts.map(([ox, oy]) => [
        Number(Math.min(1, Math.max(0, ox + dx)).toFixed(4)),
        Number(Math.min(1, Math.max(0, oy + dy)).toFixed(4)),
      ]);
      markMeasured(r);
      vrec.confirmed = false;
      if (r.kind === "wall" && r.pts.length === 4) {
        const b = getBuilding(state.selectedId);
        if (b) syncWallRegFromRegion(b, vrec, r);
      }
    } else if (dragHandle.type === "door" || dragHandle.type === "window") {
      const list = dragHandle.type === "window" ? vrec.windows : vrec.doors;
      const item = list?.[dragHandle.idx];
      if (item) {
        const q = itemQuad(item).map((p) => [...p]);
        q[dragHandle.corner] = pt;
        item.quad = q;
        syncQuadBounds(item);
      }
    } else if (dragHandle.type === "line" && vrec.lines?.[dragHandle.idx]) {
      vrec.lines[dragHandle.idx][dragHandle.end] = pt;
    }
    drawTracer();
    return;
  }

  state.cursorNorm = state.lineStart ? snapAngle(state.lineStart, rawPt, e.shiftKey) : rawPt;
  if (state.lineStart || state.doorStart || state.polyDraft.length) {
    drawTracer();
  } else {
    els.tracerCanvas.style.cursor = !corners && state.tracerTool !== "erase" && findHandleAt(e.clientX, e.clientY)
      ? "grab"
      : state.tracerTool === "select" ? "default" : "crosshair";
  }
});

els.tracerCanvas.addEventListener("pointerup", finishDrag);
els.tracerCanvas.addEventListener("pointercancel", () => {
  state.doorStart = null;
  finishDrag();
});
function finishDrag() {
  if (dragHandle) {
    if (!dragHandle.edited) {
      undoStack.pop();
      syncUndoBtn();
      dragHandle = null;
      drawTracer();
      return;
    }
    const regionEdit = dragHandle.type.startsWith("region");
    dragHandle = null;
    const vrec = getActiveViewRec();
    if (regionEdit && vrec && !vrec.confirmed) refit(getBuilding(state.selectedId),ensureBuildingRecord(state.selectedId));
    if (vrec) changedTrace(vrec);
    drawTracer();
    return;
  }
  if (!state.doorStart || !state.cursorNorm) return;
  const [x0, y0] = state.doorStart;
  const [x1, y1] = state.cursorNorm;
  if (Math.hypot(x1 - x0, y1 - y0) > 0.01) {
    const vrec = getActiveViewRec();
    pushUndo();
    const label = byId("trace-label")?.value.trim() || "";
    const quad = makeQuadFromDrag(state.doorStart, state.cursorNorm, vrec?.registration?.corners);
    const rect = {
      ...(label ? { label } : {}),
      quad,
    };
    syncQuadBounds(rect);
    if (state.tracerTool === "window") {
      (vrec.windows ??= []).push(rect);
    } else {
      vrec.doors.push({
        room:byId("room").value.trim(), type:byId("door-type").value, panic:byId("panic").value, access:byId("access").value,
        ...rect,
      });
    }
    changedTrace(vrec);
    const b = getBuilding(state.selectedId);
    if (b) renderDirBar(b);
  }
  state.doorStart = null;
  drawTracer();
}

els.btnSave.addEventListener("click", () => saveToRepo(false));
els.inputImport.addEventListener("change", async (e) => {
  const f = e.target.files?.[0];
  if (!f) return;
  try {
    const imported=JSON.parse(await f.text());
    if (!imported?.buildings || typeof imported.buildings!=="object" || Array.isArray(imported.buildings)) throw Error();
    if (!confirm("Importare edifici e superfici? I dati degli edifici omonimi verranno sostituiti.")) return;
    state.annotations.buildings={...state.annotations.buildings,...imported.buildings};
    if (Array.isArray(imported.surfaces)) state.annotations.surfaces=imported.surfaces;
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

// --- Local-Only Photo Triage View ---
const triage = { open: false, items: [], filter: "pending", index: 0, busy: false };
const triageEls = {
  view: document.querySelector("#triage-view"),
  back: document.querySelector("#triage-back"),
  filters: document.querySelector("#triage-filters"),
  counter: document.querySelector("#triage-counter"),
  uploadInput: document.querySelector("#triage-upload-input"),
  uploadPano: document.querySelector("#triage-upload-pano"),
  img: document.querySelector("#triage-img"),
  empty: document.querySelector("#triage-empty"),
  emptyMsg: document.querySelector("#triage-empty-msg"),
  filename: document.querySelector("#triage-filename"),
  source: document.querySelector("#triage-source"),
  res: document.querySelector("#triage-res"),
  coords: document.querySelector("#triage-coords"),
  heading: document.querySelector("#triage-heading"),
  building: document.querySelector("#triage-building"),
  status: document.querySelector("#triage-status"),
  focusMap: document.querySelector("#triage-focus-map"),
  copyJson: document.querySelector("#triage-copy-json"),
  prev: document.querySelector("#triage-prev"),
  skip: document.querySelector("#triage-skip"),
  approve: document.querySelector("#triage-approve"),
  del: document.querySelector("#triage-delete"),
};

function updateTriageBadge(pendingCount) {
  if (!els.triageBadge) return;
  const n = pendingCount ?? triage.items.filter((it) => it.status === "pending").length;
  els.triageBadge.textContent = String(n);
  els.triageBadge.classList.toggle("hidden", !state.localMode || n <= 0);
}

async function refreshTriageBadge() {
  if (!state.localMode) return;
  try {
    const r = await fetch(`${state.apiBase}/api/local-photos`, { signal: AbortSignal.timeout(2500) });
    if (!r.ok) return;
    const res = await r.json();
    if (res.ok && res.counts) updateTriageBadge(res.counts.pending);
  } catch {
    // non-fatal
  }
}

function filteredTriageItems() {
  const f = triage.filter;
  if (f === "all") return triage.items;
  if (f === "pending" || f === "approved") return triage.items.filter((it) => it.status === f);
  return triage.items.filter((it) => it.scope === f);
}

function currentTriageItem() {
  const list = filteredTriageItems();
  if (!list.length) return null;
  triage.index = Math.min(Math.max(0, triage.index), list.length - 1);
  return list[triage.index];
}

function renderTriage() {
  if (!triage.open) return;
  updateTriageBadge();
  const list = filteredTriageItems();
  const item = currentTriageItem();
  triageEls.counter.textContent = list.length ? `${triage.index + 1} / ${list.length}` : "0 / 0";
  triageEls.filters?.querySelectorAll("[data-tfilter]").forEach((b) => {
    b.classList.toggle("active", b.dataset.tfilter === triage.filter);
  });

  const hasItem = Boolean(item);
  triageEls.prev.disabled = !hasItem || list.length <= 1 || triage.busy;
  triageEls.skip.disabled = !hasItem || list.length <= 1 || triage.busy;
  triageEls.approve.disabled = !hasItem || triage.busy;
  triageEls.del.disabled = !hasItem || triage.busy;
  triageEls.focusMap.disabled = !hasItem || (item.lat == null && !item.nearest_building);
  triageEls.copyJson.disabled = !hasItem;

  if (!item) {
    triageEls.img.classList.add("hidden");
    triageEls.img.removeAttribute("src");
    triageEls.empty.classList.remove("hidden");
    triageEls.emptyMsg.textContent =
      triage.filter === "pending"
        ? "Ottimo lavoro: nessuna foto da rivedere!"
        : "Nessuna foto in questo filtro.";
    triageEls.filename.textContent = "—";
    triageEls.source.textContent = "—";
    triageEls.res.textContent = "—";
    triageEls.res.classList.remove("warn");
    triageEls.coords.textContent = "—";
    triageEls.heading.textContent = "—";
    triageEls.building.textContent = "—";
    triageEls.status.textContent = "—";
    return;
  }

  triageEls.empty.classList.add("hidden");
  triageEls.img.classList.remove("hidden");
  triageEls.filename.textContent = item.filename || item.path;
  triageEls.source.textContent = `${item.is_pano ? "Panoramica 360°" : "Foto 2D (non 360°)"} · ${item.scope} · ${item.license || "—"}`;
  triageEls.res.textContent = "Caricamento...";
  triageEls.res.classList.remove("warn");
  triageEls.coords.textContent =
    item.lat != null && item.lon != null ? `${item.lat.toFixed(6)}, ${item.lon.toFixed(6)}` : "Assenti";
  triageEls.heading.textContent = item.compass_angle != null ? `${item.compass_angle}°` : (item.dir || "—");
  triageEls.building.textContent = item.nearest_building
    ? `${item.nearest_building.name} (${item.nearest_building.dist_m} m)`
    : "Nessuno nel raggio";
  triageEls.status.textContent = item.status === "approved" ? "Approvata" : "Da rivedere";
  triageEls.approve.textContent = item.status === "approved" ? "↺ Rimetti in coda (A)" : "✓ Va bene (A)";

  const url = `${state.apiBase}/api/photo/${encodeURIComponent(item.path)}`;
  triageEls.img.onload = () => {
    const w = triageEls.img.naturalWidth;
    const h = triageEls.img.naturalHeight;
    const low = w < 1024 || h < 576;
    triageEls.res.textContent = `${w} × ${h} px${low ? " · bassa risoluzione" : ""}`;
    triageEls.res.classList.toggle("warn", low);
  };
  triageEls.img.onerror = () => {
    triageEls.res.textContent = "Errore caricamento immagine";
    triageEls.res.classList.add("warn");
  };
  triageEls.img.src = url;
}

async function openTriage(jumpToId = null) {
  if (!state.localMode) return;
  if (state.tracerOpen) closeTracer();
  triage.open = true;
  triageEls.view.classList.remove("hidden");
  try {
    const r = await fetch(`${state.apiBase}/api/local-photos`);
    const res = await r.json();
    if (!r.ok || !res.ok) throw new Error(res.error || "Errore lettura foto locali");
    triage.items = res.items || [];
    if (jumpToId) {
      triage.filter = "all";
      const idx = filteredTriageItems().findIndex((it) => it.id === jumpToId);
      triage.index = idx >= 0 ? idx : 0;
    } else {
      triage.index = 0;
    }
    renderTriage();
  } catch (err) {
    toast(String(err.message || err));
  }
}

function closeTriage() {
  triage.open = false;
  triageEls.view.classList.add("hidden");
  triageEls.img.removeAttribute("src");
  drawMap();
}

async function decideTriage(action) {
  if (triage.busy) return;
  const item = currentTriageItem();
  if (!item) return;
  const finalAction = action === "approve" && item.status === "approved" ? "unapprove" : action;
  triage.busy = true;
  renderTriage();
  try {
    const r = await fetch(`${state.apiBase}/api/local-photos/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: finalAction, id: item.id, path: item.path, scope: item.scope }),
    });
    const res = await r.json();
    if (!r.ok || !res.ok) throw new Error(res.error || "Operazione fallita");
    if (finalAction === "delete") {
      triage.items = triage.items.filter((it) => it.id !== item.id);
      if (item.scope === "building" && item.building_id && item.dir) {
        if (state.localViews[item.building_id]) delete state.localViews[item.building_id][item.dir];
        const vrec = state.annotations.buildings?.[item.building_id]?.views?.[item.dir];
        if (vrec?.photo === item.path) delete vrec.photo;
      } else {
        for (const brec of Object.values(state.annotations.buildings || {})) {
          for (const vrec of Object.values(brec?.views || {})) {
            if (vrec?.photo === item.path) delete vrec.photo;
          }
        }
      }
      toast(`Eliminata ${item.filename}`);
    } else {
      item.status = res.status;
      if (finalAction === "approve" && triage.filter !== "pending") triage.index++;
      toast(finalAction === "approve" ? "Approvata" : "Rimessa in coda");
    }
  } catch (err) {
    toast(String(err.message || err));
  } finally {
    triage.busy = false;
    renderTriage();
  }
}

els.btnTriage?.addEventListener("click", () => openTriage());
triageEls.back?.addEventListener("click", closeTriage);
triageEls.filters?.querySelectorAll("[data-tfilter]").forEach((btn) => {
  btn.addEventListener("click", () => {
    triage.filter = btn.dataset.tfilter;
    triage.index = 0;
    renderTriage();
  });
});
triageEls.prev?.addEventListener("click", () => {
  const n = filteredTriageItems().length;
  if (n > 0) {
    triage.index = (triage.index - 1 + n) % n;
    renderTriage();
  }
});
triageEls.skip?.addEventListener("click", () => {
  const n = filteredTriageItems().length;
  if (n > 0) {
    triage.index = (triage.index + 1) % n;
    renderTriage();
  }
});
triageEls.approve?.addEventListener("click", () => decideTriage("approve"));
triageEls.del?.addEventListener("click", () => decideTriage("delete"));
triageEls.copyJson?.addEventListener("click", () => {
  const item = currentTriageItem();
  if (!item) return;
  copyText(JSON.stringify(item, null, 2), "JSON foto copiato");
});
triageEls.focusMap?.addEventListener("click", () => {
  const item = currentTriageItem();
  if (!item) return;
  const b = item.nearest_building ? getBuilding(item.nearest_building.id) : null;
  const lat = item.lat ?? b?.lat;
  const lon = item.lon ?? b?.lon;
  closeTriage();
  if (lat != null && lon != null) {
    state.view.cx = lon;
    state.view.cy = lat;
    state.view.scale = Math.max(state.view.scale, 220000);
  }
  if (b) openDrawer(b);
  else drawMap();
});
triageEls.uploadInput?.addEventListener("change", async (e) => {
  const files = [...(e.target.files || [])];
  e.target.value = "";
  if (!files.length || !state.localMode) return;
  const isPano = Boolean(triageEls.uploadPano?.checked);
  const selectedBldg = getBuilding(state.selectedId);
  let lastId = null;
  let count = 0;
  for (const file of files) {
    if (!file.type.startsWith("image/")) continue;
    try {
      const dataUrl = await asUrl(file);
      const r = await fetch(`${state.apiBase}/api/local-photos/upload`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          filename: file.name,
          data_url: dataUrl,
          is_pano: isPano,
          building_id: selectedBldg?.id || "",
          lat: selectedBldg?.lat ?? null,
          lon: selectedBldg?.lon ?? null,
        }),
      });
      const res = await r.json();
      if (!r.ok || !res.ok) throw new Error(res.error || "Upload fallito");
      lastId = res.item?.id || null;
      count++;
    } catch (err) {
      toast(String(err.message || err));
    }
  }
  if (count) {
    toast(`Caricate ${count} foto in locale`);
    await openTriage(lastId);
  }
});

window.addEventListener("keydown", (e) => {
  if (document.querySelector("#preview").open || byId("orbis").open) return;
  const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
  if (triage.open) {
    if (e.key === "Escape") return closeTriage();
    if (inInput) return;
    if (e.key === "ArrowLeft") return triageEls.prev.click();
    if (e.key === "ArrowRight" || e.code === "KeyS") return triageEls.skip.click();
    if (e.code === "KeyA" || e.key === "Enter") return decideTriage("approve");
    if (e.code === "KeyD" || e.key === "Delete") return decideTriage("delete");
    return;
  }
  if (state.tracerOpen && !inInput && state.tracerTool === "poly" && e.key === "Enter" && state.polyDraft.length >= 3) {
    e.preventDefault();
    finishPolyDraft();
    return;
  }
  if (state.tracerOpen && !inInput && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    performUndo();
    return;
  }
  if (!inInput && !state.tracerOpen && e.code === "KeyC" && !e.ctrlKey && !e.metaKey && !e.altKey) {
    copyCursorCoordsJson();
    return;
  }
  if (e.key === "Escape") {
    if (!els.contribModal.classList.contains("hidden")) {
      els.contribModal.classList.add("hidden");
    } else if (state.tracerOpen) {
      if (moreMenuEl?.open || byId("interior")?.open) closeTracerMenus();
      else if (state.polyDraft.length) { state.polyDraft = []; drawTracer(); }
      else if (galleryOpen) setGalleryOpen(false);
      else if (corners) { corners=null; alignmentStatus(); drawTracer(); }
      else if (state.lineStart) {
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
