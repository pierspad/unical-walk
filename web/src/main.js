import {createWalkCollision} from "./walk-collision.js";
import {reconstruction} from "./reconstruction.js";
import { MeshBVH, acceleratedRaycast } from "three-mesh-bvh";
import { loadingProgress, paint } from "./loading.js";
import "./styles.css";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/examples/jsm/loaders/DRACOLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

// --- DOM refs ---
const canvas = document.querySelector("#scene-canvas");
const presetListEl = document.querySelector("#preset-list");
const zoneListEl = document.querySelector("#zone-list");
const sunSlider = document.querySelector("#sun-slider");
const sunLabel = document.querySelector("#sun-label");
const sensSlider = document.querySelector("#sens-slider");
const sensLabel = document.querySelector("#sens-label");
const fovSlider = document.querySelector("#fov-slider");
const fovLabel = document.querySelector("#fov-label");
const fovPresetsEl = document.querySelector("#fov-presets");
const walkSpeedSlider = document.querySelector("#walk-speed-slider");
const walkSpeedLabel = document.querySelector("#walk-speed-label");
const runSpeedSlider = document.querySelector("#run-speed-slider");
const runSpeedLabel = document.querySelector("#run-speed-label");
const resetViewPrefsBtn = document.querySelector("#reset-view-prefs");
const btnSharePos = document.querySelector("#btn-share-pos");
const shareModal = document.querySelector("#share-modal");
const shareCloseBtn = document.querySelector("#share-close");
const shareCoordsEl = document.querySelector("#share-coords");
const shareCopy3dBtn = document.querySelector("#share-copy-3d");
const shareOpenOsm = document.querySelector("#share-open-osm");
const shareOpenGmaps = document.querySelector("#share-open-gmaps");
const shareCopyJsonBtn = document.querySelector("#share-copy-json");
const fpsPromptEl = document.querySelector("#fps-prompt");
const modeOminoBtn = document.querySelector("#mode-omino");
const modeCarBtn = document.querySelector("#mode-car");
const modeOrbitBtn = document.querySelector("#mode-orbit");
const modeHint = document.querySelector("#mode-hint");
const carTelemetry = document.querySelector("#car-telemetry");
const carSpeedEl = document.querySelector("#car-speed");
const ominoControls = document.querySelector("#omino-controls");
const viewLabelEl = document.querySelector("#view-label");
const toggleFpvBtn = document.querySelector("#toggle-fpv");
const lockPointerBtn = document.querySelector("#lock-pointer-btn");
const resetOminoBtn = document.querySelector("#reset-omino-btn");
const deckUpperBtn = document.querySelector("#deck-upper");
const deckLowerBtn = document.querySelector("#deck-lower");
const resetSpawnBtn = document.querySelector("#reset-spawn");
const statTris = document.querySelector("#stat-tris");
const statCalls = document.querySelector("#stat-calls");
const statFps = document.querySelector("#stat-fps");
const hudEl = document.querySelector("#hud");
const toggleHudBtn = document.querySelector("#toggle-hud");
const crosshairEl = document.querySelector("#crosshair");
const touchControlsEl = document.querySelector("#touch-controls");
const touchStickZone = document.querySelector("#touch-stick-zone");
const touchStickKnob = document.querySelector("#touch-stick-knob");
const touchJumpBtn = document.querySelector("#touch-jump");
const touchFpvBtn = document.querySelector("#touch-fpv");
const minimapWrap = document.querySelector("#minimap-wrap");
const minimapBackdrop = document.querySelector("#minimap-backdrop");
const minimap = document.querySelector("#minimap");
const mmCtx = minimap.getContext("2d");
const mmZoomBtn = document.querySelector("#mm-zoom-btn");
const mmExpandBtn = document.querySelector("#mm-expand-btn");

const HUD_MINUS_SVG = `<svg class="ico" viewBox="0 0 24 24"><path d="M5 12h14"/></svg>`;
const HUD_PLUS_SVG = `<svg class="ico" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>`;
const MM_EXPAND_SVG = `<svg class="ico sm" viewBox="0 0 24 24"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/></svg>`;
const MM_SHRINK_SVG = `<svg class="ico sm" viewBox="0 0 24 24"><path d="M4 14h6v6M20 10h-6V4M14 10l7-7M10 14l-7 7"/></svg>`;

function syncHudIcon() {
  toggleHudBtn.setAttribute("aria-expanded",String(!hudEl.classList.contains("collapsed")));
  toggleHudBtn.innerHTML = hudEl.classList.contains("collapsed") ? HUD_PLUS_SVG : HUD_MINUS_SVG;
}

// --- Mobile / touch detection ---
const isTouchOrMobile =
  window.innerWidth <= 768 ||
  (window.matchMedia && window.matchMedia("(pointer: coarse)").matches);

if (isTouchOrMobile) {
  hudEl.classList.add("collapsed");
}
syncHudIcon();

function toggleHudCollapse() {
  hudEl.classList.toggle("collapsed");
  syncHudIcon();
}
toggleHudBtn.addEventListener("click", toggleHudCollapse);

// --- Minimap pan, zoom & M-expand state ---
let mmZoom = 0.25;
let mmFollowPlayer = true;
let mmExpanded = false;
let mmCenter = { x: 0, z: 0, initialized: false };

function setMinimapExpanded(next) {
  mmExpanded = Boolean(next);
  minimapWrap?.classList.toggle("expanded", mmExpanded);
  minimapBackdrop?.classList.toggle("hidden", !mmExpanded);
  if (mmExpandBtn) mmExpandBtn.innerHTML = mmExpanded ? MM_SHRINK_SVG : MM_EXPAND_SVG;
  if (mmExpanded) {
    if (document.pointerLockElement === renderer.domElement) document.exitPointerLock?.();
    mmZoom = Math.max(mmZoom, 0.72);
    mmFollowPlayer = false;
  } else {
    mmZoom = 0.25;
    mmFollowPlayer = true;
  }
  updateMmBtnLabel();
  requestAnimationFrame(() => syncMinimapResolution());
}
mmExpandBtn?.addEventListener("click", (e) => {
  e.stopPropagation();
  setMinimapExpanded(!mmExpanded);
});
minimapBackdrop?.addEventListener("click", () => setMinimapExpanded(false));

function updateMmBtnLabel() {
  if (!mmZoomBtn) return;
  if (!mmFollowPlayer) mmZoomBtn.textContent = "Centra";
  else if (mmZoom < 0.85) mmZoomBtn.textContent = "Intera";
  else mmZoomBtn.textContent = "Vicino";
}
updateMmBtnLabel();

mmZoomBtn?.addEventListener("click", (e) => {
  e.stopPropagation();
  if (!mmFollowPlayer) {
    mmFollowPlayer = true;
    mmZoom = 0.25;
  } else if (mmZoom < 0.85) {
    mmZoom = 1.0;
  } else {
    mmZoom = 0.25;
  }
  updateMmBtnLabel();
});

// --- Fast Renderer ---
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.shadowMap.autoUpdate = false;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.06;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x88b4e3);
scene.fog = new THREE.FogExp2(0xb6cde5, 0.00046);

const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.45;
pmrem.dispose(); // Free temporary PMREM render targets immediately

// Mouse look sensitivity (persisted to localStorage)
let mouseSens = parseFloat(localStorage.getItem("unical_mouse_sens") || "1.0");
if (!Number.isFinite(mouseSens)) mouseSens = 1.0;
mouseSens = THREE.MathUtils.clamp(mouseSens,.2,3);
if (sensSlider && sensLabel) {
  sensSlider.value = String(mouseSens);
  sensLabel.textContent = `${mouseSens.toFixed(1)}×`;
  sensSlider.addEventListener("input", () => {
    mouseSens = parseFloat(sensSlider.value);
    sensLabel.textContent = `${mouseSens.toFixed(1)}×`;
    localStorage.setItem("unical_mouse_sens", String(mouseSens));
  });
}

const DEFAULT_FOV_H = 120;
const DEFAULT_WALK_SPEED = 8.0;
const DEFAULT_RUN_SPEED = 20.0;

function loadClampedNumber(key, fallback, min, max) {
  const raw = parseFloat(localStorage.getItem(key) || "");
  return THREE.MathUtils.clamp(Number.isFinite(raw) ? raw : fallback, min, max);
}

function horizontalToVerticalFov(fovHDeg, aspect) {
  const a = Math.max(0.4, aspect || 16 / 9);
  const vRad = 2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(fovHDeg) * 0.5) / a);
  return THREE.MathUtils.clamp(THREE.MathUtils.radToDeg(vRad), 25, 110);
}

let fovH = loadClampedNumber("unical_fov_h_v2", DEFAULT_FOV_H, 45, 120);
let walkSpeed = loadClampedNumber("unical_walk_speed_v2", DEFAULT_WALK_SPEED, 1.0, 15.0);
let runSpeed = loadClampedNumber("unical_run_speed_v2", DEFAULT_RUN_SPEED, 5.0, 35.0);

const camera = new THREE.PerspectiveCamera(
  horizontalToVerticalFov(fovH, window.innerWidth / window.innerHeight),
  window.innerWidth / window.innerHeight,
  0.12,
  6500
);

function applyFov(nextFovH, save = true) {
  fovH = THREE.MathUtils.clamp(Number.isFinite(nextFovH) ? nextFovH : DEFAULT_FOV_H, 45, 120);
  const fovV = horizontalToVerticalFov(fovH, camera.aspect);
  camera.fov = fovV;
  camera.updateProjectionMatrix();
  if (fovSlider) fovSlider.value = String(Math.round(fovH));
  if (fovLabel) fovLabel.textContent = `${Math.round(fovH)}° H (${Math.round(fovV)}° V)`;
  if (fovPresetsEl) {
    fovPresetsEl.querySelectorAll("[data-fov]").forEach((btn) => {
      btn.classList.toggle("active", Math.abs(parseFloat(btn.dataset.fov) - fovH) < 0.5);
    });
  }
  if (save) localStorage.setItem("unical_fov_h_v2", String(Math.round(fovH)));
}
applyFov(fovH, false);

fovSlider?.addEventListener("input", () => applyFov(parseFloat(fovSlider.value), true));
fovPresetsEl?.querySelectorAll("[data-fov]").forEach((btn) => {
  btn.addEventListener("click", () => applyFov(parseFloat(btn.dataset.fov), true));
});

function syncSpeedSliders() {
  if (walkSpeedSlider && walkSpeedLabel) {
    walkSpeedSlider.value = String(walkSpeed);
    walkSpeedLabel.textContent = `${walkSpeed.toFixed(1)} m/s`;
  }
  if (runSpeedSlider && runSpeedLabel) {
    runSpeedSlider.value = String(runSpeed);
    runSpeedLabel.textContent = `${runSpeed.toFixed(1)} m/s`;
  }
}
syncSpeedSliders();

walkSpeedSlider?.addEventListener("input", () => {
  walkSpeed = THREE.MathUtils.clamp(parseFloat(walkSpeedSlider.value), 1.0, 15.0);
  if (walkSpeedLabel) walkSpeedLabel.textContent = `${walkSpeed.toFixed(1)} m/s`;
  localStorage.setItem("unical_walk_speed_v2", String(walkSpeed));
});

runSpeedSlider?.addEventListener("input", () => {
  runSpeed = THREE.MathUtils.clamp(parseFloat(runSpeedSlider.value), 5.0, 35.0);
  if (runSpeedLabel) runSpeedLabel.textContent = `${runSpeed.toFixed(1)} m/s`;
  localStorage.setItem("unical_run_speed_v2", String(runSpeed));
});

resetViewPrefsBtn?.addEventListener("click", () => {
  applyFov(DEFAULT_FOV_H, true);
  walkSpeed = DEFAULT_WALK_SPEED;
  runSpeed = DEFAULT_RUN_SPEED;
  localStorage.setItem("unical_walk_speed_v2", String(walkSpeed));
  localStorage.setItem("unical_run_speed_v2", String(runSpeed));
  syncSpeedSliders();
  mouseSens = 1.0;
  localStorage.setItem("unical_mouse_sens", "1.0");
  if (sensSlider && sensLabel) {
    sensSlider.value = "1.0";
    sensLabel.textContent = "1.0×";
  }
});

const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;
orbit.dampingFactor = 0.06;
orbit.screenSpacePanning = true;
orbit.zoomToCursor = true;
orbit.maxDistance = 4800;
orbit.minDistance = 0.35;
orbit.maxPolarAngle = Math.PI * 0.495;
orbit.rotateSpeed = 0.85;
orbit.zoomSpeed = 1.65;
orbit.panSpeed = 1.25;
let orbitGlideTarget = null;
let orbitGlideCam = null;

// Lightweight gradient sky dome
const skyGeo = new THREE.SphereGeometry(2800, 16, 10);
const skyMat = new THREE.ShaderMaterial({
  side: THREE.BackSide,
  depthWrite: false,
  uniforms: {
    topColor: { value: new THREE.Color(0x3a73ba) },
    horizonColor: { value: new THREE.Color(0xd2e3f4) },
  },
  vertexShader: `
    varying vec3 vWorldPos;
    void main() {
      vec4 wp = modelMatrix * vec4(position, 1.0);
      vWorldPos = wp.xyz;
      gl_Position = projectionMatrix * viewMatrix * wp;
    }
  `,
  fragmentShader: `
    uniform vec3 topColor;
    uniform vec3 horizonColor;
    varying vec3 vWorldPos;
    void main() {
      float h = normalize(vWorldPos).y;
      float t = pow(max(h, 0.0), 0.55);
      gl_FragColor = vec4(mix(horizonColor, topColor, t), 1.0);
    }
  `,
});
scene.add(new THREE.Mesh(skyGeo, skyMat));

// --- Lighting ---
const hemiLight = new THREE.HemisphereLight(0xd2e6ff, 0x6c7a5a, 0.88);
scene.add(hemiLight);

const sunLight = new THREE.DirectionalLight(0xfff2dc, 2.75);
sunLight.castShadow = true;
sunLight.shadow.mapSize.set(1024, 1024);
sunLight.shadow.camera.near = 20;
sunLight.shadow.camera.far = 900;
const SHADOW_HALF = 150;
sunLight.shadow.camera.left = -SHADOW_HALF;
sunLight.shadow.camera.right = SHADOW_HALF;
sunLight.shadow.camera.top = SHADOW_HALF;
sunLight.shadow.camera.bottom = -SHADOW_HALF;
sunLight.shadow.bias = -0.0005;
sunLight.shadow.normalBias = 0.22;
scene.add(sunLight);
scene.add(sunLight.target);

const sunDir = new THREE.Vector3(0.6, 0.7, 0.4).normalize();
const lastShadowCenter = new THREE.Vector3(99999, 0, 99999);

function refreshShadow(center, force = false) {
  if (!renderer.shadowMap.enabled) return;
  if (!force && lastShadowCenter.distanceToSquared(center) < 28 * 28) return;
  lastShadowCenter.copy(center);
  sunLight.target.position.copy(center);
  sunLight.position.copy(center).addScaledVector(sunDir, 380);
  sunLight.target.updateMatrixWorld();
  renderer.shadowMap.needsUpdate = true;
}

function updateSun(hourFloat) {
  const h = Math.floor(hourFloat);
  const m = Math.round((hourFloat - h) * 60);
  sunLabel.textContent = `${String(h).padStart(2, "0")}:${String(m === 60 ? 0 : m).padStart(2, "0")}`;
  const t = (hourFloat - 6.0) / 14.0;
  const elevDeg = Math.max(6, Math.sin(Math.min(1, Math.max(0, t)) * Math.PI) * 62);
  const azDeg = 95 + t * 185;
  sunDir.setFromSphericalCoords(1, THREE.MathUtils.degToRad(90 - elevDeg), THREE.MathUtils.degToRad(azDeg)).normalize();
  const warmth = THREE.MathUtils.clamp((elevDeg - 6) / 30, 0, 1);
  sunLight.color.setRGB(1.0, 0.74 + warmth * 0.23, 0.50 + warmth * 0.40);
  sunLight.intensity = 1.2 + warmth * 1.9;
  hemiLight.intensity = 0.52 + warmth * 0.36;
  skyMat.uniforms.horizonColor.value.setRGB(0.84 - (1 - warmth) * 0.04, 0.72 + warmth * 0.16, 0.65 + warmth * 0.29);
  skyMat.uniforms.topColor.value.setRGB(0.18 + warmth * 0.06, 0.30 + warmth * 0.16, 0.50 + warmth * 0.23);
  scene.fog.color.copy(skyMat.uniforms.horizonColor.value);
  refreshShadow(lastShadowCenter.x > 9000 ? new THREE.Vector3() : lastShadowCenter, true);
}
sunSlider.addEventListener("input", () => updateSun(parseFloat(sunSlider.value)));
updateSun(parseFloat(sunSlider.value));

