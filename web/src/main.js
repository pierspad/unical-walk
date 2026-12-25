import "./styles.css";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

// --- DOM refs ---
const canvas = document.querySelector("#scene-canvas");
const loadingEl = document.querySelector("#loading");
const loadingBar = document.querySelector("#loading-bar");
const loadingText = document.querySelector("#loading-text");
const presetListEl = document.querySelector("#preset-list");
const zoneListEl = document.querySelector("#zone-list");
const sunSlider = document.querySelector("#sun-slider");
const sunLabel = document.querySelector("#sun-label");
const modeOminoBtn = document.querySelector("#mode-omino");
const modeCarBtn = document.querySelector("#mode-car");
const modeOrbitBtn = document.querySelector("#mode-orbit");
const modeHint = document.querySelector("#mode-hint");
const carTelemetry = document.querySelector("#car-telemetry");
const carSpeedEl = document.querySelector("#car-speed");
const ominoControls = document.querySelector("#omino-controls");
const viewLabelEl = document.querySelector("#view-label");
const toggleFpvBtn = document.querySelector("#toggle-fpv");
const deckUpperBtn = document.querySelector("#deck-upper");
const deckLowerBtn = document.querySelector("#deck-lower");
const resetSpawnBtn = document.querySelector("#reset-spawn");
const statTris = document.querySelector("#stat-tris");
const statFps = document.querySelector("#stat-fps");
const hudEl = document.querySelector("#hud");
const toggleHudBtn = document.querySelector("#toggle-hud");
const minimap = document.querySelector("#minimap");
const mmCtx = minimap.getContext("2d");
const mmZoomBtn = document.querySelector("#mm-zoom-btn");
// Interactive pan & zoom state for the live 3D orthographic minimap!
let mmZoom = 1.0; // 1.0 = full campus, 0.12 = close-up block zoom
let mmCenter = { x: 0, z: 0, initialized: false };
mmZoomBtn?.addEventListener("click", (e) => {
  e.stopPropagation();
  const p = mode === "car" ? carState.pos : ominoState.pos;
  if (mmZoom > 0.45) {
    mmZoom = 0.25;
    mmCenter.x = p.x;
    mmCenter.z = p.z;
    mmZoomBtn.textContent = "Intera";
  } else {
    mmZoom = 1.0;
    const b = manifest?.terrain_bounds_gltf || { x_min: -650, x_max: 560, z_min: -820, z_max: 920 };
    mmCenter.x = (b.x_min + b.x_max) * 0.5;
    mmCenter.z = (b.z_min + b.z_max) * 0.5;
    mmZoomBtn.textContent = "Centra";
  }
});

toggleHudBtn.addEventListener("click", () => {
  hudEl.classList.toggle("collapsed");
  toggleHudBtn.textContent = hudEl.classList.contains("collapsed") ? "+" : "−";
});

// --- Fast Renderer ---
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.25));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.shadowMap.autoUpdate = false; // HUGE FPS win: update only when sun/player moves noticeably
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x88b4e3);
scene.fog = new THREE.FogExp2(0xb6cde5, 0.00048);

// Real PBR environment reflections (PMREM) so glass, solar panels, metals & concrete bounce sky light
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.45;

const camera = new THREE.PerspectiveCamera(58, window.innerWidth / window.innerHeight, 0.25, 9000);
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;
orbit.dampingFactor = 0.08;
orbit.maxDistance = 4800;
orbit.minDistance = 1.0;
orbit.zoomSpeed = 1.45;
orbit.panSpeed = 1.1;

// Lightweight gradient sky dome (10x faster than full Rayleigh/Mie Sky shader)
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

// --- Lighting (compact shadow frustum follows player/car!) ---
const hemiLight = new THREE.HemisphereLight(0xd2e6ff, 0x6c7a5a, 0.85);
scene.add(hemiLight);

const sunLight = new THREE.DirectionalLight(0xfff2dc, 2.7);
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

