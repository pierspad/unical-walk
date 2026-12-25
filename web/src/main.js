import "./styles.css";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { Sky } from "three/examples/jsm/objects/Sky.js";

const canvas = document.querySelector("#scene-canvas");
const loadingEl = document.querySelector("#loading");
const loadingBar = document.querySelector("#loading-bar");
const loadingText = document.querySelector("#loading-text");
const presetListEl = document.querySelector("#preset-list");
const zoneListEl = document.querySelector("#zone-list");
const sunSlider = document.querySelector("#sun-slider");
const sunLabel = document.querySelector("#sun-label");
const modeOrbitBtn = document.querySelector("#mode-orbit");
const modeWalkBtn = document.querySelector("#mode-walk");
const modeHint = document.querySelector("#mode-hint");
const statTris = document.querySelector("#stat-tris");
const statFps = document.querySelector("#stat-fps");
const hudEl = document.querySelector("#hud");
const toggleHudBtn = document.querySelector("#toggle-hud");

toggleHudBtn.addEventListener("click", () => {
  hudEl.classList.toggle("collapsed");
  toggleHudBtn.textContent = hudEl.classList.contains("collapsed") ? "+" : "−";
});

// Renderer setup (clean ACES filmic look, crisp shadows)
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0xcbd9ea, 0.00042);

const camera = new THREE.PerspectiveCamera(54, window.innerWidth / window.innerHeight, 0.4, 5000);
camera.position.set(360, 180, 420);

const orbit = new OrbitControls(camera, renderer.domElement);
orbit.enableDamping = true;
orbit.dampingFactor = 0.06;
orbit.maxDistance = 2400;
orbit.minDistance = 4;

// Atmospheric Sky
const sky = new Sky();
sky.scale.setScalar(8000);
scene.add(sky);
const skyUniforms = sky.material.uniforms;
skyUniforms["turbidity"].value = 3.2;
skyUniforms["rayleigh"].value = 1.4;
skyUniforms["mieCoefficient"].value = 0.004;
skyUniforms["mieDirectionalG"].value = 0.82;

// Lighting
const hemiLight = new THREE.HemisphereLight(0xcbe2ff, 0x6f6858, 0.72);
scene.add(hemiLight);

const sunLight = new THREE.DirectionalLight(0xfff1dc, 3.0);
sunLight.castShadow = true;
sunLight.shadow.mapSize.set(2048, 2048);
sunLight.shadow.camera.near = 20;
sunLight.shadow.camera.far = 2600;
const shadowBound = 850;
sunLight.shadow.camera.left = -shadowBound;
sunLight.shadow.camera.right = shadowBound;
sunLight.shadow.camera.top = shadowBound;
sunLight.shadow.camera.bottom = -shadowBound;
sunLight.shadow.bias = -0.0005;
sunLight.shadow.normalBias = 0.25;
scene.add(sunLight);

const sunVec = new THREE.Vector3();
function updateSun(hourFloat) {
  const h = Math.floor(hourFloat);
  const m = Math.round((hourFloat - h) * 60);
  sunLabel.textContent = `${String(h).padStart(2, "0")}:${String(m === 60 ? 0 : m).padStart(2, "0")}`;

  // Approximate Calabrian summer-afternoon sun arc
  const t = (hourFloat - 6.0) / 14.0; // 0..1 across day
  const elevDeg = Math.max(4, Math.sin(Math.min(1, Math.max(0, t)) * Math.PI) * 62);
  const azDeg = 95 + t * 185;
  const phi = THREE.MathUtils.degToRad(90 - elevDeg);
  const theta = THREE.MathUtils.degToRad(azDeg);
  sunVec.setFromSphericalCoords(1, phi, theta);

  skyUniforms["sunPosition"].value.copy(sunVec);
  sunLight.position.copy(sunVec).multiplyScalar(950);

  const warmth = THREE.MathUtils.clamp((elevDeg - 4) / 30, 0, 1);
  sunLight.color.setRGB(1.0, 0.72 + warmth * 0.25, 0.48 + warmth * 0.42);
  sunLight.intensity = 1.2 + warmth * 2.1;
  hemiLight.intensity = 0.45 + warmth * 0.35;
  scene.fog.color.setRGB(0.68 + warmth * 0.14, 0.68 + warmth * 0.17, 0.72 + warmth * 0.20);
}
sunSlider.addEventListener("input", () => updateSun(parseFloat(sunSlider.value)));
updateSun(parseFloat(sunSlider.value));