// --- Animated 3D Instanced Grass ---
let grassMesh = null;
let currentQuality = "med";
const grassUniforms = { uTime: { value: 0 } };

function pointInPoly2D(x, z, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], zi = poly[i][1];
    const xj = poly[j][0], zj = poly[j][1];
    if ((zi > z) !== (zj > z) && x < ((xj - xi) * (z - zi)) / (zj - zi + 1e-8) + xi) {
      inside = !inside;
    }
  }
  return inside;
}

function buildInstancedGrass(zones) {
  if (!zones || !zones.length || !terrainMeshes.length) return;
  if (grassMesh) {
    scene.remove(grassMesh);
    grassMesh.geometry.dispose();
    grassMesh.material.dispose();
    grassMesh = null;
  }

  // Single crossed-quad tuft (4 triangles total)
  const positions = new Float32Array([
    -0.18, 0.0, 0.0,   0.18, 0.0, 0.0,   0.04, 0.42, 0.03,
    -0.18, 0.0, 0.0,   0.04, 0.42, 0.03, -0.05, 0.44, -0.02,
     0.0, 0.0, -0.18,  0.0, 0.0, 0.18,   -0.02, 0.40, 0.04,
     0.0, 0.0, -0.18, -0.02, 0.40, 0.04,  0.03, 0.45, -0.05,
  ]);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.computeVertexNormals();

  const mat = new THREE.MeshLambertMaterial({
    color: 0xffffff,
    side: THREE.DoubleSide,
  });
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uTime = grassUniforms.uTime;
    shader.vertexShader = `uniform float uTime;\n` + shader.vertexShader;
    shader.vertexShader = shader.vertexShader.replace(
      "#include <begin_vertex>",
      `#include <begin_vertex>
       float hFrac = clamp(position.y / 0.45, 0.0, 1.0);
       float sway = sin(uTime * 1.9 + instanceMatrix[3].x * 0.18 + instanceMatrix[3].z * 0.14) * 0.085;
       transformed.x += sway * hFrac * hFrac;
       transformed.z += sway * 0.45 * hFrac * hFrac;`
    );
  };

  // Weighted sample points favoring priority 1 (UNICAL South Lawn) & priority 2 (near bridge)
  const MAX_TUFTS = 6500;
  const pts = [];
  const tempRay = new THREE.Raycaster();
  tempRay.firstHitOnly = true;
  const tempOrig = new THREE.Vector3();
  const tempDown = new THREE.Vector3(0, -1, 0);

  let seed = 1337;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };

  const ordered = [...zones].sort((a, b) => (a.priority || 3) - (b.priority || 3));
  for (const z of ordered) {
    if (pts.length >= MAX_TUFTS) break;
    const poly = z.polygon;
    if (!poly || poly.length < 3) continue;
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (const [px, pz] of poly) {
      if (px < x0) x0 = px;
      if (px > x1) x1 = px;
      if (pz < z0) z0 = pz;
      if (pz > z1) z1 = pz;
    }
    const target = z.priority === 1 ? 1400 : z.priority === 2 ? 420 : 180;
    let placed = 0;
    let tries = 0;
    while (placed < target && tries < target * 4 && pts.length < MAX_TUFTS) {
      tries++;
      const gx = x0 + rand() * (x1 - x0);
      const gz = z0 + rand() * (z1 - z0);
      if (!pointInPoly2D(gx, gz, poly)) continue;
      tempOrig.set(gx, 220, gz);
      tempRay.set(tempOrig, tempDown);
      tempRay.far = 320;
      const hits = tempRay.intersectObjects(terrainMeshes, false);
      if (!hits.length) continue;
      pts.push({
        x: gx,
        y: hits[0].point.y - 0.03,
        z: gz,
        s: 0.72 + rand() * 0.92,
        ry: rand() * Math.PI * 2,
        shade: rand(),
      });
      placed++;
    }
  }

  if (!pts.length) return;
  grassMesh = new THREE.InstancedMesh(geo, mat, pts.length);
  grassMesh.castShadow = false;
  grassMesh.receiveShadow = false;
  grassMesh.frustumCulled = false;

  const dummy = new THREE.Object3D();
  const col = new THREE.Color();
  for (let i = 0; i < pts.length; i++) {
    const p = pts[i];
    dummy.position.set(p.x, p.y, p.z);
    dummy.rotation.set(0, p.ry, 0);
    dummy.scale.set(p.s, p.s * (0.75 + p.shade * 0.5), p.s);
    dummy.updateMatrix();
    grassMesh.setMatrixAt(i, dummy.matrix);
    col.setRGB(
      0.20 + p.shade * 0.14,
      0.42 + p.shade * 0.18,
      0.11 + p.shade * 0.08
    );
    grassMesh.setColorAt(i, col);
  }
  grassMesh.instanceMatrix.needsUpdate = true;
  if (grassMesh.instanceColor) grassMesh.instanceColor.needsUpdate = true;
  grassMesh.visible = currentQuality !== "low";
  scene.add(grassMesh);
}

// --- Spatial Chunked THREE.LOD + InstancedMesh Tree System ---
let treesRootGroup = null;
const treeLodNodes = [];

function buildSpatialLodTrees(root, treeInstances) {
  if (!treeInstances || !treeInstances.length) return null;
  const protoNames = [
    ["Proto_Tree_Oak_LOD0", "Proto_Tree_Oak_LOD1"],
    ["Proto_Tree_Pine_LOD0", "Proto_Tree_Pine_LOD1"],
    ["Proto_Tree_Cypress_LOD0", "Proto_Tree_Cypress_LOD1"],
  ];

  function extractParts(name) {
    const obj = root.getObjectByName(name);
    if (!obj) return [];
    const parts = [];
    if (obj.isMesh) {
      parts.push({ geo: obj.geometry, mat: obj.material });
    } else {
      obj.traverse((c) => {
        if (c.isMesh) parts.push({ geo: c.geometry, mat: c.material });
      });
    }
    obj.visible = false;
    return parts;
  }

  const protos = protoNames.map(([n0, n1]) => ({
    lod0: extractParts(n0),
    lod1: extractParts(n1),
  }));
  if (protos.every((p) => !p.lod0.length && !p.lod1.length)) return null;

  // Partition 650 instances into 140m x 140m spatial chunks for frustum + LOD culling
  const CHUNK = 140;
  const cells = new Map();
  for (const inst of treeInstances) {
    const [tx, ty, tz, yaw, scale, kindIdx] = inst;
    const cx = Math.floor(tx / CHUNK);
    const cz = Math.floor(tz / CHUNK);
    const key = `${cx}_${cz}`;
    if (!cells.has(key)) cells.set(key, { cx: (cx + 0.5) * CHUNK, cz: (cz + 0.5) * CHUNK, items: [] });
    cells.get(key).items.push({ tx, ty, tz, yaw, scale, kindIdx });
  }

  const group = new THREE.Group();
  group.name = "UniCal_Trees_LOD";
  treeLodNodes.length = 0;

  const dummy = new THREE.Object3D();
  const tint = new THREE.Color();
  const lodDist = currentQuality === "low" ? 120 : 175;

  for (const cell of cells.values()) {
    const lod = new THREE.LOD();
    const avgY = cell.items.reduce((acc, it) => acc + it.ty, 0) / cell.items.length;
    lod.position.set(cell.cx, avgY, cell.cz);

    const g0 = new THREE.Group();
    const g1 = new THREE.Group();

    // Group items inside this cell by tree species
    const byKind = [[], [], []];
    for (const it of cell.items) {
      byKind[Math.min(2, Math.max(0, it.kindIdx | 0))].push(it);
    }

    for (let k = 0; k < 3; k++) {
      const list = byKind[k];
      if (!list.length) continue;
      const p0 = protos[k].lod0;
      const p1 = protos[k].lod1.length ? protos[k].lod1 : p0;

      const makeBatch = (parts, targetGroup) => {
        for (const { geo, mat } of parts) {
          const im = new THREE.InstancedMesh(geo, mat, list.length);
          im.castShadow = false;
          im.receiveShadow = false;
          for (let i = 0; i < list.length; i++) {
            const it = list[i];
            dummy.position.set(it.tx - cell.cx, it.ty - avgY, it.tz - cell.cz);
            dummy.rotation.set(0, it.yaw, 0);
            dummy.scale.setScalar(it.scale);
            dummy.updateMatrix();
            im.setMatrixAt(i, dummy.matrix);
            const v = 0.88 + ((i * 37 + Math.abs(Math.round(it.tx))) % 25) * 0.01;
            tint.setRGB(v, v, v);
            im.setColorAt(i, tint);
          }
          im.instanceMatrix.needsUpdate = true;
          if (im.instanceColor) im.instanceColor.needsUpdate = true;
          targetGroup.add(im);
        }
      };
      makeBatch(p0, g0);
      makeBatch(p1, g1);
    }

    lod.addLevel(g0, 0);
    lod.addLevel(g1, lodDist);
    group.add(lod);
    treeLodNodes.push(lod);
  }

  scene.add(group);
  treesRootGroup = group;
  return group;
}

// Quality presets
function setQuality(q) {
  currentQuality = q;
  document.querySelectorAll("[data-q]").forEach((b) => b.classList.toggle("active", b.dataset.q === q));
  if (grassMesh) grassMesh.visible = q !== "low";
  const nextLodDist = q === "low" ? 110 : q === "high" ? 240 : 175;
  for (const lod of treeLodNodes) {
    if (lod.levels[1]) lod.levels[1].distance = nextLodDist;
  }
  camera.far = q === "low" ? 3800 : 6500;
  camera.updateProjectionMatrix();
  if (q === "low") {
    renderer.setPixelRatio(1.0);
    renderer.shadowMap.enabled = false;
  } else if (q === "med") {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25));
    renderer.shadowMap.enabled = true;
    sunLight.shadow.mapSize.set(1024, 1024);
    sunLight.shadow.map?.dispose();
    sunLight.shadow.map = null;
    refreshShadow(lastShadowCenter, true);
  } else {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
    renderer.shadowMap.enabled = true;
    sunLight.shadow.mapSize.set(2048, 2048);
    sunLight.shadow.map?.dispose();
    sunLight.shadow.map = null;
    refreshShadow(lastShadowCenter, true);
  }
}
document.querySelectorAll("[data-q]").forEach((b) => b.addEventListener("click", () => setQuality(b.dataset.q)));

// --- Realistic Articulated 3D Omino (~1.76 m university student) ---
function createOmino() {
  const root = new THREE.Group();
  const body = new THREE.Group();
  const torsoPivot = new THREE.Group();
  torsoPivot.position.set(0, 0.90, 0);
  body.add(torsoPivot);
  root.add(body);

  const skinMat = new THREE.MeshStandardMaterial({ color: 0xe6b492, roughness: 0.58 });
  const hairMat = new THREE.MeshStandardMaterial({ color: 0x241a13, roughness: 0.82 });
  const hoodieMat = new THREE.MeshStandardMaterial({ color: 0xb84a39, roughness: 0.76 }); // UniCal terracotta
  const hoodieDark = new THREE.MeshStandardMaterial({ color: 0x913627, roughness: 0.80 });
  const shirtMat = new THREE.MeshStandardMaterial({ color: 0xeaeef2, roughness: 0.85 });
  const jeansMat = new THREE.MeshStandardMaterial({ color: 0x243347, roughness: 0.86 });
  const shoeMat = new THREE.MeshStandardMaterial({ color: 0x20242c, roughness: 0.68 });
  const soleMat = new THREE.MeshStandardMaterial({ color: 0xecedeb, roughness: 0.75 });
  const packMat = new THREE.MeshStandardMaterial({ color: 0x262b33, roughness: 0.78 });
  const strapMat = new THREE.MeshStandardMaterial({ color: 0x1a1e24, roughness: 0.84 });
  const eyeMat = new THREE.MeshBasicMaterial({ color: 0x15181c });

  // Pelvis / hips
  const pelvis = new THREE.Mesh(new THREE.CapsuleGeometry(0.115, 0.10, 6, 12), jeansMat);
  pelvis.rotation.z = Math.PI / 2;
  pelvis.scale.set(1.0, 1.0, 0.78);
  pelvis.position.set(0, 0.89, 0);
  body.add(pelvis);

  // Upper torso (relative to torsoPivot at y=0.90)
  const chest = new THREE.Mesh(new THREE.CapsuleGeometry(0.155, 0.24, 8, 16), hoodieMat);
  chest.scale.set(1.14, 1.0, 0.74);
  chest.position.set(0, 0.27, 0);
  torsoPivot.add(chest);

  // Subtle shoulders bridge for believable human silhouette
  const shoulders = new THREE.Mesh(new THREE.CapsuleGeometry(0.068, 0.30, 6, 12), hoodieMat);
  shoulders.rotation.z = Math.PI / 2;
  shoulders.position.set(0, 0.44, 0);
  torsoPivot.add(shoulders);

  // Collar + white undershirt accent + hood
  const collar = new THREE.Mesh(new THREE.TorusGeometry(0.092, 0.022, 8, 16), shirtMat);
  collar.rotation.x = Math.PI * 0.48;
  collar.position.set(0, 0.49, 0.01);
  torsoPivot.add(collar);
  const hood = new THREE.Mesh(new THREE.TorusGeometry(0.118, 0.038, 8, 14), hoodieDark);
  hood.rotation.x = Math.PI * 0.42;
  hood.position.set(0, 0.48, -0.045);
  torsoPivot.add(hood);

  // University backpack + shoulder straps (-Z is back)
  const pack = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.35, 0.13), packMat);
  pack.position.set(0, 0.27, -0.17);
  const packPocket = new THREE.Mesh(new THREE.BoxGeometry(0.20, 0.13, 0.045), hoodieDark);
  packPocket.position.set(0, 0.18, -0.245);
  torsoPivot.add(pack, packPocket);
  for (const sx of [-0.115, 0.115]) {
    const strap = new THREE.Mesh(new THREE.BoxGeometry(0.038, 0.34, 0.022), strapMat);
    strap.position.set(sx, 0.30, 0.108);
    strap.rotation.x = -0.08;
    torsoPivot.add(strap);
  }

  // Neck & sculpted oval head
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.060, 0.10, 12), skinMat);
  neck.position.set(0, 0.54, 0);
  torsoPivot.add(neck);

  const headPivot = new THREE.Group();
  headPivot.position.set(0, 0.69, 0.005);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.115, 18, 16), skinMat);
  head.scale.set(0.90, 1.12, 0.98);
  headPivot.add(head);

  const hair = new THREE.Mesh(
    new THREE.SphereGeometry(0.120, 18, 14, 0, Math.PI * 2, 0, Math.PI * 0.58),
    hairMat
  );
  hair.scale.set(0.94, 1.12, 1.03);
  hair.position.set(0, 0.015, -0.014);
  headPivot.add(hair);

  // Subtle nose bridge (+Z forward)
  const nose = new THREE.Mesh(new THREE.CapsuleGeometry(0.013, 0.026, 4, 6), skinMat);
  nose.position.set(0, -0.005, 0.112);
  nose.rotation.x = -0.22;
  headPivot.add(nose);

  for (const sx of [-1, 1]) {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.022, 8, 8), skinMat);
    ear.scale.set(0.65, 1.1, 0.85);
    ear.position.set(sx * 0.104, -0.008, -0.005);
    headPivot.add(ear);

    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.012, 8, 8), eyeMat);
    eye.position.set(sx * 0.038, 0.018, 0.102);
    headPivot.add(eye);

    const brow = new THREE.Mesh(new THREE.BoxGeometry(0.032, 0.008, 0.008), hairMat);
    brow.position.set(sx * 0.038, 0.042, 0.103);
    headPivot.add(brow);
  }
  torsoPivot.add(headPivot);

  function makeLeg(sideX) {
    const hip = new THREE.Group();
    hip.position.set(sideX, 0.86, 0);
    const thigh = new THREE.Mesh(new THREE.CapsuleGeometry(0.072, 0.28, 6, 12), jeansMat);
    thigh.position.y = -0.20;
    hip.add(thigh);

    const knee = new THREE.Group();
    knee.position.set(0, -0.40, 0);
    const shin = new THREE.Mesh(new THREE.CapsuleGeometry(0.054, 0.27, 6, 12), jeansMat);
    shin.position.y = -0.19;
    knee.add(shin);

    const ankle = new THREE.Group();
    ankle.position.set(0, -0.40, 0);
    const shoeUpper = new THREE.Mesh(new THREE.BoxGeometry(0.098, 0.068, 0.20), shoeMat);
    shoeUpper.position.set(0, -0.005, 0.042);
    const toe = new THREE.Mesh(new THREE.SphereGeometry(0.048, 10, 8), shoeMat);
    toe.scale.set(1.0, 0.72, 1.15);
    toe.position.set(0, -0.014, 0.125);
    const sole = new THREE.Mesh(new THREE.BoxGeometry(0.106, 0.026, 0.245), soleMat);
    sole.position.set(0, -0.044, 0.048);
    ankle.add(shoeUpper, toe, sole);

    knee.add(ankle);
    hip.add(knee);
    body.add(hip);
    return { hip, knee, ankle };
  }

  function makeArm(sideX) {
    const shoulder = new THREE.Group();
    shoulder.position.set(sideX, 0.43, 0);
    const upper = new THREE.Mesh(new THREE.CapsuleGeometry(0.048, 0.20, 6, 10), hoodieMat);
    upper.position.y = -0.135;
    shoulder.add(upper);

    const elbow = new THREE.Group();
    elbow.position.set(0, -0.27, 0);
    const forearm = new THREE.Mesh(new THREE.CapsuleGeometry(0.039, 0.19, 6, 10), hoodieMat);
    forearm.position.y = -0.115;
    const cuff = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.034, 0.035, 10), hoodieDark);
    cuff.position.y = -0.22;
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.035, 8, 8), skinMat);
    hand.scale.set(0.88, 1.15, 0.72);
    hand.position.y = -0.265;
    elbow.add(forearm, cuff, hand);

    shoulder.add(elbow);
    torsoPivot.add(shoulder);
    return { shoulder, elbow };
  }

  const legL = makeLeg(-0.095);
  const legR = makeLeg(0.095);
  const armL = makeArm(-0.225);
  const armR = makeArm(0.225);

  root.traverse((m) => {
    if (m.isMesh) m.castShadow = true;
  });
  root.userData = { body, torsoPivot, headPivot, legL, legR, armL, armR, walkPhase: 0, idlePhase: 0 };
  return root;
}