// Quality presets
function setQuality(q) {
  document.querySelectorAll("[data-q]").forEach((b) => b.classList.toggle("active", b.dataset.q === q));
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

// --- Stylized 3D Omino (Google Maps explorer!) ---
function createOmino() {
  const group = new THREE.Group();
  const skin = new THREE.MeshStandardMaterial({ color: 0xf1c29b, roughness: 0.7 });
  const hoodie = new THREE.MeshStandardMaterial({ color: 0xb84a39, roughness: 0.75 }); // UniCal terracotta!
  const pants = new THREE.MeshStandardMaterial({ color: 0x263242, roughness: 0.85 });
  const shoe = new THREE.MeshStandardMaterial({ color: 0x16181c, roughness: 0.8 });

  const legL = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.72, 0.2), pants);
  legL.position.set(-0.12, 0.42, 0);
  const legR = legL.clone();
  legR.position.x = 0.12;
  const shoeL = new THREE.Mesh(new THREE.BoxGeometry(0.19, 0.12, 0.28), shoe);
  shoeL.position.set(0, -0.36, 0.05);
  legL.add(shoeL);
  legR.add(shoeL.clone());

  const torso = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.62, 0.26), hoodie);
  torso.position.y = 1.08;

  const armL = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.56, 0.15), hoodie);
  armL.position.set(-0.32, 1.08, 0);
  const armR = armL.clone();
  armR.position.x = 0.32;

  const head = new THREE.Mesh(new THREE.SphereGeometry(0.19, 12, 10), skin);
  head.position.y = 1.59;

  group.add(legL, legR, torso, armL, armR, head);
  group.traverse((m) => {
    if (m.isMesh) m.castShadow = true;
  });
  group.userData = { legL, legR, armL, armR, walkPhase: 0 };
  return group;
}

// --- Stylized 3D Compact Car ---
function createCar() {
  const g = new THREE.Group();
  const bodyMat = new THREE.MeshStandardMaterial({ color: 0xb84a39, roughness: 0.32, metalness: 0.38 });
  const roofMat = new THREE.MeshStandardMaterial({ color: 0xf2f2f0, roughness: 0.35, metalness: 0.15 });
  const glassMat = new THREE.MeshStandardMaterial({ color: 0x1e2c3a, roughness: 0.08, metalness: 0.85 });
  const wheelMat = new THREE.MeshStandardMaterial({ color: 0x191b1f, roughness: 0.85 });
  const headMat = new THREE.MeshBasicMaterial({ color: 0xfff6d2 });
  const tailMat = new THREE.MeshBasicMaterial({ color: 0xe63b2e });

  const chassis = new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.68, 4.15), bodyMat);
  chassis.position.y = 0.68;
  const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.66, 0.58, 2.05), glassMat);
  cabin.position.set(0, 1.26, -0.2);
  const roof = new THREE.Mesh(new THREE.BoxGeometry(1.68, 0.12, 1.95), roofMat);
  roof.position.set(0, 1.56, -0.2);

  const hl1 = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.16, 0.08), headMat);
  hl1.position.set(-0.62, 0.72, 2.08);
  const hl2 = hl1.clone();
  hl2.position.x = 0.62;
  const tl1 = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.16, 0.08), tailMat);
  tl1.position.set(-0.62, 0.74, -2.08);
  const tl2 = tl1.clone();
  tl2.position.x = 0.62;

  const wGeo = new THREE.CylinderGeometry(0.36, 0.36, 0.24, 14);
  wGeo.rotateZ(Math.PI / 2);
  const wheels = [];
  for (const [wx, wz] of [[-0.96, 1.26], [0.96, 1.26], [-0.96, -1.26], [0.96, -1.26]]) {
    const w = new THREE.Mesh(wGeo, wheelMat);
    w.position.set(wx, 0.36, wz);
    g.add(w);
    wheels.push(w);
  }
  g.add(chassis, cabin, roof, hl1, hl2, tl1, tl2);
  g.traverse((m) => {
    if (m.isMesh) m.castShadow = true;
  });
  g.userData = { wheels };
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
let fpv = false;
let walkableMeshes = [];
let manifest = null;
const raycaster = new THREE.Raycaster();
const downDir = new THREE.Vector3(0, -1, 0);

const ominoState = {
  pos: new THREE.Vector3(0, 25, 0),
  yaw: 0,
  velY: 0,
  grounded: true,
  camYaw: 0,
  camPitch: 0.28,
  camDist: 8.5,
  targetWalk: null,
};

const carState = {
  pos: new THREE.Vector3(35, 10, 0),
  yaw: 0,
  speed: 0,
  pitch: 0,
  camYawOffset: 0,
};