// Walk / Fly controls (WASD + Q/E + Shift + Mouse drag/pointer-lock)
let mode = "orbit";
const keys = new Set();
let yaw = 0;
let pitch = 0;
let isDraggingWalk = false;
let lastMouseX = 0;
let lastMouseY = 0;

function setMode(nextMode) {
  mode = nextMode;
  modeOrbitBtn.classList.toggle("active", mode === "orbit");
  modeWalkBtn.classList.toggle("active", mode === "walk");
  orbit.enabled = mode === "orbit";
  if (mode === "walk") {
    const euler = new THREE.Euler().setFromQuaternion(camera.quaternion, "YXZ");
    pitch = euler.x;
    yaw = euler.y;
    modeHint.textContent = "WASD muovi · Q/E quota · Shift veloce · Trascina per guardarti intorno";
  } else {
    const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
    orbit.target.copy(camera.position).addScaledVector(forward, 120);
    orbit.update();
    modeHint.textContent = "Trascina per ruotare · Rotella per zoom · Destro per pan";
  }
}

modeOrbitBtn.addEventListener("click", () => setMode("orbit"));
modeWalkBtn.addEventListener("click", () => setMode("walk"));

window.addEventListener("keydown", (e) => keys.add(e.code));
window.addEventListener("keyup", (e) => keys.delete(e.code));

renderer.domElement.addEventListener("pointerdown", (e) => {
  if (mode === "walk" && e.button === 0) {
    isDraggingWalk = true;
    lastMouseX = e.clientX;
    lastMouseY = e.clientY;
  }
});
window.addEventListener("pointerup", () => {
  isDraggingWalk = false;
});
window.addEventListener("pointermove", (e) => {
  if (mode !== "walk" || !isDraggingWalk) return;
  const dx = e.clientX - lastMouseX;
  const dy = e.clientY - lastMouseY;
  lastMouseX = e.clientX;
  lastMouseY = e.clientY;
  yaw -= dx * 0.0032;
  pitch = THREE.MathUtils.clamp(pitch - dy * 0.0032, -Math.PI * 0.48, Math.PI * 0.48);
  camera.quaternion.setFromEuler(new THREE.Euler(pitch, yaw, 0, "YXZ"));
});

const ZONE_LABELS = {
  UniCal_Terrain: "Terreno",
  UniCal_GroundLayers: "Strade / Aree",
  Ponte_Pietro_Bucci: "Ponte Bucci",
  UniCal_Cubi: "Cubi",
  UniCal_Landmarks: "Landmark",
  UniCal_Context: "Contesto",
  UniCal_Trees: "Alberi",
  UniCal_Streetlights: "Illuminazione",
};

function goToPreset(preset) {
  camera.position.set(preset.pos[0], preset.pos[1], preset.pos[2]);
  const target = new THREE.Vector3(preset.target[0], preset.target[1], preset.target[2]);
  orbit.target.copy(target);
  camera.lookAt(target);
  setMode(preset.mode || "orbit");
  document.querySelectorAll("#preset-list button").forEach((b) => {
    b.classList.toggle("active", b.dataset.presetId === preset.id);
  });
}