// --- Detailed European 5-Door Hatchback (~4.25 × 1.82 × 1.48 m) ---
function createCar() {
  const g = new THREE.Group();
  const bodyRoot = new THREE.Group();
  g.add(bodyRoot);

  const paintMat = new THREE.MeshStandardMaterial({ color: 0xb64233, roughness: 0.24, metalness: 0.55 });
  const trimMat = new THREE.MeshStandardMaterial({ color: 0x1c2026, roughness: 0.70, metalness: 0.18 });
  const glassMat = new THREE.MeshStandardMaterial({ color: 0x182534, roughness: 0.06, metalness: 0.88 });
  const tireMat = new THREE.MeshStandardMaterial({ color: 0x191b1f, roughness: 0.88 });
  const alloyMat = new THREE.MeshStandardMaterial({ color: 0xcbd2da, roughness: 0.24, metalness: 0.82 });
  const brakeMat = new THREE.MeshStandardMaterial({ color: 0x5d646e, roughness: 0.45, metalness: 0.65 });
  const plateMat = new THREE.MeshStandardMaterial({ color: 0xf4f6f8, roughness: 0.45 });
  const headMat = new THREE.MeshBasicMaterial({ color: 0xfff8dc });
  const tailMat = new THREE.MeshBasicMaterial({ color: 0xe62e2d });

  // Lower body shell
  const lower = new THREE.Mesh(new THREE.BoxGeometry(1.80, 0.52, 4.18), paintMat);
  lower.position.set(0, 0.58, 0);
  bodyRoot.add(lower);

  // Dark side skirts & lower bumpers
  const skirt = new THREE.Mesh(new THREE.BoxGeometry(1.83, 0.12, 4.24), trimMat);
  skirt.position.set(0, 0.34, 0);
  bodyRoot.add(skirt);

  // Sculpted sloped hood (+Z is front)
  const hood = new THREE.Mesh(new THREE.BoxGeometry(1.74, 0.16, 1.24), paintMat);
  hood.position.set(0, 0.84, 1.38);
  hood.rotation.x = 0.095;
  bodyRoot.add(hood);

  // Front grille, intake & license plates
  const grille = new THREE.Mesh(new THREE.BoxGeometry(1.06, 0.22, 0.06), trimMat);
  grille.position.set(0, 0.54, 2.11);
  const fPlate = new THREE.Mesh(new THREE.BoxGeometry(0.50, 0.11, 0.03), plateMat);
  fPlate.position.set(0, 0.42, 2.13);
  const rPlate = new THREE.Mesh(new THREE.BoxGeometry(0.50, 0.11, 0.03), plateMat);
  rPlate.position.set(0, 0.50, -2.12);
  bodyRoot.add(grille, fPlate, rPlate);

  // Tapered glazed cabin + A/B/C pillars + roof
  const cabinShape = new THREE.Shape();
  cabinShape.moveTo(-1.45, 0.0);   // rear hatch bottom
  cabinShape.lineTo(0.82, 0.0);    // windshield bottom
  cabinShape.lineTo(0.20, 0.56);   // windshield top
  cabinShape.lineTo(-1.12, 0.56);  // roofline end
  cabinShape.closePath();
  const cabinGeo = new THREE.ExtrudeGeometry(cabinShape, { depth: 1.48, bevelEnabled: true, bevelThickness: 0.04, bevelSize: 0.03, bevelSegments: 2 });
  cabinGeo.center();
  // Rotate so shape X runs along +Z (windshield forward!) and extrusion depth runs along X
  cabinGeo.rotateY(-Math.PI / 2);
  const cabin = new THREE.Mesh(cabinGeo, glassMat);
  cabin.position.set(0, 1.12, -0.32);
  bodyRoot.add(cabin);

  // Painted roof cap & spoiler
  const roof = new THREE.Mesh(new THREE.BoxGeometry(1.48, 0.065, 1.46), paintMat);
  roof.position.set(0, 1.425, -0.42);
  const spoiler = new THREE.Mesh(new THREE.BoxGeometry(1.42, 0.055, 0.22), trimMat);
  spoiler.position.set(0, 1.41, -1.20);
  bodyRoot.add(roof, spoiler);

  // B-pillars & door handles
  for (const sx of [-1, 1]) {
    const bPillar = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.52, 0.09), trimMat);
    bPillar.position.set(sx * 0.77, 1.13, -0.26);
    bodyRoot.add(bPillar);

    // Side mirrors
    const mirrorArm = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.04, 0.06), trimMat);
    mirrorArm.position.set(sx * 0.90, 0.92, 0.62);
    const mirrorCap = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.11, 0.12), paintMat);
    mirrorCap.position.set(sx * 0.98, 0.94, 0.59);
    bodyRoot.add(mirrorArm, mirrorCap);

    // Recessed LED headlights & rear light clusters
    const hl = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.10, 0.08), headMat);
    hl.position.set(sx * 0.62, 0.72, 2.09);
    bodyRoot.add(hl);

    const tl = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.11, 0.08), tailMat);
    tl.position.set(sx * 0.60, 0.78, -2.09);
    bodyRoot.add(tl);
  }
  // Full-width subtle LED tail bar
  const tailBar = new THREE.Mesh(new THREE.BoxGeometry(1.18, 0.035, 0.05), tailMat);
  tailBar.position.set(0, 0.79, -2.105);
  bodyRoot.add(tailBar);

  // 4 detailed alloy wheels with tires, brake discs, and 5 spokes (front pair steers!)
  const tireGeo = new THREE.CylinderGeometry(0.34, 0.34, 0.23, 22);
  tireGeo.rotateZ(Math.PI / 2);
  const rimGeo = new THREE.CylinderGeometry(0.22, 0.22, 0.24, 18);
  rimGeo.rotateZ(Math.PI / 2);
  const discGeo = new THREE.CylinderGeometry(0.16, 0.16, 0.18, 16);
  discGeo.rotateZ(Math.PI / 2);
  const spokeGeo = new THREE.BoxGeometry(0.25, 0.36, 0.045);

  const wheels = [];
  const frontPivots = [];
  for (const [wx, wz, isFront] of [[-0.86, 1.32, true], [0.86, 1.32, true], [-0.86, -1.30, false], [0.86, -1.30, false]]) {
    const steerPivot = new THREE.Group();
    steerPivot.position.set(wx, 0.34, wz);
    const spinGroup = new THREE.Group();
    const tire = new THREE.Mesh(tireGeo, tireMat);
    const disc = new THREE.Mesh(discGeo, brakeMat);
    const rim = new THREE.Mesh(rimGeo, trimMat);
    spinGroup.add(tire, disc, rim);
    for (let k = 0; k < 5; k++) {
      const sp = new THREE.Mesh(spokeGeo, alloyMat);
      sp.rotation.x = (k * Math.PI) / 5;
      spinGroup.add(sp);
    }
    steerPivot.add(spinGroup);
    g.add(steerPivot);
    wheels.push(spinGroup);
    if (isFront) frontPivots.push(steerPivot);
  }

  g.traverse((m) => {
    if (m.isMesh) m.castShadow = true;
  });
  g.userData = { bodyRoot, wheels, frontPivots, steerVisual: 0, rollVisual: 0 };
  return g;
}

const omino = createOmino();
scene.add(omino);
const car = createCar();
car.visible = false;
scene.add(car);

// Pulsing click-to-walk target marker
const markerRing = new THREE.Mesh(
  new THREE.RingGeometry(0.55, 0.9, 28),
  new THREE.MeshBasicMaterial({ color: 0xffd166, side: THREE.DoubleSide, transparent: true, opacity: 0.9 })
);
markerRing.rotation.x = -Math.PI / 2;
markerRing.visible = false;
scene.add(markerRing);

// --- State ---
let mode = "omino"; // 'omino' | 'car' | 'orbit'
let fpv = true; // 1st person DEFAULT!
let walkableMeshes = [];
let terrainMeshes = [];
let manifest = null;
const raycaster = new THREE.Raycaster();
raycaster.firstHitOnly = true;
const _rayOrigin = new THREE.Vector3();
const _downDir = new THREE.Vector3(0, -1, 0);
const _upDir = new THREE.Vector3(0, 1, 0);

const ominoState = {
  pos: new THREE.Vector3(0, 25, 0),
  vel: new THREE.Vector3(0, 0, 0), // smooth horizontal velocity!
  yaw: 0,
  velY: 0,
  grounded: true,
  camYaw: 0,
  camPitch: 0.02, // level horizon in FPV
  targetCamYaw: 0,
  targetCamPitch: 0.02,
  smoothEyeY: 26.68,
  camDist: 7.5,
  targetWalk: null,
  bobPhase: 0,
};

const carState = {
  pos: new THREE.Vector3(35, 10, 0),
  yaw: 0,
  speed: 0,
  pitch: 0,
  camYawOffset: 0,
  targetCamYawOffset: 0,
};

// Touch joystick state
const touchStick = { active: false, id: null, dx: 0, dy: 0, sprint: false };
let touchJumpQueued = false;

let currentDeck = "upper"; // 'upper' (Ponte Scoperto) | 'lower' (Ponte Coperto)
function syncDeckButtons(level) {
  currentDeck = level;
  deckUpperBtn?.classList.toggle("active", level === "upper");
  deckLowerBtn?.classList.toggle("active", level === "lower");
}

function ceilingHeightAt(x, y, z, maxDist = 6.0) {
  if (!walkableMeshes.length) return null;
  _rayOrigin.set(x, y + 0.45, z);
  raycaster.set(_rayOrigin, _upDir);
  raycaster.near = 0.05;
  raycaster.far = maxDist;
  const hits = raycaster.intersectObjects(walkableMeshes, false);
  return hits.length ? hits[0].point.y : null;
}

function groundHeightAt(x, z, fromY = 260) {
  if (!walkableMeshes.length) return null;
  _rayOrigin.set(x, fromY, z);
  raycaster.set(_rayOrigin, _downDir);
  raycaster.near = 0.01;
  raycaster.far = Math.max(80, fromY + 120);
  const hits = raycaster.intersectObjects(walkableMeshes, false);
  return hits.length ? hits[0].point.y : null;
}

function deckAt(pos) {
  if (!manifest?.deck_profile) return null;
  const {start, end} = manifest.bridge_spine_gltf;
  const dx = end[0]-start[0], dz = end[2]-start[2];
  const len = Math.hypot(dx, dz);
  const x = pos.x-start[0], z = pos.z-start[2];
  const s = (x*dx+z*dz)/len;
  const lateral = (z*dx-x*dz)/len;
  if (s < 0 || s > len || Math.abs(lateral) > manifest.deck_width/2) return null;
  const rows = manifest.deck_profile;
  const i = rows.findIndex(row => row[0] >= s);
  if (i < 0) return null;
  const [s0,h0,g0] = rows[Math.max(0,i-1)], [s1,h1,g1] = rows[i];
  const upper = THREE.MathUtils.lerp(h0,h1,(s-s0)/(s1-s0 || 1));
  const drop = manifest.deck_drop;
  const lower = s >= 61 && Math.min(h0-g0,h1-g1) >= drop ? upper-drop : null;
  return {upper, lower, lateral, dx:dx/len, dz:dz/len};
}

function setDeckLevel(level) {
  if (!ready) return;
  const isCar = mode === "car";
  const pos = isCar ? carState.pos : ominoState.pos;
  const deck = deckAt(pos);
  if (deck?.[level] != null) {
    pos.x += deck.dz*deck.lateral;
    pos.z -= deck.dx*deck.lateral;
    pos.y = deck[level] + .1;
  } else {
    const spawn = level === "lower" ? manifest.spawns.omino_covered :
      manifest.presets.find(p => p.id === "bridge_mid");
    pos.fromArray(spawn.pos);
  }
  pos.y = groundHeightAt(pos.x, pos.z, pos.y+.4) ?? pos.y;
  syncDeckButtons(level);
  if (isCar) carState.speed = 0;
  else {
    ominoState.vel.set(0,0,0);
    ominoState.velY = 0;
    ominoState.grounded = true;
    ominoState.smoothEyeY = pos.y + 1.68;
    ominoState.targetWalk = null;
  }
  refreshShadow(pos, true);
}
deckUpperBtn?.addEventListener("click", () => setDeckLevel("upper"));
deckLowerBtn?.addEventListener("click", () => setDeckLevel("lower"));

// --- Pointer Lock (smooth desktop FPS look!) ---
let pointerLocked = false;
function togglePointerLock() {
  if (document.pointerLockElement === renderer.domElement) {
    document.exitPointerLock?.();
  } else if (mode === "omino") {
    const element = renderer.domElement;
    if (!element.requestPointerLock) return;
    try {
      const lock = element.requestPointerLock({unadjustedMovement:true});
      lock?.catch(error=>{
        if (error.name==="NotSupportedError") element.requestPointerLock()?.catch(()=>updateFpsPrompt());
        else updateFpsPrompt();
      });
    } catch { updateFpsPrompt(); }
  }
}
function updateFpsPrompt() {
  const show = !isTouchOrMobile && mode === "omino" && !pointerLocked;
  fpsPromptEl?.classList.toggle("hidden", !show);
}