let currentDeck = "upper"; // 'upper' (Ponte Scoperto) | 'lower' (Ponte Coperto)
function setDeckLevel(level) {
  currentDeck = level;
  deckUpperBtn?.classList.toggle("active", level === "upper");
  deckLowerBtn?.classList.toggle("active", level === "lower");
  const isCar = mode === "car";
  const targetPos = isCar ? carState.pos : ominoState.pos;
  const fallback = level === "lower" ? manifest?.spawns?.omino_covered : manifest?.spawns?.omino;
  // Move strictly below upper deck when switching to 'lower' so raycast hits the covered deck!
  const probeY = level === "lower" ? targetPos.y - 1.2 : targetPos.y + 18.0;
  let gy = groundHeightAt(targetPos.x, targetPos.z, probeY);
  if (gy === null || (level === "lower" && Math.abs(gy - targetPos.y) < 1.0)) {
    // Fallback to center covered bridge spawn if user isn't currently on the bridge spine
    if (fallback) {
      targetPos.set(fallback.pos[0], fallback.pos[1], fallback.pos[2]);
      const yaw = Math.atan2(fallback.heading[0], fallback.heading[2]);
      if (isCar) carState.yaw = yaw;
      else {
        ominoState.yaw = yaw;
        ominoState.camYaw = yaw + Math.PI;
      }
      refreshShadow(targetPos, true);
      return;
    }
  } else {
    targetPos.y = gy + 0.05;
  }
  if (!isCar) {
    ominoState.velY = 0;
    ominoState.grounded = true;
    ominoState.targetWalk = null;
  } else {
    carState.speed = 0;
  }
  refreshShadow(targetPos, true);
}
deckUpperBtn?.addEventListener("click", () => setDeckLevel("upper"));
deckLowerBtn?.addEventListener("click", () => setDeckLevel("lower"));

const keys = new Set();
window.addEventListener("keydown", (e) => {
  keys.add(e.code);
  if (e.code === "Digit1") setMode("omino");
  if (e.code === "Digit2") setMode("car");
  if (e.code === "Digit3") setMode("orbit");
  if (e.code === "KeyV" && mode === "omino") toggleFpv();
  if (e.code === "KeyL") setDeckLevel(currentDeck === "upper" ? "lower" : "upper");
});
window.addEventListener("keyup", (e) => keys.delete(e.code));

// Compact building AABB collision resolver so Omino & Car slide off walls instead of ghosting through Cubi
function resolveBuildingCollision(pos, radius = 0.6) {
  const cols = manifest?.colliders;
  if (!cols || !cols.length) return;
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
        // Inside box: push out along nearest edge
        const dl = pos.x - x0, dr = x1 - pos.x, dt = pos.z - z0, db = z1 - pos.z;
        const m = Math.min(dl, dr, dt, db);
        if (m === dl) pos.x = x0 - radius;
        else if (m === dr) pos.x = x1 + radius;
        else if (m === dt) pos.z = z0 - radius;
        else pos.z = z1 + radius;
      }
    }
  }
  // Wall-segment colliders for ENTERABLE Cubi (leaves front entrance doorway OPEN!)
  const walls = manifest?.wall_colliders;
  if (walls && walls.length) {
    for (let i = 0; i < walls.length; i++) {
      const [ax, az, bx, bz, y0, y1] = walls[i];
      if (pos.y < y0 || pos.y > y1) continue;
      const abx = bx - ax, abz = bz - az;
      const ab2 = abx * abx + abz * abz;
      if (ab2 < 1e-6) continue;
      const t = THREE.MathUtils.clamp(((pos.x - ax) * abx + (pos.z - az) * abz) / ab2, 0, 1);
      const px = ax + abx * t;
      const pz = az + abz * t;
      const dx = pos.x - px, dz = pos.z - pz;
      const d2 = dx * dx + dz * dz;
      const minD = radius + 0.22;
      if (d2 < minD * minD && d2 > 1e-6) {
        const d = Math.sqrt(d2);
        pos.x += (dx / d) * (minD - d);
        pos.z += (dz / d) * (minD - d);
      }
    }
  }
}

function groundHeightAt(x, z, fromY = 260) {
  if (!walkableMeshes.length) return null;
  raycaster.set(new THREE.Vector3(x, fromY, z), downDir);
  raycaster.far = fromY + 120;
  const hits = raycaster.intersectObjects(walkableMeshes, false);
  return hits.length ? hits[0].point.y : null;
}

function toggleFpv() {
  fpv = !fpv;
  viewLabelEl.textContent = fpv ? "1ª Persona" : "3ª Persona";
  omino.visible = !fpv && mode === "omino";
}
toggleFpvBtn.addEventListener("click", toggleFpv);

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

  if (mode === "omino") {
    modeHint.textContent = "WASD muovi · Click a terra per camminarci · V 1ª/3ª · Shift corri · Trascina camera";
  } else if (mode === "car") {
    modeHint.textContent = "W/S accelera-frena · A/D sterza · Spazio freno a mano · Shift boost";
  } else {
    modeHint.textContent = "Trascina ruota · Rotella zoom · Destro pan";
    const target = car.visible ? car.position : omino.position;
    orbit.target.copy(target);
    camera.position.copy(target).add(new THREE.Vector3(120, 85, -140));
    orbit.update();
  }
}