async function init() {
  let manifest = null;
  try {
    const res = await fetch("/models/manifest.json");
    if (res.ok) manifest = await res.json();
  } catch (err) {
    console.warn("Manifest load warning:", err);
  }

  if (manifest?.totals?.triangles) {
    statTris.textContent = manifest.totals.triangles.toLocaleString("it-IT");
  }

  const loader = new GLTFLoader();
  loader.load(
    "/models/unical_campus.glb",
    (gltf) => {
      const root = gltf.scene;
      scene.add(root);

      const zoneGroups = new Map();
      root.traverse((obj) => {
        if (obj.isMesh) {
          obj.castShadow = !obj.name.includes("Terrain") && !obj.name.includes("GroundLayers");
          obj.receiveShadow = true;
          if (obj.material && obj.material.transparent) {
            obj.castShadow = false;
          }
          // Group by top-level object name (Blender splits multi-material objects into child primitives under a group)
          const parentName = obj.parent && obj.parent !== root ? obj.parent.name : obj.name;
          if (!zoneGroups.has(parentName)) zoneGroups.set(parentName, []);
          zoneGroups.get(parentName).push(obj);
        }
      });

      // Populate zone visibility checkboxes
      zoneListEl.innerHTML = "";
      for (const [name, meshes] of zoneGroups.entries()) {
        const labelText = ZONE_LABELS[name] || name.replace(/^UniCal_/, "");
        const label = document.createElement("label");
        label.className = "zone-item";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = true;
        cb.addEventListener("change", () => {
          meshes.forEach((m) => (m.visible = cb.checked));
        });
        const span = document.createElement("span");
        span.textContent = labelText;
        label.append(cb, span);
        zoneListEl.append(label);
      }

      // Populate camera presets from manifest
      const presets = manifest?.presets || [
        { id: "overview", label: "Vista Aerea", pos: [380, 180, -420], target: [0, 30, 0], mode: "orbit" },
      ];
      presetListEl.innerHTML = "";
      for (const p of presets) {
        const btn = document.createElement("button");
        btn.textContent = p.label;
        btn.dataset.presetId = p.id;
        btn.addEventListener("click", () => goToPreset(p));
        presetListEl.append(btn);
      }
      goToPreset(presets[0]);

      loadingBar.style.width = "100%";
      loadingText.textContent = "Pronto!";
      setTimeout(() => loadingEl.classList.add("hidden"), 250);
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
      loadingText.textContent = "Errore nel caricamento di /models/unical_campus.glb. Esegui prima tools/build_all.py.";
    }
  );
}

init();

// Resize handler
window.addEventListener("resize", () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

// Animation & FPS counter
const clock = new THREE.Clock();
const moveFwd = new THREE.Vector3();
const moveRight = new THREE.Vector3();
let frameCount = 0;
let fpsAcc = 0;

function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(0.05, clock.getDelta());

  if (mode === "walk") {
    const speed = (keys.has("ShiftLeft") || keys.has("ShiftRight") ? 65 : 18) * dt;
    moveFwd.set(0, 0, -1).applyQuaternion(camera.quaternion);
    moveRight.set(1, 0, 0).applyQuaternion(camera.quaternion);
    if (keys.has("KeyW") || keys.has("ArrowUp")) camera.position.addScaledVector(moveFwd, speed);
    if (keys.has("KeyS") || keys.has("ArrowDown")) camera.position.addScaledVector(moveFwd, -speed);
    if (keys.has("KeyD") || keys.has("ArrowRight")) camera.position.addScaledVector(moveRight, speed);
    if (keys.has("KeyA") || keys.has("ArrowLeft")) camera.position.addScaledVector(moveRight, -speed);
    if (keys.has("KeyE") || keys.has("Space")) camera.position.y += speed;
    if (keys.has("KeyQ") || keys.has("ControlLeft")) camera.position.y -= speed;
  } else {
    orbit.update();
  }

  renderer.render(scene, camera);

  frameCount++;
  fpsAcc += dt;
  if (fpsAcc >= 0.5) {
    statFps.textContent = String(Math.round(frameCount / fpsAcc));
    frameCount = 0;
    fpsAcc = 0;
  }
}

animate();