document.addEventListener("pointerlockchange", () => {
  pointerLocked = document.pointerLockElement === renderer.domElement;
  crosshairEl?.classList.toggle("visible", pointerLocked && mode === "omino" && fpv);
  updateFpsPrompt();
  if (lockPointerBtn) {
    lockPointerBtn.classList.toggle("active", pointerLocked);
    lockPointerBtn.title = pointerLocked ? "Esci mouse-look (Esc)" : "Blocca mouse (F)";
  }
});
lockPointerBtn?.addEventListener("click", togglePointerLock);

function toggleInterface() {
  setMinimapExpanded(false);
  document.exitPointerLock?.();
  document.body.classList.toggle("no-hud");
}
document.querySelector("#hide-hud").onclick=toggleInterface;
document.querySelector("#restore-hud").onclick=toggleInterface;

const keys = new Set();
window.addEventListener("keydown", (e) => {
  if (["Space", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.code)) {
    e.preventDefault();
  }
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
  keys.add(e.code);
  if (e.code === "KeyU") toggleInterface();
  if (e.code === "KeyM") document.body.classList.remove("no-hud");
  if (e.code === "Digit1") setMode("omino");
  if (e.code === "Digit2") setMode("car");
  if (e.code === "Digit3") setMode("orbit");
  if (e.code === "KeyV" && mode === "omino") toggleFpv();
  if (e.code === "KeyF" && mode === "omino") togglePointerLock();
  if (e.code === "KeyM") setMinimapExpanded(!mmExpanded);
  if (e.code === "KeyH") toggleHudCollapse();
  if (e.code === "Escape" && mmExpanded) setMinimapExpanded(false);
  if (e.code === "KeyR") resetActiveSpawn();
  if (e.code === "KeyL") setDeckLevel(currentDeck === "upper" ? "lower" : "upper");
});
window.addEventListener("keyup", (e) => keys.delete(e.code));

// Include the maximum car clearance on both sides of each cell boundary.
const collision=createWalkCollision();
const wallCells = new Map();
const cell = value => Math.floor(value / 24);
function indexWalls(walls) {
  wallCells.clear();
  for (const wall of walls) {
    const [ax,az,bx,bz] = wall;
    for (let x = cell(Math.min(ax,bx)-2); x <= cell(Math.max(ax,bx)+2); x++) {
      for (let z = cell(Math.min(az,bz)-2); z <= cell(Math.max(az,bz)+2); z++) {
        const key = x + "," + z;
        if (!wallCells.has(key)) wallCells.set(key, []);
        wallCells.get(key).push(wall);
      }
    }
  }
}

function resolveBuildingCollision(pos, radius = 0.42) {
  const cols = manifest?.colliders;
  if (cols && cols.length) {
    for (let i = 0; i < cols.length; i++) {
      const [x0, z0, x1, z1, y0, y1] = cols[i];
      if (pos.y < y0 - 0.5 || pos.y > y1 + 0.5) continue;
      const cx = THREE.MathUtils.clamp(pos.x, x0, x1);
      const cz = THREE.MathUtils.clamp(pos.z, z0, z1);
      const dx = pos.x - cx;
      const dz = pos.z - cz;
      const d2 = dx * dx + dz * dz;
      if (d2 < radius * radius) {
        if (d2 > 1e-6) {
          const d = Math.sqrt(d2);
          const push = radius - d;
          pos.x += (dx / d) * push;
          pos.z += (dz / d) * push;
        } else {
          const dl = pos.x - x0, dr = x1 - pos.x, dt = pos.z - z0, db = z1 - pos.z;
          const m = Math.min(dl, dr, dt, db);
          if (m === dl) pos.x = x0 - radius;
          else if (m === dr) pos.x = x1 + radius;
          else if (m === dt) pos.z = z0 - radius;
          else pos.z = z1 + radius;
        }
      }
    }
  }
  const walls = wallCells.get(cell(pos.x) + "," + cell(pos.z));
  if (walls && walls.length) {
    for (let i = 0; i < walls.length; i++) {
      const [ax, az, bx, bz, y0, y1, pad = 0.22] = walls[i];
      if (pos.y < y0 || pos.y > y1) continue;
      const abx = bx - ax, abz = bz - az;
      const ab2 = abx * abx + abz * abz;
      if (ab2 < 1e-6) continue;
      const t = THREE.MathUtils.clamp(((pos.x - ax) * abx + (pos.z - az) * abz) / ab2, 0, 1);
      const px = ax + abx * t;
      const pz = az + abz * t;
      const dx = pos.x - px, dz = pos.z - pz;
      const d2 = dx * dx + dz * dz;
      const minD = radius + pad;
      if (d2 < minD * minD && d2 > 1e-6) {
        const d = Math.sqrt(d2);
        pos.x += (dx / d) * (minD - d);
        pos.z += (dz / d) * (minD - d);
      }
    }
  }
}

function moveWithSubsteps(pos, dx, dz, radius = 0.42) {
  const dist = Math.hypot(dx, dz);
  const steps = Math.max(1, Math.ceil(dist / 0.28));
  const sx = dx / steps;
  const sz = dz / steps;
  for (let s = 0; s < steps; s++) {
    pos.x += sx;
    pos.z += sz;
    resolveBuildingCollision(pos, radius);
    if (radius===.42 && collision.pushOut(pos,.36)) {
      resolveBuildingCollision(pos,radius);
      collision.pushOut(pos,.36);
    }
  }
}

function toggleFpv() {
  fpv = !fpv;
  viewLabelEl.textContent = fpv ? "1ª Persona" : "3ª Persona";
  omino.visible = !fpv && mode === "omino";
  ominoState.camPitch = fpv ? 0.02 : 0.25;
  ominoState.targetCamPitch = ominoState.camPitch;
  crosshairEl?.classList.toggle("visible", pointerLocked && mode === "omino" && fpv);
}
toggleFpvBtn.addEventListener("click", toggleFpv);
touchFpvBtn?.addEventListener("click", (e) => {
  e.stopPropagation();
  if (mode === "omino") toggleFpv();
});
touchJumpBtn?.addEventListener("pointerdown", (e) => {
  e.stopPropagation();
  touchJumpQueued = true;
});

function setMode(next) {
  mode = next;
  modeOminoBtn.classList.toggle("active", mode === "omino");
  modeCarBtn.classList.toggle("active", mode === "car");
  modeOrbitBtn.classList.toggle("active", mode === "orbit");
  carTelemetry.classList.toggle("hidden", mode !== "car");
  ominoControls.classList.toggle("hidden", mode !== "omino");
  orbit.enabled = mode === "orbit";
  omino.visible = mode === "omino" && !fpv;
  car.visible = mode === "car";
  markerRing.visible = false;
  touchControlsEl?.classList.toggle("hidden", !isTouchOrMobile || mode === "orbit");
  crosshairEl?.classList.toggle("visible", pointerLocked && mode === "omino" && fpv);
  updateFpsPrompt();

  if (mode === "omino") {
    modeHint.innerHTML = `<kbd>WASD</kbd> muovi · <kbd>Shift</kbd> corri · <kbd>Spazio</kbd> salta · <kbd>Click</kbd> guarda · <kbd>V</kbd> 1ª/3ª · <kbd>L</kbd> ponte · <kbd>M</kbd> mappa · <kbd>R</kbd> respawn`;
    if (camera.near !== 0.12) { camera.near = 0.12; camera.updateProjectionMatrix(); }
  } else if (mode === "car") {
    if (document.pointerLockElement) document.exitPointerLock?.();
    modeHint.innerHTML = `<kbd>W/S</kbd> gas/retro · <kbd>A/D</kbd> sterza · <kbd>Spazio</kbd> freno · <kbd>Shift</kbd> turbo · <kbd>Trascina</kbd> guarda · <kbd>M</kbd> mappa · <kbd>R</kbd> respawn`;
    if (camera.near !== 0.12) { camera.near = 0.12; camera.updateProjectionMatrix(); }
  } else {
    if (document.pointerLockElement) document.exitPointerLock?.();
    modeHint.innerHTML = `<kbd>WASD</kbd> muovi · <kbd>Spazio</kbd> sali · <kbd>C</kbd> scendi · <kbd>Shift</kbd> veloce · <kbd>Sinistro</kbd> ruota · <kbd>Destro</kbd> sposta · <kbd>Rotella</kbd> zoom · <kbd>2×Click</kbd> vola lì`;
    const target = car.visible ? car.position : omino.position;
    orbitGlideTarget = null;
    orbitGlideCam = null;
    orbit.target.copy(target);
    camera.position.copy(target).add(new THREE.Vector3(65, 42, -75));
    orbit.update();
  }
}

modeOminoBtn.addEventListener("click", () => setMode("omino"));
modeCarBtn.addEventListener("click", () => setMode("car"));
modeOrbitBtn.addEventListener("click", () => setMode("orbit"));

function resetOminoToSouth() {
  if (!manifest?.spawns?.omino) return;
  const s = manifest.spawns.omino;
  const gy = groundHeightAt(s.pos[0], s.pos[2], s.pos[1] + 25) ?? s.pos[1];
  ominoState.pos.set(s.pos[0], gy, s.pos[2]);
  ominoState.vel.set(0, 0, 0);
  ominoState.velY = 0;
  ominoState.grounded = true;
  ominoState.yaw = Math.atan2(s.heading[0], s.heading[2]);
  ominoState.camYaw = ominoState.yaw + Math.PI;
  ominoState.targetCamYaw = ominoState.camYaw;
  ominoState.camPitch = fpv ? 0.02 : 0.25;
  ominoState.targetCamPitch = ominoState.camPitch;
  ominoState.smoothEyeY = gy + 1.68;
  ominoState.targetWalk = null;
  omino.position.copy(ominoState.pos);
  syncDeckButtons("upper");
  refreshShadow(ominoState.pos, true);
}
resetOminoBtn?.addEventListener("click", resetOminoToSouth);

function resetActiveSpawn() {
  if (!manifest?.spawns) return;
  if (mode === "car") {
    const s = manifest.spawns.car;
    const gy = groundHeightAt(s.pos[0], s.pos[2], s.pos[1] + 60) ?? s.pos[1];
    carState.pos.set(s.pos[0], gy, s.pos[2]);
    carState.yaw = Math.atan2(s.heading[0], s.heading[2]);
    carState.speed = 0;
    car.position.copy(carState.pos);
    refreshShadow(carState.pos, true);
  } else {
    resetOminoToSouth();
  }
}
resetSpawnBtn?.addEventListener("click", resetActiveSpawn);

// --- Touch Virtual Thumbstick ---
if (touchStickZone && touchStickKnob) {
  const MAX_R = 38;
  function updateStick(clientX, clientY) {
    const rect = touchStickZone.getBoundingClientRect();
    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + rect.height * 0.5;
    let dx = clientX - cx;
    let dy = clientY - cy;
    const dist = Math.hypot(dx, dy);
    if (dist > MAX_R) {
      dx = (dx / dist) * MAX_R;
      dy = (dy / dist) * MAX_R;
    }
    touchStickKnob.style.transform = `translate(${dx}px, ${dy}px)`;
    touchStick.dx = dx / MAX_R;
    touchStick.dy = dy / MAX_R;
    touchStick.sprint = dist >= MAX_R * 0.78;
  }
  touchStickZone.addEventListener("touchstart", (e) => {
    e.preventDefault();
    const t = e.changedTouches[0];
    touchStick.active = true;
    touchStick.id = t.identifier;
    updateStick(t.clientX, t.clientY);
  }, { passive: false });
  touchStickZone.addEventListener("touchmove", (e) => {
    e.preventDefault();
    for (const t of e.changedTouches) {
      if (t.identifier === touchStick.id) updateStick(t.clientX, t.clientY);
    }
  }, { passive: false });
  const endStick = (e) => {
    for (const t of e.changedTouches) {
      if (t.identifier === touchStick.id) {
        touchStick.active = false;
        touchStick.id = null;
        touchStick.dx = 0;
        touchStick.dy = 0;
        touchStick.sprint = false;
        touchStickKnob.style.transform = "translate(0px, 0px)";
      }
    }
  };
  touchStickZone.addEventListener("touchend", endStick);
  touchStickZone.addEventListener("touchcancel", endStick);
}

// --- Mouse drag / Pointer-lock camera look + click-to-walk ---
let dragging = false, lookPointer=null;
function releaseInput() {
  dragging=false;
  lookPointer=null;
  keys.clear();
  Object.assign(touchStick,{active:false,id:null,dx:0,dy:0,sprint:false});
  if (touchStickKnob) touchStickKnob.style.transform="";
  touchJumpQueued=false;
  ominoState.targetWalk=null;
  markerRing.visible=false;
}
window.addEventListener("blur",releaseInput);
document.addEventListener("visibilitychange",()=>{ if (document.hidden) releaseInput(); });
window.addEventListener("pointercancel",e=>{ if (e.pointerId===lookPointer) releaseInput(); });
let dragMoved = 0;
let lastX = 0;
let lastY = 0;
const ptrNdc = new THREE.Vector2();

renderer.domElement.addEventListener("pointerdown", (e) => {
  if (mode === "orbit" || e.button !== 0 || pointerLocked) return;
  // On desktop in Omino mode, clicking the 3D scene immediately locks the mouse for FPS look!
  // Pressing ESC releases the mouse to use the HUD menu; clicking back on the canvas resumes.
  if (e.pointerType==="mouse" && mode==="omino" && renderer.domElement.requestPointerLock) {
    togglePointerLock();
    return;
  }
  if (dragging) return;
  lookPointer=e.pointerId;
  renderer.domElement.setPointerCapture(e.pointerId);
  dragging = true;
  dragMoved = 0;
  lastX = e.clientX;
  lastY = e.clientY;
});
window.addEventListener("pointerup", (e) => {
  if (!dragging || e.pointerId!==lookPointer) return;
  dragging = false;
  if (mode === "omino" && dragMoved < 6 && walkableMeshes.length && !isTouchOrMobile) {
    ptrNdc.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
    raycaster.setFromCamera(ptrNdc, camera);
    raycaster.far = 650;
    const hits = raycaster.intersectObjects(walkableMeshes, false);
    if (hits.length) {
      ominoState.targetWalk = hits[0].point.clone();
      markerRing.position.copy(hits[0].point).add(new THREE.Vector3(0, 0.14, 0));
      markerRing.visible = true;
    }
  }
});
function look(dx,dy,scale) {
  if (!Number.isFinite(dx+dy)) return;
  const sens=mouseSens*scale;
  if (mode==="omino") {
    ominoState.targetCamYaw-=dx*sens;
    ominoState.targetCamPitch=THREE.MathUtils.clamp(ominoState.targetCamPitch+dy*sens,-1.45,1.45);
  } else if (mode==="car") carState.targetCamYawOffset-=dx*sens;
}
// Use exactly one relative input stream. A fast turn may exceed 160 pixels
// between frames, especially on high-DPI mice and under GPU load.
document.addEventListener("mousemove", e=>{
  if (pointerLocked) look(e.movementX,e.movementY,.0016);
});
window.addEventListener("pointermove", e=>{
  if (pointerLocked || !dragging || e.pointerId!==lookPointer) return;
  const dx=e.clientX-lastX, dy=e.clientY-lastY;
  lastX=e.clientX; lastY=e.clientY;
  dragMoved+=Math.hypot(dx,dy);
  look(dx,dy,e.pointerType==="touch"?.004:.0016);
});
renderer.domElement.addEventListener("dblclick", (e) => {
  if (mode !== "orbit" || !walkableMeshes.length) return;
  ptrNdc.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
  raycaster.setFromCamera(ptrNdc, camera);
  raycaster.far = 3500;
  const hits = raycaster.intersectObjects(walkableMeshes, false);
  if (!hits.length) return;
  orbitGlideTarget = hits[0].point.clone();
  const dir = camera.position.clone().sub(orbit.target);
  const nextDist = THREE.MathUtils.clamp(dir.length() * 0.55, 6, 120);
  if (dir.lengthSq() > 0.01) {
    orbitGlideCam = orbitGlideTarget.clone().add(dir.normalize().multiplyScalar(nextDist));
  }
});