modeOminoBtn.addEventListener("click", () => setMode("omino"));
modeCarBtn.addEventListener("click", () => setMode("car"));
modeOrbitBtn.addEventListener("click", () => setMode("orbit"));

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
    const s = manifest.spawns.omino;
    const gy = groundHeightAt(s.pos[0], s.pos[2], s.pos[1] + 25) ?? s.pos[1];
    ominoState.pos.set(s.pos[0], gy, s.pos[2]);
    ominoState.yaw = Math.atan2(s.heading[0], s.heading[2]);
    ominoState.camYaw = ominoState.yaw + Math.PI;
    ominoState.targetWalk = null;
    omino.position.copy(ominoState.pos);
    refreshShadow(ominoState.pos, true);
  }
}
resetSpawnBtn.addEventListener("click", resetActiveSpawn);

// Mouse drag camera look + click-to-walk on ground/bridge
let dragging = false;
let dragMoved = 0;
let lastX = 0;
let lastY = 0;
const ptrNdc = new THREE.Vector2();

renderer.domElement.addEventListener("pointerdown", (e) => {
  if (mode === "orbit" || e.button !== 0) return;
  dragging = true;
  dragMoved = 0;
  lastX = e.clientX;
  lastY = e.clientY;
});
window.addEventListener("pointerup", (e) => {
  if (!dragging) return;
  dragging = false;
  // Click-to-walk in Omino mode (like Google Maps!)
  if (mode === "omino" && dragMoved < 6 && walkableMeshes.length) {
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
window.addEventListener("pointermove", (e) => {
  if (!dragging) return;
  const dx = e.clientX - lastX;
  const dy = e.clientY - lastY;
  dragMoved += Math.hypot(dx, dy);
  lastX = e.clientX;
  lastY = e.clientY;
  if (mode === "omino") {
    ominoState.camYaw -= dx * 0.0042;
    ominoState.camPitch = THREE.MathUtils.clamp(ominoState.camPitch + dy * 0.0038, -0.35, 1.15);
  } else if (mode === "car") {
    carState.camYawOffset -= dx * 0.004;
  }
});
renderer.domElement.addEventListener("wheel", (e) => {
  if (mode === "omino") {
    ominoState.camDist = THREE.MathUtils.clamp(ominoState.camDist + e.deltaY * 0.015, 2.2, 34);
  }
}, { passive: true });

// --- Real 3D Top-Down Orthographic Minimap Camera (low-overhead scissor viewport!) ---
const miniCam = new THREE.OrthographicCamera(-650, 650, 820, -820, 10, 1200);
miniCam.up.set(0, 0, -1); // North-up

function getMiniBounds() {
  const b = manifest?.terrain_bounds_gltf || { x_min: -650, x_max: 560, z_min: -820, z_max: 920 };
  const fullW = b.x_max - b.x_min;
  const fullH = b.z_max - b.z_min;
  if (!mmCenter.initialized) {
    mmCenter.x = (b.x_min + b.x_max) * 0.5;
    mmCenter.z = (b.z_min + b.z_max) * 0.5;
    mmCenter.initialized = true;
  }
  const halfW = fullW * 0.5 * mmZoom;
  const halfH = fullH * 0.5 * mmZoom;
  mmCenter.x = THREE.MathUtils.clamp(mmCenter.x, b.x_min + halfW * 0.2, b.x_max - halfW * 0.2);
  mmCenter.z = THREE.MathUtils.clamp(mmCenter.z, b.z_min + halfH * 0.2, b.z_max - halfH * 0.2);
  return {
    x_min: mmCenter.x - halfW,
    x_max: mmCenter.x + halfW,
    z_min: mmCenter.z - halfH,
    z_max: mmCenter.z + halfH,
  };
}

function worldToMap(x, z) {
  const b = getMiniBounds();
  const u = (x - b.x_min) / (b.x_max - b.x_min);
  const v = (z - b.z_min) / (b.z_max - b.z_min);
  return [u * minimap.width, v * minimap.height];
}
function mapToWorld(mx, my) {
  const b = getMiniBounds();
  const x = b.x_min + (mx / minimap.width) * (b.x_max - b.x_min);
  const z = b.z_min + (my / minimap.height) * (b.z_max - b.z_min);
  return [x, z];
}

// Mouse wheel zoom + drag pan + short-click teleport on the 3D minimap!
let mmDragging = false;
let mmMoved = 0;
let mmLastX = 0;
let mmLastY = 0;

minimap.addEventListener("wheel", (e) => {
  e.preventDefault();
  e.stopPropagation();
  const factor = e.deltaY > 0 ? 1.18 : 0.85;
  mmZoom = THREE.MathUtils.clamp(mmZoom * factor, 0.12, 1.0);
  if (mmZoomBtn) mmZoomBtn.textContent = mmZoom < 0.85 ? "Intera" : "Centra";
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
  const b = getMiniBounds();
  mmCenter.x -= (dx / minimap.width) * (b.x_max - b.x_min);
  mmCenter.z -= (dy / minimap.height) * (b.z_max - b.z_min);
});
window.addEventListener("pointerup", (e) => {
  if (!mmDragging) return;
  mmDragging = false;
  if (mmMoved < 6) {
    const rect = minimap.getBoundingClientRect();
    const [wx, wz] = mapToWorld(e.clientX - rect.left, e.clientY - rect.top);
    const gy = groundHeightAt(wx, wz, 220);
    if (gy === null) return;
    if (mode === "car") {
      carState.pos.set(wx, gy, wz);
      carState.speed = 0;
      refreshShadow(carState.pos, true);
    } else {
      ominoState.pos.set(wx, gy, wz);
      ominoState.targetWalk = null;
      if (mode === "orbit") setMode("omino");
      refreshShadow(ominoState.pos, true);
    }
  }
});

function renderMinimap3D() {
  const rect = minimap.getBoundingClientRect();
  if (rect.width < 10 || rect.height < 10) return;

  const b = getMiniBounds();
  const cx = (b.x_min + b.x_max) * 0.5;
  const cz = (b.z_min + b.z_max) * 0.5;
  const halfW = (b.x_max - b.x_min) * 0.5;
  const halfH = (b.z_max - b.z_min) * 0.5;
  miniCam.left = -halfW;
  miniCam.right = halfW;
  miniCam.top = halfH;
  miniCam.bottom = -halfH;
  miniCam.position.set(cx, 520, cz);
  miniCam.lookAt(cx, 0, cz);
  miniCam.updateProjectionMatrix();

  // Render live 3D campus straight behind the transparent minimap canvas!
  const vpX = rect.left;
  const vpY = window.innerHeight - rect.bottom;
  const prevFog = scene.fog;
  scene.fog = null;
  renderer.setScissorTest(true);
  renderer.setViewport(vpX, vpY, rect.width, rect.height);
  renderer.setScissor(vpX, vpY, rect.width, rect.height);
  renderer.render(scene, miniCam);
  renderer.setScissorTest(false);
  renderer.setViewport(0, 0, window.innerWidth, window.innerHeight);
  scene.fog = prevFog;

  // Transparent overlay: player/car beacon + heading arrow + click target ring
  const w = minimap.width;
  const h = minimap.height;
  mmCtx.clearRect(0, 0, w, h);

  if (mode === "omino" && ominoState.targetWalk) {
    const [tx, ty] = worldToMap(ominoState.targetWalk.x, ominoState.targetWalk.z);
    mmCtx.strokeStyle = "#ffd166";
    mmCtx.lineWidth = 2;
    mmCtx.beginPath();
    mmCtx.arc(tx, ty, 5, 0, Math.PI * 2);
    mmCtx.stroke();
  }

  const p = mode === "car" ? carState.pos : ominoState.pos;
  const yaw = mode === "car" ? carState.yaw : ominoState.yaw;
  const [px, py] = worldToMap(p.x, p.z);
  mmCtx.save();
  mmCtx.translate(px, py);
  mmCtx.rotate(-yaw + Math.PI);
  mmCtx.fillStyle = mode === "car" ? "#4cc9f0" : "#ffd166";
  mmCtx.strokeStyle = "#0e1319";
  mmCtx.lineWidth = 2;
  mmCtx.beginPath();
  mmCtx.moveTo(0, -8);
  mmCtx.lineTo(6, 6);
  mmCtx.lineTo(0, 3);
  mmCtx.lineTo(-6, 6);
  mmCtx.closePath();
  mmCtx.fill();
  mmCtx.stroke();
  mmCtx.restore();
}

const ZONE_LABELS = {
  UniCal_Terrain: "Terreno",
  UniCal_GroundLayers: "Strade / Aree",
  Ponte_Pietro_Bucci: "Ponte Bucci",
  UniCal_Cubi: "Cubi",
  UniCal_CubiFloors: "Interni Cubi",
  UniCal_Landmarks: "Landmark",
  UniCal_Context: "Contesto",
  UniCal_Trees: "Alberi",
  UniCal_Streetlights: "Lampioni",
};

function goToPreset(p) {
  if (p.mode === "walk") {
    // Raycast from just above preset eye/target height so 'Ponte Coperto (Sotto)' stays on the LOWER deck!
    const isCovered = p.id === "bridge_covered";
    currentDeck = isCovered ? "lower" : "upper";
    deckUpperBtn?.classList.toggle("active", !isCovered);
    deckLowerBtn?.classList.toggle("active", isCovered);
    const gy = groundHeightAt(p.pos[0], p.pos[2], p.pos[1] + 1.2) ?? p.pos[1];
    ominoState.pos.set(p.pos[0], gy, p.pos[2]);
    const dx = p.target[0] - p.pos[0];
    const dz = p.target[2] - p.pos[2];
    ominoState.yaw = Math.atan2(dx, dz);
    ominoState.camYaw = ominoState.yaw + Math.PI;
    ominoState.targetWalk = null;
    setMode("omino");
    refreshShadow(ominoState.pos, true);
  } else {
    camera.position.set(p.pos[0], p.pos[1], p.pos[2]);
    orbit.target.set(p.target[0], p.target[1], p.target[2]);
    setMode("orbit");
    orbit.update();
    refreshShadow(orbit.target, true);
  }
  document.querySelectorAll("#preset-list button").forEach((b) => b.classList.toggle("active", b.dataset.presetId === p.id));
}

// --- Load Scene ---
async function init() {
  try {
    const res = await fetch("./models/manifest.json");
    if (res.ok) manifest = await res.json();
  } catch (err) {
    console.warn("Manifest warning:", err);
  }
  if (manifest?.totals?.triangles) statTris.textContent = manifest.totals.triangles.toLocaleString("it-IT");

  const loader = new GLTFLoader();
  loader.load(
    "./models/unical_campus.glb",
    (gltf) => {
      const root = gltf.scene;
      scene.add(root);

      const zoneGroups = new Map();
      walkableMeshes = [];
      root.traverse((obj) => {
        if (!obj.isMesh) return;
        const parentName = obj.parent && obj.parent !== root ? obj.parent.name : obj.name;
        const isGround = parentName.includes("Terrain") || parentName.includes("GroundLayers") || parentName.includes("CubiFloors");
        const isBridge = parentName.includes("Ponte_Pietro_Bucci");
        obj.castShadow = !isGround;
        obj.receiveShadow = true;
        if (isGround || isBridge) walkableMeshes.push(obj);
        if (!zoneGroups.has(parentName)) zoneGroups.set(parentName, []);
        zoneGroups.get(parentName).push(obj);
      });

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

      // Initialize both Omino & Car on real surfaces right away!
      if (manifest?.spawns) {
        const os = manifest.spawns.omino;
        const ogy = groundHeightAt(os.pos[0], os.pos[2], os.pos[1] + 25) ?? os.pos[1];
        ominoState.pos.set(os.pos[0], ogy, os.pos[2]);
        ominoState.yaw = Math.atan2(os.heading[0], os.heading[2]);
        ominoState.camYaw = ominoState.yaw + Math.PI;
        omino.position.copy(ominoState.pos);

        const cs = manifest.spawns.car;
        const cgy = groundHeightAt(cs.pos[0], cs.pos[2], cs.pos[1] + 60) ?? cs.pos[1];
        carState.pos.set(cs.pos[0], cgy, cs.pos[2]);
        carState.yaw = Math.atan2(cs.heading[0], cs.heading[2]);
        car.position.copy(carState.pos);
      }

      setMode("omino");
      refreshShadow(ominoState.pos, true);
      loadingBar.style.width = "100%";
      loadingText.textContent = "Pronto!";
      setTimeout(() => loadingEl.classList.add("hidden"), 200);
    },
    (xhr) => {
      if (xhr.total) {
        const pct = Math.min(98, Math.round((xhr.loaded / xhr.total) * 100));
        loadingBar.style.width = `${pct}%`;
        loadingText.textContent = `Download scena 3D… ${pct}% (${(xhr.loaded / 1048576).toFixed(1)} MB)`;
      }
    },
    (err) => {
      console.error(err);
      loadingText.textContent = "Errore caricamento scena. Esegui ./start.sh --rebuild.";
    }
  );
}
init();

window.addEventListener("resize", () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

// --- Main Loop ---
const clock = new THREE.Clock();
let frameCount = 0;
let fpsAcc = 0;
const tmpFwd = new THREE.Vector3();
const tmpRight = new THREE.Vector3();
const moveDir = new THREE.Vector3();

function updateOmino(dt) {
  let moving = false;
  moveDir.set(0, 0, 0);
  tmpFwd.set(-Math.sin(ominoState.camYaw), 0, -Math.cos(ominoState.camYaw));
  tmpRight.set(Math.cos(ominoState.camYaw), 0, -Math.sin(ominoState.camYaw));

  if (keys.has("KeyW") || keys.has("ArrowUp")) moveDir.add(tmpFwd);
  if (keys.has("KeyS") || keys.has("ArrowDown")) moveDir.sub(tmpFwd);
  if (keys.has("KeyD") || keys.has("ArrowRight")) moveDir.add(tmpRight);
  if (keys.has("KeyA") || keys.has("ArrowLeft")) moveDir.sub(tmpRight);

  const sprint = keys.has("ShiftLeft") || keys.has("ShiftRight");
  const speed = sprint ? 15.0 : 6.2;

  if (moveDir.lengthSq() > 0.001) {
    ominoState.targetWalk = null;
    markerRing.visible = false;
    moveDir.normalize();
    ominoState.pos.addScaledVector(moveDir, speed * dt);
    ominoState.yaw = Math.atan2(moveDir.x, moveDir.z);
    moving = true;
  } else if (ominoState.targetWalk) {
    const dx = ominoState.targetWalk.x - ominoState.pos.x;
    const dz = ominoState.targetWalk.z - ominoState.pos.z;
    const dist = Math.hypot(dx, dz);
    if (dist > 0.65) {
      moveDir.set(dx / dist, 0, dz / dist);
      ominoState.pos.addScaledVector(moveDir, (dist > 15 ? 13 : 6.8) * dt);
      ominoState.yaw = Math.atan2(moveDir.x, moveDir.z);
      moving = true;
    } else {
      ominoState.targetWalk = null;
      markerRing.visible = false;
    }
  }

  // Gravity & surface snap — cast strictly from just above waist/head (+2.4 m) so walking UNDER Ponte Bucci
  // on the covered lower deck NEVER snaps you back up onto the upper deck roof!
  const gy = groundHeightAt(ominoState.pos.x, ominoState.pos.z, ominoState.pos.y + 2.4);
  if (keys.has("Space") && ominoState.grounded) {
    ominoState.velY = 6.2;
    ominoState.grounded = false;
  }
  ominoState.velY -= 16.5 * dt;
  ominoState.pos.y += ominoState.velY * dt;
  resolveBuildingCollision(ominoState.pos, 0.55);
  if (gy !== null && ominoState.pos.y <= gy + 0.02) {
    ominoState.pos.y = gy;
    ominoState.velY = 0;
    ominoState.grounded = true;
  } else if (gy !== null && ominoState.pos.y - gy < 1.2 && ominoState.velY <= 0) {
    ominoState.pos.y = gy;
    ominoState.velY = 0;
    ominoState.grounded = true;
  }

  omino.position.copy(ominoState.pos);
  omino.rotation.y = ominoState.yaw;

  // Walk limb animation
  const u = omino.userData;
  if (moving && ominoState.grounded) {
    u.walkPhase += dt * (sprint ? 14 : 9);
    const s = Math.sin(u.walkPhase) * 0.52;
    u.legL.rotation.x = s; u.legR.rotation.x = -s;
    u.armL.rotation.x = -s * 0.8; u.armR.rotation.x = s * 0.8;
  } else {
    u.legL.rotation.x *= 0.82; u.legR.rotation.x *= 0.82;
    u.armL.rotation.x *= 0.82; u.armR.rotation.x *= 0.82;
  }

  // Camera follow
  if (fpv) {
    const eye = ominoState.pos.clone().add(new THREE.Vector3(0, 1.68, 0));
    camera.position.copy(eye);
    const look = eye.clone().add(new THREE.Vector3(-Math.sin(ominoState.camYaw) * Math.cos(ominoState.camPitch), -Math.sin(ominoState.camPitch), -Math.cos(ominoState.camYaw) * Math.cos(ominoState.camPitch)));
    camera.lookAt(look);
  } else {
    const lookTarget = ominoState.pos.clone().add(new THREE.Vector3(0, 1.55, 0));
    const offset = new THREE.Vector3(
      Math.sin(ominoState.camYaw) * Math.cos(ominoState.camPitch) * ominoState.camDist,
      Math.sin(ominoState.camPitch) * ominoState.camDist + 1.4,
      Math.cos(ominoState.camYaw) * Math.cos(ominoState.camPitch) * ominoState.camDist
    );
    camera.position.lerp(lookTarget.clone().add(offset), Math.min(1, dt * 10));
    if (currentDeck === "lower") {
      // Keep 3rd-person camera comfortably under the upper bridge soffit on Ponte Coperto
      camera.position.y = Math.min(camera.position.y, ominoState.pos.y + 3.15);
    }
    camera.lookAt(lookTarget);
  }
  if (markerRing.visible) {
    const p = 0.9 + Math.sin(performance.now() * 0.006) * 0.16;
    markerRing.scale.set(p, p, 1);
  }
  refreshShadow(ominoState.pos);
}

function updateCar(dt) {
  const boost = keys.has("ShiftLeft") || keys.has("ShiftRight");
  const maxSpeed = boost ? 32 : 20; // m/s (~72-115 km/h)
  const accel = 18;
  const brake = 28;
  const handbrake = keys.has("Space");

  if (keys.has("KeyW") || keys.has("ArrowUp")) carState.speed += accel * dt;
  else if (keys.has("KeyS") || keys.has("ArrowDown")) carState.speed -= brake * dt;
  else carState.speed *= Math.max(0, 1 - dt * 2.2);

  if (handbrake) carState.speed *= Math.max(0, 1 - dt * 7.0);
  carState.speed = THREE.MathUtils.clamp(carState.speed, -10, maxSpeed);

  const steerDir = (keys.has("KeyA") || keys.has("ArrowLeft") ? 1 : 0) - (keys.has("KeyD") || keys.has("ArrowRight") ? 1 : 0);
  if (Math.abs(carState.speed) > 0.4) {
    const turnSign = carState.speed >= 0 ? 1 : -1;
    const speedFactor = THREE.MathUtils.clamp(Math.abs(carState.speed) / 6, 0.25, 1.0);
    carState.yaw += steerDir * 2.0 * speedFactor * turnSign * dt;
  }

  const fx = Math.sin(carState.yaw);
  const fz = Math.cos(carState.yaw);
  carState.pos.x += fx * carState.speed * dt;
  carState.pos.z += fz * carState.speed * dt;
  const beforeX = carState.pos.x, beforeZ = carState.pos.z;
  resolveBuildingCollision(carState.pos, 1.35);
  if (Math.hypot(carState.pos.x - beforeX, carState.pos.z - beforeZ) > 0.01) {
    carState.speed *= 0.35;
  }

  // Dual-axle raycast strictly from car roof height (+2.4 m) so driving UNDER Ponte Bucci stays below!
  const yCenter = groundHeightAt(carState.pos.x, carState.pos.z, carState.pos.y + 2.4);
  const yFront = groundHeightAt(carState.pos.x + fx * 1.4, carState.pos.z + fz * 1.4, carState.pos.y + 2.4);
  const yRear = groundHeightAt(carState.pos.x - fx * 1.4, carState.pos.z - fz * 1.4, carState.pos.y + 2.4);
  if (yCenter !== null) carState.pos.y = THREE.MathUtils.lerp(carState.pos.y, yCenter, Math.min(1, dt * 16));
  if (yFront !== null && yRear !== null) {
    const targetPitch = -Math.atan2(yFront - yRear, 2.8);
    carState.pitch = THREE.MathUtils.lerp(carState.pitch, targetPitch, Math.min(1, dt * 8));
  }

  car.position.copy(carState.pos);
  car.rotation.set(carState.pitch, carState.yaw, 0, "YXZ");
  car.userData.wheels.forEach((w) => (w.rotation.x += carState.speed * dt * 2.4));

  carSpeedEl.textContent = `${Math.round(Math.abs(carState.speed) * 3.6)} km/h`;

  // Smooth chase cam
  carState.camYawOffset *= Math.max(0, 1 - dt * 1.4);
  const camYaw = carState.yaw + carState.camYawOffset;
  const backPos = new THREE.Vector3(carState.pos.x - Math.sin(camYaw) * 11.5, carState.pos.y + 4.8, carState.pos.z - Math.cos(camYaw) * 11.5);
  camera.position.lerp(backPos, Math.min(1, dt * 7.5));
  if (currentDeck === "lower") {
    camera.position.y = Math.min(camera.position.y, carState.pos.y + 3.15);
  }
  camera.lookAt(carState.pos.x + fx * 4.0, carState.pos.y + 1.5, carState.pos.z + fz * 4.0);
  refreshShadow(carState.pos);
}

function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(0.05, clock.getDelta());
  if (mode === "omino") updateOmino(dt);
  else if (mode === "car") updateCar(dt);
  else orbit.update();

  renderer.render(scene, camera);
  renderMinimap3D();

  frameCount++;
  fpsAcc += dt;
  if (fpsAcc >= 0.5) {
    statFps.textContent = String(Math.round(frameCount / fpsAcc));
    frameCount = 0;
    fpsAcc = 0;
  }
}
animate();