// --- Position sharing & deep-link support ---
const EARTH_R = 6378137.0;
function worldToLatLon(x, z) {
  const origin = manifest?.origin_latlon || manifest?.origin || { lat: 39.3622, lon: 16.2260 };
  const cosL = Math.cos(THREE.MathUtils.degToRad(origin.lat));
  return {
    lat: origin.lat + THREE.MathUtils.radToDeg(-z / EARTH_R),
    lon: origin.lon + THREE.MathUtils.radToDeg(x / (EARTH_R * cosL)),
  };
}
function latLonToWorld(lat, lon) {
  const origin = manifest?.origin_latlon || manifest?.origin || { lat: 39.3622, lon: 16.2260 };
  const cosL = Math.cos(THREE.MathUtils.degToRad(origin.lat));
  return {
    x: THREE.MathUtils.degToRad(lon - origin.lon) * EARTH_R * cosL,
    z: -THREE.MathUtils.degToRad(lat - origin.lat) * EARTH_R,
  };
}
function getCurrentShareInfo() {
  const p = mode === "orbit" ? orbit.target : mode === "car" ? carState.pos : ominoState.pos;
  const { lat, lon } = worldToLatLon(p.x, p.z);
  const refElev = manifest?.ref_elevation_m ?? 193.03;
  const altAsl = Number((refElev + p.y).toFixed(1));
  const url3d = new URL(window.location.href);
  url3d.search = "";
  url3d.searchParams.set("lat", lat.toFixed(6));
  url3d.searchParams.set("lon", lon.toFixed(6));
  url3d.searchParams.set("mode", mode);
  const osmUrl = `https://www.openstreetmap.org/?mlat=${lat.toFixed(6)}&mlon=${lon.toFixed(6)}#map=18/${lat.toFixed(6)}/${lon.toFixed(6)}`;
  const gmapsUrl = `https://www.google.com/maps/search/?api=1&query=${lat.toFixed(6)},${lon.toFixed(6)}`;
  return {
    lat: Number(lat.toFixed(6)),
    lon: Number(lon.toFixed(6)),
    alt_asl_m: altAsl,
    local_xyz_m: [Number(p.x.toFixed(2)), Number(p.y.toFixed(2)), Number(p.z.toFixed(2))],
    mode,
    deck: currentDeck,
    url3d: url3d.toString(),
    osmUrl,
    gmapsUrl,
  };
}
btnSharePos?.addEventListener("click", () => {
  if (document.pointerLockElement) document.exitPointerLock?.();
  const info = getCurrentShareInfo();
  if (shareCoordsEl) {
    shareCoordsEl.textContent = `${info.lat.toFixed(6)}, ${info.lon.toFixed(6)} · ~${info.alt_asl_m} m s.l.m. (${info.mode})`;
  }
  if (shareOpenOsm) shareOpenOsm.href = info.osmUrl;
  if (shareOpenGmaps) shareOpenGmaps.href = info.gmapsUrl;
  shareModal?.classList.remove("hidden");
});
shareCloseBtn?.addEventListener("click", () => shareModal?.classList.add("hidden"));
shareModal?.addEventListener("click", (e) => {
  if (e.target === shareModal) shareModal.classList.add("hidden");
});
shareCopy3dBtn?.addEventListener("click", async () => {
  const info = getCurrentShareInfo();
  await navigator.clipboard?.writeText(info.url3d).catch(() => {});
  shareCopy3dBtn.textContent = "Link copiato!";
  setTimeout(() => (shareCopy3dBtn.textContent = "Copia link 3D"), 1400);
});
shareCopyJsonBtn?.addEventListener("click", async () => {
  const info = getCurrentShareInfo();
  await navigator.clipboard?.writeText(JSON.stringify(info, null, 2)).catch(() => {});
  shareCopyJsonBtn.textContent = "JSON copiato!";
  setTimeout(() => (shareCopyJsonBtn.textContent = "Copia coordinate JSON"), 1400);
});

renderer.domElement.addEventListener("wheel", (e) => {
  if (mode === "omino" && !fpv) {
    ominoState.camDist = THREE.MathUtils.clamp(ominoState.camDist + e.deltaY * 0.015, 2.2, 34);
  }
}, { passive: true });

// --- Fast 2D Vector Minimap (powered by campus_map.json, zero WebGL overhead!) ---
let campusMapRaw = null;
let minimapData = null;
let mmLastKey = "";

function prepareMinimapData(cm) {
  if (!cm) return null;
  const origin = cm.origin || manifest?.origin_latlon || { lat: 39.3622, lon: 16.226 };
  const cosL = Math.cos(THREE.MathUtils.degToRad(origin.lat));
  const proj = (lon, lat) => [
    THREE.MathUtils.degToRad(lon - origin.lon) * EARTH_R * cosL,
    -THREE.MathUtils.degToRad(lat - origin.lat) * EARTH_R,
  ];
  const withBox = (rawPts) => {
    const pts = [];
    let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
    for (const [lon, lat] of rawPts) {
      const [x, z] = proj(lon, lat);
      pts.push([x, z]);
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (z < minZ) minZ = z;
      if (z > maxZ) maxZ = z;
    }
    return { pts, minX, maxX, minZ, maxZ };
  };

  const areas = [];
  for (const a of cm.areas || []) {
    if (!a.ring || a.ring.length < 3) continue;
    areas.push({ kind: a.kind, ...withBox(a.ring) });
  }
  const roads = [];
  for (const r of cm.roads || []) {
    if (!r.line || r.line.length < 2) continue;
    roads.push({ kind: r.kind, ...withBox(r.line) });
  }
  const bridge = (cm.bridge || []).map(([lon, lat]) => proj(lon, lat));
  const buildings = [];
  for (const bl of cm.buildings || []) {
    if (!bl.ring || bl.ring.length < 3) continue;
    const [cx, cz] = proj(bl.lon, bl.lat);
    buildings.push({ name: bl.name, category: bl.category, cx, cz, ...withBox(bl.ring) });
  }
  const treesMapped = [];
  const treesOther = [];
  for (const t of cm.trees || []) {
    const [x, z] = proj(t[0], t[1]);
    if (t[2]) treesMapped.push([x, z]);
    else treesOther.push([x, z]);
  }
  const venues = [];
  for (const v of cm.venues || []) {
    if (!v.name) continue;
    const [x, z] = proj(v.lon, v.lat);
    venues.push({ label: v.name, x, z });
  }
  mmLastKey = "";
  return { areas, roads, bridge, buildings, treesMapped, treesOther, venues };
}

function syncMinimapResolution() {
  const rect = minimap.getBoundingClientRect();
  const rw = Math.max(80, Math.round(rect.width));
  const rh = Math.max(80, Math.round(rect.height));
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const bw = Math.round(rw * dpr);
  const bh = Math.round(rh * dpr);
  if (minimap.width !== bw || minimap.height !== bh) {
    minimap.width = bw;
    minimap.height = bh;
    mmLastKey = "";
  }
  return { rw, rh, dpr, rect };
}

function getMiniBounds(size = syncMinimapResolution()) {
  const b = manifest?.terrain_bounds_gltf || { x_min: -650, x_max: 630, z_min: -820, z_max: 1060 };
  const fullW = b.x_max - b.x_min;
  const fullH = b.z_max - b.z_min;
  const { rw, rh } = size;
  const aspect = rw / rh;

  // Largest centered rectangle matching viewport aspect that stays 100% INSIDE terrain bounds (zero void!)
  const maxHalfW = Math.min(fullW * 0.5, fullH * 0.5 * aspect);
  const maxHalfH = maxHalfW / aspect;
  const halfW = maxHalfW * mmZoom;
  const halfH = maxHalfH * mmZoom;

  if (!mmCenter.initialized) {
    const p = mode === "car" ? carState.pos : ominoState.pos;
    mmCenter.x = p.x;
    mmCenter.z = p.z;
    mmCenter.initialized = true;
  } else if (mmFollowPlayer) {
    const p = mode === "orbit" ? orbit.target : mode === "car" ? carState.pos : ominoState.pos;
    mmCenter.x = p.x;
    mmCenter.z = p.z;
  }

  // Strictly clamp inside terrain so NO void border ever shows!
  mmCenter.x = THREE.MathUtils.clamp(mmCenter.x, b.x_min + halfW, b.x_max - halfW);
  mmCenter.z = THREE.MathUtils.clamp(mmCenter.z, b.z_min + halfH, b.z_max - halfH);

  return {
    x_min: mmCenter.x - halfW,
    x_max: mmCenter.x + halfW,
    z_min: mmCenter.z - halfH,
    z_max: mmCenter.z + halfH,
  };
}

function worldToMap(x, z, b, rw, rh) {
  const size = rw != null && rh != null ? { rw, rh } : syncMinimapResolution();
  const bounds = b || getMiniBounds(size);
  const u = (x - bounds.x_min) / (bounds.x_max - bounds.x_min);
  const v = (z - bounds.z_min) / (bounds.z_max - bounds.z_min);
  return [u * size.rw, v * size.rh];
}
function mapToWorld(mx, my) {
  const size = syncMinimapResolution();
  const b = getMiniBounds(size);
  const x = b.x_min + (mx / size.rw) * (b.x_max - b.x_min);
  const z = b.z_min + (my / size.rh) * (b.z_max - b.z_min);
  return [x, z];
}

let mmDragging = false;
let mmMoved = 0;
let mmLastX = 0;
let mmLastY = 0;

minimap.addEventListener("wheel", (e) => {
  e.preventDefault();
  e.stopPropagation();
  const rect = minimap.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  const before = !mmFollowPlayer ? mapToWorld(mx, my) : null;
  const factor = e.deltaY > 0 ? 1.18 : 0.85;
  mmZoom = THREE.MathUtils.clamp(mmZoom * factor, 0.08, 1.0);
  if (before) {
    const size = syncMinimapResolution();
    const after = getMiniBounds(size);
    const curX = after.x_min + (mx / size.rw) * (after.x_max - after.x_min);
    const curZ = after.z_min + (my / size.rh) * (after.z_max - after.z_min);
    mmCenter.x += before[0] - curX;
    mmCenter.z += before[1] - curZ;
  }
  mmLastKey = "";
  updateMmBtnLabel();
}, { passive: false });

minimap.addEventListener("pointerdown", (e) => {
  e.stopPropagation();
  mmDragging = true;
  mmMoved = 0;
  mmLastX = e.clientX;
  mmLastY = e.clientY;
});
window.addEventListener("pointermove", (e) => {
  if (!mmDragging) return;
  const dx = e.clientX - mmLastX;
  const dy = e.clientY - mmLastY;
  mmMoved += Math.hypot(dx, dy);
  mmLastX = e.clientX;
  mmLastY = e.clientY;
  if (mmMoved > 4) {
    mmFollowPlayer = false;
    updateMmBtnLabel();
  }
  const size = syncMinimapResolution();
  const b = getMiniBounds(size);
  mmCenter.x -= (dx / size.rw) * (b.x_max - b.x_min);
  mmCenter.z -= (dy / size.rh) * (b.z_max - b.z_min);
  mmLastKey = "";
});
window.addEventListener("pointerup", (e) => {
  if (!mmDragging) return;
  mmDragging = false;
  if (mmMoved < 6) {
    const rect = minimap.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const clickY = e.clientY - rect.top;
    const size = syncMinimapResolution();
    const bounds = getMiniBounds(size);

    // Check clickable POIs first!
    const pois = manifest?.pois || [];
    let hitPoi = null;
    let bestD = mmExpanded ? 24 : 12;
    for (const poi of pois) {
      const [px, py] = worldToMap(poi.pos[0], poi.pos[2], bounds, size.rw, size.rh);
      const d = Math.hypot(clickX - px, clickY - py);
      if (d < bestD) {
        bestD = d;
        hitPoi = poi;
      }
    }
    if (hitPoi) {
      const [wx, wy, wz] = hitPoi.pos;
      const gy = groundHeightAt(wx, wz, wy + 2.0) ?? wy;
      syncDeckButtons(hitPoi.deck || "upper");
      ominoState.pos.set(wx, gy, wz);
      ominoState.vel.set(0, 0, 0);
      ominoState.velY = 0;
      ominoState.smoothEyeY = gy + 1.68;
      ominoState.targetWalk = null;
      if (mode === "orbit") setMode("omino");
      refreshShadow(ominoState.pos, true);
      if (mmExpanded) setMinimapExpanded(false);
      mmLastKey = "";
      return;
    }

    const [wx, wz] = mapToWorld(clickX, clickY);
    const gy = groundHeightAt(wx, wz, 220);
    if (gy === null) return;
    if (mode === "car") {
      carState.pos.set(wx, gy, wz);
      carState.speed = 0;
      refreshShadow(carState.pos, true);
    } else {
      ominoState.pos.set(wx, gy, wz);
      ominoState.vel.set(0, 0, 0);
      ominoState.velY = 0;
      ominoState.smoothEyeY = gy + 1.68;
      ominoState.targetWalk = null;
      if (mode === "orbit") setMode("omino");
      refreshShadow(ominoState.pos, true);
    }
    if (mmExpanded) setMinimapExpanded(false);
    mmLastKey = "";
  }
});

function renderMinimap2D() {
  const size = syncMinimapResolution();
  const { rw, rh, dpr, rect } = size;
  if (rect.width < 10 || rect.height < 10) return;

  const b = getMiniBounds(size);
  const p = mode === "orbit" ? orbit.target : mode === "car" ? carState.pos : ominoState.pos;
  let fx = 0, fz = -1;
  if (mode === "car") {
    fx = Math.sin(carState.yaw);
    fz = Math.cos(carState.yaw);
  } else if (mode === "orbit") {
    const dx = orbit.target.x - camera.position.x;
    const dz = orbit.target.z - camera.position.z;
    const len = Math.hypot(dx, dz);
    if (len > 1e-4) {
      fx = dx / len;
      fz = dz / len;
    }
  } else {
    fx = -Math.sin(ominoState.camYaw);
    fz = -Math.cos(ominoState.camYaw);
  }
  const lookAngle = Math.atan2(fz, fx);
  const tw = mode === "omino" && ominoState.targetWalk ? `${Math.round(ominoState.targetWalk.x * 4)},${Math.round(ominoState.targetWalk.z * 4)}` : "";

  const key = [
    rw, rh, dpr, mmExpanded ? 1 : 0, mode,
    Math.round(b.x_min * 4), Math.round(b.x_max * 4), Math.round(b.z_min * 4), Math.round(b.z_max * 4),
    Math.round(p.x * 10), Math.round(p.z * 10),
    Math.round(lookAngle * 100), Math.round(fovH),
    tw, minimapData ? 1 : 0,
  ].join("|");
  if (key === mmLastKey) return;
  mmLastKey = key;

  const bw = b.x_max - b.x_min;
  const bh = b.z_max - b.z_min;
  const pxPerM = rw / bw;
  const toX = (x) => ((x - b.x_min) / bw) * rw;
  const toY = (z) => ((z - b.z_min) / bh) * rh;
  const inView = (item) =>
    item.maxX >= b.x_min && item.minX <= b.x_max && item.maxZ >= b.z_min && item.minZ <= b.z_max;

  const tracePoly = (pts, close = false) => {
    mmCtx.moveTo(toX(pts[0][0]), toY(pts[0][1]));
    for (let i = 1; i < pts.length; i++) mmCtx.lineTo(toX(pts[i][0]), toY(pts[i][1]));
    if (close) mmCtx.closePath();
  };

  mmCtx.setTransform(dpr, 0, 0, dpr, 0, 0);

  // 1. Natural terrain base (matches 3D campus greens)
  mmCtx.fillStyle = "#243b29";
  mmCtx.fillRect(0, 0, rw, rh);

  if (minimapData) {
    // 2. Areas (green, parking, water, plaza)
    for (const a of minimapData.areas) {
      if (!inView(a)) continue;
      mmCtx.beginPath();
      tracePoly(a.pts, true);
      if (a.kind === "green") mmCtx.fillStyle = "#2f5437";
      else if (a.kind === "parking") mmCtx.fillStyle = "#3e4a59";
      else if (a.kind === "water") mmCtx.fillStyle = "#2b6b99";
      else mmCtx.fillStyle = "#545f6b";
      mmCtx.fill();
    }

    // 3. Trees (2 batched fill passes for maximum performance)
    const treeR = THREE.MathUtils.clamp(pxPerM * 2.2, 1.1, 4.2);
    if (minimapData.treesOther.length) {
      mmCtx.fillStyle = "rgba(29, 76, 44, 0.72)";
      mmCtx.beginPath();
      for (const [tx, tz] of minimapData.treesOther) {
        if (tx < b.x_min - 4 || tx > b.x_max + 4 || tz < b.z_min - 4 || tz > b.z_max + 4) continue;
        const px = toX(tx), py = toY(tz);
        mmCtx.moveTo(px + treeR, py);
        mmCtx.arc(px, py, treeR, 0, Math.PI * 2);
      }
      mmCtx.fill();
    }
    if (minimapData.treesMapped.length) {
      mmCtx.fillStyle = "rgba(54, 128, 76, 0.82)";
      mmCtx.beginPath();
      for (const [tx, tz] of minimapData.treesMapped) {
        if (tx < b.x_min - 4 || tx > b.x_max + 4 || tz < b.z_min - 4 || tz > b.z_max + 4) continue;
        const px = toX(tx), py = toY(tz);
        mmCtx.moveTo(px + treeR, py);
        mmCtx.arc(px, py, treeR, 0, Math.PI * 2);
      }
      mmCtx.fill();
    }

    // 4. Roads, service roads, footways & steps
    mmCtx.lineCap = "round";
    mmCtx.lineJoin = "round";
    for (const r of minimapData.roads) {
      if (!inView(r)) continue;
      mmCtx.beginPath();
      tracePoly(r.pts, false);
      if (r.kind === "road") {
        mmCtx.strokeStyle = "#4b5563";
        mmCtx.lineWidth = THREE.MathUtils.clamp(pxPerM * 6.0, 1.5, 6.5);
        mmCtx.setLineDash([]);
      } else if (r.kind === "service") {
        mmCtx.strokeStyle = "#3d4654";
        mmCtx.lineWidth = THREE.MathUtils.clamp(pxPerM * 3.5, 1.0, 3.8);
        mmCtx.setLineDash([]);
      } else if (r.kind === "steps") {
        mmCtx.strokeStyle = "#e6a93c";
        mmCtx.lineWidth = THREE.MathUtils.clamp(pxPerM * 2.2, 1.2, 2.6);
        mmCtx.setLineDash([2.5, 2.5]);
      } else {
        if (pxPerM < 0.22 && !mmExpanded) continue;
        mmCtx.strokeStyle = "rgba(180, 192, 206, 0.55)";
        mmCtx.lineWidth = THREE.MathUtils.clamp(pxPerM * 1.8, 0.8, 2.2);
        mmCtx.setLineDash([]);
      }
      mmCtx.stroke();
    }
    mmCtx.setLineDash([]);

    // 5. Ponte Pietro Bucci spine
    if (minimapData.bridge.length > 1) {
      const bridgeW = THREE.MathUtils.clamp(pxPerM * 11.0, 3.0, 12.0);
      mmCtx.beginPath();
      tracePoly(minimapData.bridge, false);
      mmCtx.strokeStyle = "#1c242b";
      mmCtx.lineWidth = bridgeW + 2;
      mmCtx.stroke();
      mmCtx.strokeStyle = "#df8f3c";
      mmCtx.lineWidth = bridgeW;
      mmCtx.stroke();
    }

    // 6. Buildings (UniCal terracotta Cubi + neutral context)
    for (const bl of minimapData.buildings) {
      if (!inView(bl)) continue;
      mmCtx.beginPath();
      tracePoly(bl.pts, true);
      if (bl.category === "cubo") {
        mmCtx.fillStyle = "#c85d47";
        mmCtx.strokeStyle = "#eda08f";
        mmCtx.lineWidth = mmExpanded ? 1.1 : 0.7;
      } else {
        mmCtx.fillStyle = "#707f92";
        mmCtx.strokeStyle = "#99a7ba";
        mmCtx.lineWidth = mmExpanded ? 0.8 : 0.5;
      }
      mmCtx.fill();
      mmCtx.stroke();
    }
  }

  // 7. Collision-checked labels (POIs + expanded venues & cubo names)
  const placedLabels = [];
  const labelHits = (box) => placedLabels.some((q) => !(box.x1 < q.x0 || box.x0 > q.x1 || box.y1 < q.y0 || box.y0 > q.y1));

  // POIs (always crisp dots; collision-checked pills when expanded)
  mmCtx.font = "600 10px Inter, system-ui, sans-serif";
  mmCtx.textBaseline = "middle";
  mmCtx.textAlign = "left";
  for (const poi of manifest?.pois || []) {
    const px = toX(poi.pos[0]);
    const py = toY(poi.pos[2]);
    if (px < -10 || px > rw + 10 || py < -10 || py > rh + 10) continue;
    if (mmExpanded) {
      const label = poi.label;
      const twLabel = mmCtx.measureText(label).width;
      const box = { x0: px + 6, y0: py - 8, x1: px + 16 + twLabel, y1: py + 8 };
      if (!labelHits(box)) {
        placedLabels.push(box);
        mmCtx.fillStyle = "rgba(12, 16, 23, 0.88)";
        mmCtx.strokeStyle = "rgba(255, 255, 255, 0.32)";
        mmCtx.lineWidth = 1;
        mmCtx.beginPath();
        mmCtx.roundRect(box.x0, box.y0, twLabel + 10, 16, 4);
        mmCtx.fill();
        mmCtx.stroke();
        mmCtx.fillStyle = "#eef2f6";
        mmCtx.fillText(label, box.x0 + 5, py + 0.5);
      }
    }
    mmCtx.fillStyle = "#eef2f6";
    mmCtx.strokeStyle = "#0b0f14";
    mmCtx.lineWidth = 1.6;
    mmCtx.beginPath();
    mmCtx.arc(px, py, mmExpanded ? 3.8 : 2.6, 0, Math.PI * 2);
    mmCtx.fill();
    mmCtx.stroke();
  }

  // Expanded Cubo labels (when zoomed in enough)
  if (minimapData && mmExpanded && pxPerM > 0.75) {
    mmCtx.font = "600 9px Inter, system-ui, sans-serif";
    mmCtx.textAlign = "center";
    mmCtx.textBaseline = "middle";
    for (const bl of minimapData.buildings) {
      if (bl.category !== "cubo") continue;
      if (!inView(bl)) continue;
      const cx = toX(bl.cx), cy = toY(bl.cz);
      const twLabel = mmCtx.measureText(bl.name).width;
      const box = { x0: cx - twLabel * 0.5 - 3, y0: cy - 6, x1: cx + twLabel * 0.5 + 3, y1: cy + 6 };
      if (labelHits(box)) continue;
      placedLabels.push(box);
      mmCtx.fillStyle = "rgba(18, 12, 10, 0.72)";
      mmCtx.fillRect(box.x0, box.y0, twLabel + 6, 12);
      mmCtx.fillStyle = "#fff5f2";
      mmCtx.fillText(bl.name, cx, cy + 0.5);
    }
  }

  // Expanded OSM venue labels (collision-checked)
  if (mmExpanded && pxPerM > 1.1) {
    const venueList = minimapData?.venues?.length ? minimapData.venues : (manifest?.venues || []).map((v) => ({ label: v.label, x: v.pos[0], z: v.pos[2] }));
    mmCtx.font = "500 9px Inter, system-ui, sans-serif";
    mmCtx.textAlign = "left";
    mmCtx.textBaseline = "middle";
    for (const v of venueList) {
      const px = toX(v.x), py = toY(v.z);
      if (px < -10 || px > rw + 10 || py < -10 || py > rh + 10) continue;
      const shortLbl = v.label.length > 22 ? `${v.label.slice(0, 21)}…` : v.label;
      const twLabel = mmCtx.measureText(shortLbl).width;
      const box = { x0: px + 5, y0: py - 6, x1: px + 11 + twLabel, y1: py + 6 };
      if (labelHits(box)) continue;
      placedLabels.push(box);
      mmCtx.fillStyle = "rgba(238, 242, 246, 0.85)";
      mmCtx.beginPath();
      mmCtx.arc(px, py, 2.2, 0, Math.PI * 2);
      mmCtx.fill();
      mmCtx.fillStyle = "rgba(12, 16, 23, 0.78)";
      mmCtx.fillRect(box.x0, box.y0, twLabel + 6, 12);
      mmCtx.fillStyle = "rgba(203, 213, 225, 0.90)";
      mmCtx.fillText(shortLbl, px + 8, py + 0.5);
    }
  }

  // 8. Walk target ring
  if (mode === "omino" && ominoState.targetWalk) {
    const tx = toX(ominoState.targetWalk.x);
    const ty = toY(ominoState.targetWalk.z);
    mmCtx.strokeStyle = "#ffd166";
    mmCtx.lineWidth = 2;
    mmCtx.beginPath();
    mmCtx.arc(tx, ty, 5, 0, Math.PI * 2);
    mmCtx.stroke();
  }

  // 9. Colored FOV view cone + crisp frame-locked player marker
  const plX = toX(p.x);
  const plY = toY(p.z);
  const coneRadius = mmExpanded ? 46 : 32;
  const halfFov = THREE.MathUtils.degToRad(fovH) * 0.5;
  const isCar = mode === "car";
  const accentRgb = isCar ? "76, 201, 240" : "255, 209, 102";
  const accentHex = isCar ? "#4cc9f0" : "#ffd166";

  const grad = mmCtx.createRadialGradient(plX, plY, 2, plX, plY, coneRadius);
  grad.addColorStop(0, `rgba(${accentRgb}, 0.40)`);
  grad.addColorStop(1, `rgba(${accentRgb}, 0.0)`);
  mmCtx.fillStyle = grad;
  mmCtx.beginPath();
  mmCtx.moveTo(plX, plY);
  mmCtx.arc(plX, plY, coneRadius, lookAngle - halfFov, lookAngle + halfFov);
  mmCtx.closePath();
  mmCtx.fill();

  // Player dot with crisp white halo + directional chevron
  mmCtx.save();
  mmCtx.translate(plX, plY);
  mmCtx.rotate(lookAngle + Math.PI * 0.5);
  mmCtx.fillStyle = accentHex;
  mmCtx.strokeStyle = "#0b0f14";
  mmCtx.lineWidth = 1.8;
  mmCtx.beginPath();
  mmCtx.moveTo(0, -8.5);
  mmCtx.lineTo(5.8, 5.5);
  mmCtx.lineTo(0, 2.8);
  mmCtx.lineTo(-5.8, 5.5);
  mmCtx.closePath();
  mmCtx.fill();
  mmCtx.stroke();
  mmCtx.restore();

  mmCtx.fillStyle = "#ffffff";
  mmCtx.beginPath();
  mmCtx.arc(plX, plY, 2.1, 0, Math.PI * 2);
  mmCtx.fill();
}

const ZONE_LABELS = {
  UniCal_Terrain: "Terreno",
  UniCal_GroundLayers: "Strade / Aree",
  Ponte_Pietro_Bucci: "Ponte Scoperto",
  Ponte_Bucci_Coperto: "Ponte Coperto",
  UniCal_SouthEntrance: "Ingresso & Pensiline",
  UniCal_Cubi: "Cubi",
  UniCal_CubiFloors: "Interni Cubi",
  UniCal_Landmarks: "Landmark",
  UniCal_Context: "Contesto",
  UniCal_Trees: "Alberi",
  UniCal_Streetlights: "Lampioni",
};

function goToPreset(p) {
  if (p.mode === "walk") {
    const isCovered = p.id === "bridge_covered";
    syncDeckButtons(isCovered ? "lower" : "upper");
    const gy = groundHeightAt(p.pos[0], p.pos[2], p.pos[1] + 1.4) ?? p.pos[1];
    ominoState.pos.set(p.pos[0], gy, p.pos[2]);
    ominoState.vel.set(0, 0, 0);
    ominoState.velY = 0;
    ominoState.grounded = true;
    const dx = p.target[0] - p.pos[0];
    const dz = p.target[2] - p.pos[2];
    ominoState.yaw = Math.atan2(dx, dz);
    ominoState.camYaw = ominoState.yaw + Math.PI;
    ominoState.targetCamYaw = ominoState.camYaw;
    ominoState.camPitch = fpv ? 0.02 : 0.22;
    ominoState.targetCamPitch = ominoState.camPitch;
    ominoState.smoothEyeY = gy + 1.68;
    ominoState.targetWalk = null;
    mmFollowPlayer = true;
    updateMmBtnLabel();
    setMode("omino");
    refreshShadow(ominoState.pos, true);
  } else {
    setMode("orbit");
    camera.position.set(p.pos[0], p.pos[1], p.pos[2]);
    orbit.target.set(p.target[0], p.target[1], p.target[2]);
    orbit.update();
    refreshShadow(orbit.target, true);
  }
  document.querySelectorAll("#preset-list button").forEach((b) => b.classList.toggle("active", b.dataset.presetId === p.id));
}

// --- Dual-button landing overlay (silent background preload!) ---
const loadingOverlayEl = document.querySelector("#loading");
const landingActionsEl = document.querySelector("#landing-actions");
const loadingProgressWrapEl = document.querySelector("#loading-progress-wrap");
const btnEnterExplore = document.querySelector("#btn-enter-explore");
const btnOpenSurvey = document.querySelector("#btn-open-survey");
const hudSurveyLink = document.querySelector("#hud-survey-link");

// On local dev (0_start.sh), prefer the dedicated Survey GUI port :5174 when running
if (["127.0.0.1", "localhost"].includes(window.location.hostname)) {
  fetch("http://127.0.0.1:5174/api/health", { signal: AbortSignal.timeout(700) })
    .then((r) => {
      if (!r.ok) return;
      if (btnOpenSurvey) btnOpenSurvey.href = "http://127.0.0.1:5174";
      if (hudSurveyLink) hudSurveyLink.href = "http://127.0.0.1:5174";
    })
    .catch(() => {
      // Fallback to ./survey.html works seamlessly
    });
}

btnEnterExplore?.addEventListener("click", () => {
  if (!loadingOverlayEl) return;
  loadingOverlayEl.dataset.entered = "1";
  if (loadingOverlayEl.dataset.ready === "1") {
    loadingOverlayEl.classList.add("hidden");
  } else {
    landingActionsEl?.classList.add("hidden");
    loadingProgressWrapEl?.classList.remove("hidden");
  }
});

const query = new URLSearchParams(location.search);
const previewId = query.get("preview");
let focusSurvey = null;
async function addSurvey(zoneGroups) {
  const annotations = previewId ? JSON.parse(localStorage.getItem("unical_preview")) :
    (await (await fetch("./survey/survey_data.json")).json()).annotations;
  if (!annotations) return;
  if (!previewId && !annotations.surfaces?.length && !Object.values(annotations.buildings || {}).some(
    b => Object.values(b.views || {}).some(v=>v.registration?.status==="checked"))) return;
  const map = campusMapRaw || await (await fetch("./survey/campus_map.json")).json();
  const floor = walkableMeshes.filter(o=>/GroundLayers|Terrain/.test(o.name+" "+o.parent.name));
  const ray = new THREE.Raycaster();
  ray.firstHitOnly=true;
  const sample=(x,z)=>{
    ray.set(new THREE.Vector3(x,300,z),new THREE.Vector3(0,-1,0));
    return ray.intersectObjects(floor,false)[0]?.point.y;
  };
  const group = reconstruction(map,annotations,sample,!!previewId,query.get("dir"),previewId);
  if (!group.children.length) return;
  scene.add(group);
  zoneGroups.set("Rilievi",[group]);
  group.updateMatrixWorld(true);
  group.traverse(mesh=>{
    if (mesh.userData.walkable) walkableMeshes.push(mesh);
  });
  const button=document.querySelector("#export-survey");
  button.classList.remove("hidden");
  button.onclick=async()=>{
    const {GLTFExporter}=await import("three/examples/jsm/exporters/GLTFExporter.js");
    const buffer=await new GLTFExporter().parseAsync(group,{binary:true,onlyVisible:false});
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([buffer],{type:"model/gltf-binary"}));
    link.download="rilievi-unical.glb";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  };
  if (previewId) {
    const target=previewId==="ground" ? group.children.at(-1) :
      group.children.find(g=>g.userData.building===previewId && g.userData.direction===query.get("dir"));
    if (!target) return;
    const bounds=new THREE.Box3().setFromObject(target);
    const center=bounds.getCenter(new THREE.Vector3());
    const distance=Math.max(6,bounds.getSize(new THREE.Vector3()).length()*1.5);
    const normal=new THREE.Vector3(0,previewId==="ground"?3:.18,1).normalize().applyQuaternion(target.quaternion);
    focusSurvey={target:center.toArray(),pos:center.clone().addScaledVector(normal,distance).toArray()};
    document.querySelector("#survey-status").textContent="Anteprima privata · stime incluse";
  }
}

// --- Load Scene (starts silently in background immediately!) ---
let ready = false;
async function init() {
  const progress = loadingProgress();
  const dracoLoader = new DRACOLoader();
  try {
    await progress.next();
    const [res, cm] = await Promise.all([
      fetch("./models/manifest.json"),
      fetch("./survey/campus_map.json").then((r) => (r.ok ? r.json() : null)).catch(() => null),
    ]);
    if (!res.ok) throw new Error("Manifest HTTP " + res.status);
    manifest = await res.json();
    campusMapRaw = cm;
    if (cm) minimapData = prepareMinimapData(cm);
    statTris.textContent = manifest.totals.triangles.toLocaleString("it-IT");
    await progress.next();
    const data = await new THREE.FileLoader().setResponseType("arraybuffer")
      .loadAsync("./models/unical_campus.glb", progress.download);
    await progress.next();
    dracoLoader.setDecoderPath("./draco/");
    const loader = new GLTFLoader().setDRACOLoader(dracoLoader);
    const gltf = await loader.parseAsync(data, "./models/");
    await progress.next();
    indexWalls(manifest.wall_colliders ?? []);
    const root = gltf.scene;
    scene.add(root);

    const zoneGroups = new Map();
    const groundMatCache = new Map();
    walkableMeshes = [];
    terrainMeshes = [];
    root.traverse((obj) => {
      if (!obj.isMesh) return;
      const parentName = obj.parent && obj.parent !== root ? obj.parent.name : obj.name;
      if (parentName.startsWith("Proto_Tree_") || obj.name.startsWith("Proto_Tree_")) return;
      const isTerrain = parentName.includes("Terrain");
      const isGroundLayer = parentName.includes("GroundLayers") || obj.name.includes("GroundLayers");
      const isGround = isTerrain || isGroundLayer || parentName.includes("CubiFloors");
      const isBridge = parentName.includes("Ponte_Pietro_Bucci") || parentName.includes("Ponte_Bucci_Coperto");
      const isSouth = parentName.includes("UniCal_SouthEntrance");
      obj.castShadow = !isGround;
      obj.receiveShadow = true;
      if (isGroundLayer && obj.material) {
        const key = obj.material.uuid;
        if (!groundMatCache.has(key)) {
          const mat = obj.material.clone();
          mat.polygonOffset = true;
          if (mat.name === "Mat_MarkingWhite") {
            mat.polygonOffsetFactor = -3;
            mat.polygonOffsetUnits = -3;
          } else {
            mat.polygonOffsetFactor = -1.5;
            mat.polygonOffsetUnits = -1.5;
          }
          groundMatCache.set(key, mat);
        }
        obj.material = groundMatCache.get(key);
      }
      if (isTerrain) terrainMeshes.push(obj);
      // Each GLB primitive has a single material. Railings, lamps and shelter
      // frames must never act as floors or head-height ceilings.
      const structure = /^(Mat_Concrete|Mat_Paving|Mat_Asphalt|Mat_SidewalkPink|Mat_BridgeGrate|Mat_GrassPark)/.test(obj.material.name);
      if (isGround || ((isBridge || isSouth) && structure)) walkableMeshes.push(obj);
      if (!zoneGroups.has(parentName)) zoneGroups.set(parentName, []);
      zoneGroups.get(parentName).push(obj);
    });

    for (const mesh of walkableMeshes) {
      mesh.geometry.boundsTree ??= new MeshBVH(mesh.geometry);
      mesh.raycast = acceleratedRaycast;
    }
    root.updateMatrixWorld(true);
    root.traverse(obj=>{
      if (!obj.isMesh) return;
      const name=obj.parent.name+" "+obj.name;
      if (/Proto_Tree/.test(name)) return;
      collision.add(obj,/Ponte_|SouthEntrance|Streetlights|Benches/.test(name));
    });
    await progress.next();
    // Build spatial chunked THREE.LOD + InstancedMesh trees from prototypes + manifest.tree_instances
    if (manifest?.tree_instances?.length) {
      const tg = buildSpatialLodTrees(root, manifest.tree_instances);
      if (tg) zoneGroups.set("UniCal_Trees", [tg]);
    }

    try { await addSurvey(zoneGroups); } catch (error) {
      console.error(error);
      document.querySelector("#survey-status").textContent="Rilievi non disponibili";
    }
    zoneListEl.innerHTML = "";
    for (const [name, meshes] of zoneGroups.entries()) {
      const label = document.createElement("label");
      label.className = "zone-item";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = true;
      cb.addEventListener("change", () => meshes.forEach((m) => (m.visible = cb.checked)));
      const span = document.createElement("span");
      span.textContent = ZONE_LABELS[name] || name.replace(/^UniCal_/, "");
      label.append(cb, span);
      zoneListEl.append(label);
    }

    const presets = manifest?.presets || [];
    presetListEl.innerHTML = "";
    for (const p of presets) {
      const btn = document.createElement("button");
      btn.textContent = p.label;
      btn.dataset.presetId = p.id;
      btn.addEventListener("click", () => goToPreset(p));
      presetListEl.append(btn);
    }

    // Build animated 3D instanced grass tufts across campus lawns
    if (manifest?.grass_zones?.length) {
      buildInstancedGrass(manifest.grass_zones);
    }

    await progress.next();
    // Initialize Omino at South Plaza (1st person default!) & Car on campus road
    if (manifest?.spawns) {
      const os = manifest.spawns.omino;
      const ogy = groundHeightAt(os.pos[0], os.pos[2], os.pos[1] + 25) ?? os.pos[1];
      ominoState.pos.set(os.pos[0], ogy, os.pos[2]);
      ominoState.yaw = Math.atan2(os.heading[0], os.heading[2]);
      ominoState.camYaw = ominoState.yaw + Math.PI;
      ominoState.targetCamYaw = ominoState.camYaw;
      ominoState.camPitch = 0.02;
      ominoState.targetCamPitch = 0.02;
      ominoState.smoothEyeY = ogy + 1.68;
      omino.position.copy(ominoState.pos);
      mmCenter.x = ominoState.pos.x;
      mmCenter.z = ominoState.pos.z;
      mmCenter.initialized = true;

      const cs = manifest.spawns.car;
      const cgy = groundHeightAt(cs.pos[0], cs.pos[2], cs.pos[1] + 60) ?? cs.pos[1];
      carState.pos.set(cs.pos[0], cgy, cs.pos[2]);
      carState.yaw = Math.atan2(cs.heading[0], cs.heading[2]);
      car.position.copy(carState.pos);
    }

    setMode("omino");
    refreshShadow(ominoState.pos, true);
    if (focusSurvey) {
      goToPreset(focusSurvey);
      loadingOverlayEl.dataset.entered="1";
    } else if (query.has("lat") && query.has("lon")) {
      const qLat = parseFloat(query.get("lat"));
      const qLon = parseFloat(query.get("lon"));
      if (Number.isFinite(qLat) && Number.isFinite(qLon)) {
        const w = latLonToWorld(qLat, qLon);
        const gy = groundHeightAt(w.x, w.z, 260);
        if (gy !== null) {
          ominoState.pos.set(w.x, gy, w.z);
          ominoState.smoothEyeY = gy + 1.68;
          omino.position.copy(ominoState.pos);
          if (query.get("mode") === "orbit") {
            setMode("orbit");
            orbit.target.set(w.x, gy + 4, w.z);
            camera.position.set(w.x + 55, gy + 38, w.z + 55);
            orbit.update();
          }
          refreshShadow(ominoState.pos, true);
        }
      }
    }
    await renderer.compileAsync(scene, camera);
    ready = true;
    await paint();
    progress.finish();
  } catch (error) {
    console.error(error);
    progress.finish(error);
  } finally {
    dracoLoader.dispose();
  }
}
init();

window.addEventListener("resize", () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  applyFov(fovH, false);
  renderer.setSize(window.innerWidth, window.innerHeight);
  syncMinimapResolution();
});

// --- Main Loop ---
const clock = new THREE.Clock();
let frameCount = 0;
let fpsAcc = 0;
const tmpFwd = new THREE.Vector3();
const tmpRight = new THREE.Vector3();
const moveDir = new THREE.Vector3();
const tmpEye = new THREE.Vector3();
const tmpLook = new THREE.Vector3();
const tmpOffset = new THREE.Vector3();

function updateOmino(dt) {
  const lookSmooth = pointerLocked ? 1 : 1 - Math.exp(-45 * dt);
  ominoState.camYaw += (ominoState.targetCamYaw - ominoState.camYaw) * lookSmooth;
  ominoState.camPitch += (ominoState.targetCamPitch - ominoState.camPitch) * lookSmooth;

  let moving = false;
  moveDir.set(0, 0, 0);
  tmpFwd.set(-Math.sin(ominoState.camYaw), 0, -Math.cos(ominoState.camYaw));
  tmpRight.set(Math.cos(ominoState.camYaw), 0, -Math.sin(ominoState.camYaw));

  if (keys.has("KeyW") || keys.has("ArrowUp")) moveDir.add(tmpFwd);
  if (keys.has("KeyS") || keys.has("ArrowDown")) moveDir.sub(tmpFwd);
  if (keys.has("KeyD") || keys.has("ArrowRight")) moveDir.add(tmpRight);
  if (keys.has("KeyA") || keys.has("ArrowLeft")) moveDir.sub(tmpRight);

  if (touchStick.active) {
    moveDir.addScaledVector(tmpFwd, -touchStick.dy);
    moveDir.addScaledVector(tmpRight, touchStick.dx);
  }

  const sprint = keys.has("ShiftLeft") || keys.has("ShiftRight") || (touchStick.active && touchStick.sprint);
  const maxSpeed = sprint ? runSpeed : walkSpeed;

  let targetVx = 0, targetVz = 0;
  if (moveDir.lengthSq() > 0.001) {
    ominoState.targetWalk = null;
    markerRing.visible = false;
    const len = moveDir.length();
    const scale = len > 1 ? 1 / len : 1;
    targetVx = moveDir.x * scale * maxSpeed;
    targetVz = moveDir.z * scale * maxSpeed;
    ominoState.yaw = Math.atan2(targetVx, targetVz);
    moving = true;
  } else if (ominoState.targetWalk) {
    const dx = ominoState.targetWalk.x - ominoState.pos.x;
    const dz = ominoState.targetWalk.z - ominoState.pos.z;
    const dist = Math.hypot(dx, dz);
    if (dist > 0.65) {
      const ws = Math.min(runSpeed,dist*3);
      targetVx = (dx / dist) * ws;
      targetVz = (dz / dist) * ws;
      ominoState.yaw = Math.atan2(targetVx, targetVz);
      moving = true;
    } else {
      ominoState.targetWalk = null;
      markerRing.visible = false;
    }
  }

  // Smooth horizontal acceleration & damping (snappy on ground, gentler in air)
  const accelRate = ominoState.grounded ? 16.0 : 5.0;
  const blend = 1-Math.exp(-dt*accelRate);
  ominoState.vel.x = THREE.MathUtils.lerp(ominoState.vel.x, targetVx, blend);
  ominoState.vel.z = THREE.MathUtils.lerp(ominoState.vel.z, targetVz, blend);

  const prevX = ominoState.pos.x;
  const prevY = ominoState.pos.y;
  const prevZ = ominoState.pos.z;
  const moveDx = ominoState.vel.x * dt;
  const moveDz = ominoState.vel.z * dt;
  moveWithSubsteps(ominoState.pos, moveDx, moveDz, 0.42);

  // Upward ceiling raycast: prevents jumping through Ponte Coperto into Ponte Scoperto!
  let ceilingY = ceilingHeightAt(ominoState.pos.x, ominoState.pos.y, ominoState.pos.z, 6.0);
  const deck = deckAt(ominoState.pos);
  const detectedDeck = deck?.lower != null && Math.abs(ominoState.pos.y-deck.lower) < .85
    ? "lower" : deck && Math.abs(ominoState.pos.y-deck.upper) < .85 ? "upper" : null;
  if (detectedDeck && detectedDeck !== currentDeck && ominoState.grounded) {
    syncDeckButtons(detectedDeck);
  }

  // Ground raycast STRICTLY below any ceiling so walking under Ponte Bucci NEVER snaps up!
  // Reject steps taller than a stair riser plus a small mesh tolerance.
  const MAX_STEP_UP = 0.36;
  const maxProbe = ominoState.pos.y + 0.85;
  let probeY = ceilingY !== null ? Math.min(maxProbe, ceilingY - 0.12) : maxProbe;
  let gy = groundHeightAt(ominoState.pos.x, ominoState.pos.z, probeY);

  function blocked(floor,ceiling) {
    if (ominoState.grounded && floor !== null && floor-prevY>MAX_STEP_UP) return true;
    return ceiling!==null && ceiling-Math.max(prevY,floor??prevY)<1.82;
  }
  if (blocked(gy,ceilingY)) {
    // Reject steep vertical step (e.g. side of stairs / retaining wall) — try sliding along X or Z only.
    const tryX = ominoState.pos.x;
    const tryZ = ominoState.pos.z;
    const gyX = groundHeightAt(tryX, prevZ, prevY + 0.85);
    const gyZ = groundHeightAt(prevX, tryZ, prevY + 0.85);
    if (gyX !== null && !blocked(gyX,ceilingHeightAt(tryX,prevY,prevZ))) {
      ominoState.pos.set(tryX, prevY, prevZ);
      ominoState.vel.z = 0;
      gy = gyX;
    } else if (gyZ !== null && !blocked(gyZ,ceilingHeightAt(prevX,prevY,tryZ))) {
      ominoState.pos.set(prevX, prevY, tryZ);
      ominoState.vel.x = 0;
      gy = gyZ;
    } else {
      ominoState.pos.set(prevX, prevY, prevZ);
      ominoState.vel.x = 0;
      ominoState.vel.z = 0;
      gy = groundHeightAt(prevX, prevZ, prevY + 0.55);
    }
    resolveBuildingCollision(ominoState.pos, 0.42);
    collision.pushOut(ominoState.pos,.36);
    gy=groundHeightAt(ominoState.pos.x,ominoState.pos.z,prevY+.85);
    ceilingY = ceilingHeightAt(ominoState.pos.x, ominoState.pos.y, ominoState.pos.z, 6.0);
  }

  // Smooth, stutter-free jump physics!
  const wantJump = keys.has("Space") || touchJumpQueued;
  touchJumpQueued = false;
  if (wantJump && ominoState.grounded) {
    ominoState.velY = 7.4;
    ominoState.grounded = false;
  }

  ominoState.velY -= 19.5 * dt;
  ominoState.pos.y += ominoState.velY * dt;

  // Hard ceiling clamp so head bounces gently off Ponte Coperto soffit
  if (ceilingY !== null && ominoState.pos.y + 1.82 > ceilingY) {
    ominoState.pos.y = ceilingY - 1.82;
    if (ominoState.velY > 0) ominoState.velY = 0;
  }

  // Landing & slope-follow: ONLY snap down gently when already grounded (NEVER during jump apex!)
  if (gy !== null && ominoState.pos.y <= gy + 0.02) {
    ominoState.pos.y = gy;
    ominoState.velY = 0;
    ominoState.grounded = true;
  } else if (gy !== null && ominoState.grounded && ominoState.velY <= 0 && ominoState.pos.y - gy < 0.45) {
    ominoState.pos.y = gy;
    ominoState.velY = 0;
  } else if (gy === null || ominoState.pos.y - gy >= 0.45) {
    ominoState.grounded = false;
  }

  omino.position.copy(ominoState.pos);
  omino.rotation.y = ominoState.yaw;

  // Keep the lens fixed and animate from actual displacement at obstacles.
  const horizSpeed = Math.hypot(ominoState.pos.x-prevX,ominoState.pos.z-prevZ)/Math.max(dt,.00001);

  // Natural articulated gait (subtle idle breathing, hip/torso twist, realistic walk -> run blend)
  const u = omino.userData;
  const speedRatio = THREE.MathUtils.clamp(horizSpeed / Math.max(walkSpeed, 1.0), 0, 1.8);
  const runBlend = THREE.MathUtils.clamp((horizSpeed - walkSpeed * 0.85) / Math.max(2.0, runSpeed - walkSpeed), 0, 1);
  if (!ominoState.grounded) {
    u.torsoPivot.position.y = THREE.MathUtils.lerp(u.torsoPivot.position.y, 0.90, Math.min(1, dt * 10));
    u.torsoPivot.rotation.y = THREE.MathUtils.lerp(u.torsoPivot.rotation.y, 0, Math.min(1, dt * 8));
    u.body.rotation.x = THREE.MathUtils.lerp(u.body.rotation.x, 0.10, Math.min(1, dt * 8));
    u.legL.hip.rotation.x = THREE.MathUtils.lerp(u.legL.hip.rotation.x, -0.42, Math.min(1, dt * 10));
    u.legL.knee.rotation.x = THREE.MathUtils.lerp(u.legL.knee.rotation.x, 0.62, Math.min(1, dt * 10));
    u.legR.hip.rotation.x = THREE.MathUtils.lerp(u.legR.hip.rotation.x, 0.22, Math.min(1, dt * 10));
    u.legR.knee.rotation.x = THREE.MathUtils.lerp(u.legR.knee.rotation.x, 0.34, Math.min(1, dt * 10));
    u.armL.shoulder.rotation.x = THREE.MathUtils.lerp(u.armL.shoulder.rotation.x, -0.45, Math.min(1, dt * 10));
    u.armR.shoulder.rotation.x = THREE.MathUtils.lerp(u.armR.shoulder.rotation.x, -0.45, Math.min(1, dt * 10));
  } else if (horizSpeed > 0.35) {
    const cadence = THREE.MathUtils.lerp(8.2, 13.8, runBlend);
    u.walkPhase += dt * cadence * Math.min(1.25, 0.65 + speedRatio * 0.35);
    const amp = THREE.MathUtils.lerp(0.46, 0.72, runBlend);
    const s = Math.sin(u.walkPhase);
    const c = Math.cos(u.walkPhase);
    u.body.rotation.x = THREE.MathUtils.lerp(u.body.rotation.x, THREE.MathUtils.lerp(0.05, 0.16, runBlend), Math.min(1, dt * 10));
    u.torsoPivot.rotation.y = -s * THREE.MathUtils.lerp(0.07, 0.14, runBlend);
    u.torsoPivot.position.y = 0.90 + Math.abs(c) * THREE.MathUtils.lerp(0.018, 0.048, runBlend);
    u.legL.hip.rotation.x = s * amp;
    u.legR.hip.rotation.x = -s * amp;
    u.legL.knee.rotation.x = Math.max(0, -s) * THREE.MathUtils.lerp(0.75, 1.15, runBlend) + Math.max(0, c) * 0.12;
    u.legR.knee.rotation.x = Math.max(0, s) * THREE.MathUtils.lerp(0.75, 1.15, runBlend) + Math.max(0, -c) * 0.12;
    if (u.legL.ankle) u.legL.ankle.rotation.x = -s * 0.16;
    if (u.legR.ankle) u.legR.ankle.rotation.x = s * 0.16;
    u.armL.shoulder.rotation.x = -s * amp * 0.82;
    u.armR.shoulder.rotation.x = s * amp * 0.82;
    u.armL.elbow.rotation.x = THREE.MathUtils.lerp(-0.22, -0.78, runBlend) - Math.max(0, s) * 0.25;
    u.armR.elbow.rotation.x = THREE.MathUtils.lerp(-0.22, -0.78, runBlend) - Math.max(0, -s) * 0.25;
    ominoState.bobPhase += dt * cadence;
  } else {
    u.idlePhase = (u.idlePhase || 0) + dt * 1.8;
    const breath = Math.sin(u.idlePhase);
    u.body.rotation.x *= 0.84;
    u.torsoPivot.rotation.y *= 0.84;
    u.torsoPivot.position.y = 0.90 + breath * 0.008;
    u.legL.hip.rotation.x *= 0.82;
    u.legR.hip.rotation.x *= 0.82;
    u.legL.knee.rotation.x *= 0.82;
    u.legR.knee.rotation.x *= 0.82;
    u.armL.shoulder.rotation.x *= 0.82;
    u.armR.shoulder.rotation.x *= 0.82;
    u.armL.shoulder.rotation.z = 0.05 + breath * 0.015;
    u.armR.shoulder.rotation.z = -0.05 - breath * 0.015;
    u.armL.elbow.rotation.x = -0.10;
    u.armR.elbow.rotation.x = -0.10;
  }

  // Camera follow (FPV default with damped eye Y & subtle head bob; 3rd-person respects Ponte Coperto soffit)
  if (fpv) {
    const bob = ominoState.grounded && horizSpeed > 0.5 ? Math.sin(ominoState.bobPhase) * (sprint ? 0.018 : 0.009) : 0;
    const eyeSmooth = 1 - Math.exp(-18 * dt);
    ominoState.smoothEyeY += (ominoState.pos.y + 1.68 - ominoState.smoothEyeY) * eyeSmooth;
    tmpEye.set(ominoState.pos.x, ominoState.smoothEyeY + bob, ominoState.pos.z);
    if (ceilingY !== null) tmpEye.y = Math.min(tmpEye.y, ceilingY - 0.16);
    camera.position.copy(tmpEye);
    tmpLook.set(
      tmpEye.x - Math.sin(ominoState.camYaw) * Math.cos(ominoState.camPitch),
      tmpEye.y - Math.sin(ominoState.camPitch),
      tmpEye.z - Math.cos(ominoState.camYaw) * Math.cos(ominoState.camPitch)
    );
    camera.lookAt(tmpLook);
  } else {
    tmpLook.set(ominoState.pos.x, ominoState.pos.y + 1.55, ominoState.pos.z);
    tmpOffset.set(
      Math.sin(ominoState.camYaw) * Math.cos(ominoState.camPitch) * ominoState.camDist,
      Math.sin(ominoState.camPitch) * ominoState.camDist + 1.4,
      Math.cos(ominoState.camYaw) * Math.cos(ominoState.camPitch) * ominoState.camDist
    );
    tmpEye.copy(tmpLook).add(tmpOffset);
    if (ceilingY !== null) tmpEye.y = Math.min(tmpEye.y, ceilingY - 0.35);
    camera.position.lerp(tmpEye, 1-Math.exp(-18*dt));
    collision.constrainCamera(tmpLook,camera.position);
    camera.lookAt(tmpLook);
  }
  if (markerRing.visible) {
    const p = 0.9 + Math.sin(performance.now() * 0.006) * 0.16;
    markerRing.scale.set(p, p, 1);
  }
  refreshShadow(ominoState.pos);
}

function updateCar(dt) {
  const boost = keys.has("ShiftLeft") || keys.has("ShiftRight") || (touchStick.active && touchStick.sprint);
  const maxSpeed = boost ? 38 : 22;
  const accel = 20;
  const brake = 28;
  const handbrake = keys.has("Space") || touchJumpQueued;
  touchJumpQueued = false;

  if (keys.has("KeyW") || keys.has("ArrowUp") || (touchStick.active && touchStick.dy < -0.15)) carState.speed += accel * dt;
  else if (keys.has("KeyS") || keys.has("ArrowDown") || (touchStick.active && touchStick.dy > 0.15)) carState.speed -= brake * dt;
  else carState.speed *= Math.max(0, 1 - dt * 2.2);

  if (handbrake) carState.speed *= Math.max(0, 1 - dt * 7.0);
  carState.speed = THREE.MathUtils.clamp(carState.speed, -10, maxSpeed);

  const steerKey = (keys.has("KeyA") || keys.has("ArrowLeft") ? 1 : 0) - (keys.has("KeyD") || keys.has("ArrowRight") ? 1 : 0);
  const steerDir = touchStick.active ? -touchStick.dx : steerKey;
  if (Math.abs(carState.speed) > 0.4) {
    const turnSign = carState.speed >= 0 ? 1 : -1;
    const speedFactor = THREE.MathUtils.clamp(Math.abs(carState.speed) / 6, 0.25, 1.0);
    carState.yaw += steerDir * 2.0 * speedFactor * turnSign * dt;
  }

  const fx = Math.sin(carState.yaw);
  const fz = Math.cos(carState.yaw);
  const beforeX = carState.pos.x, beforeZ = carState.pos.z;
  moveWithSubsteps(carState.pos, fx * carState.speed * dt, fz * carState.speed * dt, 1.35);
  if (Math.hypot(carState.pos.x - beforeX, carState.pos.z - beforeZ) < Math.hypot(fx * carState.speed * dt, fz * carState.speed * dt) - 0.01) {
    carState.speed *= 0.35;
  }

  const ceilingY = ceilingHeightAt(carState.pos.x, carState.pos.y, carState.pos.z, 6.0);
  const maxProbe = carState.pos.y + 1.4;
  const probeY = ceilingY !== null ? Math.min(maxProbe, ceilingY - 0.15) : maxProbe;
  const yCenter = groundHeightAt(carState.pos.x, carState.pos.z, probeY);
  const yFront = groundHeightAt(carState.pos.x + fx * 1.4, carState.pos.z + fz * 1.4, probeY);
  const yRear = groundHeightAt(carState.pos.x - fx * 1.4, carState.pos.z - fz * 1.4, probeY);
  if (yCenter !== null) carState.pos.y = THREE.MathUtils.lerp(carState.pos.y, yCenter, Math.min(1, dt * 16));
  if (yFront !== null && yRear !== null) {
    const targetPitch = -Math.atan2(yFront - yRear, 2.8);
    carState.pitch = THREE.MathUtils.lerp(carState.pitch, targetPitch, Math.min(1, dt * 8));
  }

  car.position.copy(carState.pos);
  car.rotation.set(carState.pitch, carState.yaw, 0, "YXZ");
  car.userData.wheels.forEach((w) => (w.rotation.x += carState.speed * dt * 2.6));
  const cu = car.userData;
  cu.steerVisual = THREE.MathUtils.lerp(cu.steerVisual, steerDir * 0.42, Math.min(1, dt * 10));
  cu.frontPivots.forEach((pv) => (pv.rotation.y = cu.steerVisual));
  const targetRoll = -steerDir * THREE.MathUtils.clamp(carState.speed / 22, -1, 1) * 0.045;
  cu.rollVisual = THREE.MathUtils.lerp(cu.rollVisual, targetRoll, Math.min(1, dt * 7));
  cu.bodyRoot.rotation.z = cu.rollVisual;

  carSpeedEl.textContent = `${Math.round(Math.abs(carState.speed) * 3.6)} km/h`;

  carState.targetCamYawOffset *= Math.exp(-1.5 * dt);
  carState.camYawOffset += (carState.targetCamYawOffset - carState.camYawOffset) * (1 - Math.exp(-14 * dt));
  const camYaw = carState.yaw + carState.camYawOffset;
  tmpEye.set(carState.pos.x - Math.sin(camYaw) * 11.5, carState.pos.y + 4.8, carState.pos.z - Math.cos(camYaw) * 11.5);
  if (ceilingY !== null) tmpEye.y = Math.min(tmpEye.y, ceilingY - 0.45);
  camera.position.lerp(tmpEye, Math.min(1, dt * 7.5));
  camera.lookAt(carState.pos.x + fx * 4.0, carState.pos.y + 1.5, carState.pos.z + fz * 4.0);
  refreshShadow(carState.pos);
}

function updateOrbit(dt) {
  if (orbitGlideTarget) {
    const k = 1 - Math.exp(-8.5 * dt);
    orbit.target.lerp(orbitGlideTarget, k);
    if (orbitGlideCam) camera.position.lerp(orbitGlideCam, k);
    if (orbit.target.distanceTo(orbitGlideTarget) < 0.08 && (!orbitGlideCam || camera.position.distanceTo(orbitGlideCam) < 0.25)) {
      orbitGlideTarget = null;
      orbitGlideCam = null;
    }
  }
  const dist = camera.position.distanceTo(orbit.target);
  const nextNear = THREE.MathUtils.clamp(dist * 0.006, 0.15, 18.0);
  if (Math.abs(camera.near - nextNear) > 0.04) {
    camera.near = nextNear;
    camera.updateProjectionMatrix();
  }
  const boost = keys.has("ShiftLeft") || keys.has("ShiftRight") ? 2.6 : 1.0;
  const speed = Math.max(4, dist * 0.55) * boost;
  tmpFwd.set(0, 0, -1).applyQuaternion(camera.quaternion);
  tmpFwd.y = 0;
  if (tmpFwd.lengthSq() > 1e-6) tmpFwd.normalize();
  tmpRight.set(-tmpFwd.z, 0, tmpFwd.x);
  moveDir.set(0, 0, 0);
  if (keys.has("KeyW") || keys.has("ArrowUp")) moveDir.add(tmpFwd);
  if (keys.has("KeyS") || keys.has("ArrowDown")) moveDir.sub(tmpFwd);
  if (keys.has("KeyD") || keys.has("ArrowRight")) moveDir.add(tmpRight);
  if (keys.has("KeyA") || keys.has("ArrowLeft")) moveDir.sub(tmpRight);
  if (keys.has("Space") || keys.has("KeyE")) moveDir.y += 0.9;
  if (keys.has("KeyC") || keys.has("KeyQ")) moveDir.y -= 0.9;
  if (moveDir.lengthSq() > 0.001) {
    orbitGlideTarget = null;
    orbitGlideCam = null;
    moveDir.normalize().multiplyScalar(speed * dt);
    orbit.target.add(moveDir);
    camera.position.add(moveDir);
  }
  orbit.update();
}

function animate() {
  requestAnimationFrame(animate);
  const elapsed=clock.getDelta();
  const dt=Math.min(.12,elapsed);
  if (!ready) return;
  grassUniforms.uTime.value += dt;

  if (mode === "omino") {
    const n=Math.max(1,Math.ceil(dt*60));
    for (let i=0;i<n;i++) updateOmino(dt/n);
  }
  else if (mode === "car") updateCar(dt);
  else updateOrbit(dt);

  renderer.render(scene, camera);
  renderMinimap2D();

  frameCount++;
  fpsAcc += elapsed;
  if (fpsAcc >= 0.5) {
    statFps.textContent = String(Math.round(frameCount / fpsAcc));
    if (statCalls) statCalls.textContent = String(renderer.info.render.calls);
    frameCount = 0;
    fpsAcc = 0;
  }
}
animate();
