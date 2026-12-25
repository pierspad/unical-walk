// Online images stay in this browser. JSON exports contain only a reference.
export const EARTH_TAB_NAME = "unical_earth_capture";

let activeStream = null;
let activeVideo = null;
let earthWin = null;
const stateListeners = new Set();

function notifyCaptureState() {
  const active = hasActiveCaptureSession();
  for (const fn of stateListeners) {
    try { fn(active); } catch { /* ignore listener errors */ }
  }
}

export function hasActiveCaptureSession() {
  return Boolean(
    activeStream &&
    activeStream.active &&
    activeStream.getVideoTracks().some((t) => t.readyState === "live")
  );
}

export function onCaptureStateChange(fn) {
  stateListeners.add(fn);
  fn(hasActiveCaptureSession());
  return () => stateListeners.delete(fn);
}

export function openEarthTab(url) {
  if (!url) return null;
  // Prefer direct WindowProxy.location assignment when already open: avoids popup blockers after awaits.
  if (earthWin && !earthWin.closed) {
    try {
      earthWin.location.href = url;
      return earthWin;
    } catch {
      // Fall through to window.open if reference became stale
    }
  }
  // Do NOT pass noopener: reusing/navigating the named tab requires keeping the window handle.
  earthWin = window.open(url, EARTH_TAB_NAME);
  return earthWin;
}

export function stopCaptureSession() {
  if (activeStream) {
    activeStream.getTracks().forEach((track) => track.stop());
  }
  if (activeVideo) {
    activeVideo.srcObject = null;
  }
  activeStream = null;
  activeVideo = null;
  notifyCaptureState();
}

export function closeEarthTab() {
  stopCaptureSession();
  try {
    if (earthWin && !earthWin.closed) earthWin.close();
  } catch {
    // Ignore browser close restrictions
  }
  earthWin = null;
  try { window.focus(); } catch { /* ignore */ }
}

function sampleSignature(source) {
  const probe = document.createElement("canvas");
  probe.width = probe.height = 32;
  const ctx = probe.getContext("2d");
  ctx.drawImage(source, 0, 0, 32, 32);
  const pixels = ctx.getImageData(0, 0, 32, 32).data;
  const luma = new Float32Array(1024);
  let minL = 255;
  let maxL = 0;
  for (let i = 0, j = 0; i < pixels.length; i += 4, j++) {
    const v = (pixels[i] + pixels[i + 1] + pixels[i + 2]) / 3;
    luma[j] = v;
    if (v < minL) minL = v;
    if (v > maxL) maxL = v;
  }
  return { luma, spread: maxL - minL };
}

function signatureDiff(a, b) {
  if (!a || !b || a.length !== b.length) return Infinity;
  let sum = 0;
  for (let i = 0; i < a.length; i++) sum += Math.abs(a[i] - b[i]);
  return sum / a.length;
}

async function waitMs(ms, track, onCountdown) {
  if (ms <= 0) return;
  const endAt = Date.now() + ms;
  await new Promise((resolve, reject) => {
    let intervalId;
    let timeoutId;
    const cleanup = () => {
      clearInterval(intervalId);
      clearTimeout(timeoutId);
      track?.removeEventListener("ended", onEnded);
    };
    const onEnded = () => {
      cleanup();
      reject(Error("Acquisizione interrotta"));
    };
    track?.addEventListener("ended", onEnded, { once: true });
    const tick = () => {
      const rem = Math.max(0, endAt - Date.now());
      onCountdown?.(Math.ceil(rem / 1000));
    };
    tick();
    intervalId = setInterval(tick, 250);
    timeoutId = setTimeout(() => {
      cleanup();
      resolve();
    }, ms);
  });
}

export async function localImage(key, action, blob) {
  const cache = await caches.open("unical-studio-images-v1");
  const path = new URL("./private/" + encodeURIComponent(key), location.href);
  if (action === "put") return cache.put(path, new Response(blob));
  if (action === "remove") return cache.delete(path);
  const response = await cache.match(path);
  if (!response) throw Error("Foto non disponibile in questo browser");
  return response.blob();
}

export async function captureTab(options = {}) {
  const {
    url,
    delayMs = 0,
    previousSignature = null,
    onCountdown,
  } = typeof options === "number" ? { delayMs: options } : options;

  if (!hasActiveCaptureSession()) {
    if (!navigator.mediaDevices?.getDisplayMedia) throw Error("Usa File o Ctrl+V in questo browser");
    if (url) openEarthTab(url);

    const displayOptions = {
      video: { displaySurface: "browser", width: { ideal: 2560 }, height: { ideal: 1440 } },
      audio: false,
      selfBrowserSurface: "exclude",
      monitorTypeSurfaces: "exclude",
    };

    if (typeof window.CaptureController === "function") {
      try {
        const controller = new window.CaptureController();
        controller.setFocusBehavior("no-focus-change");
        displayOptions.controller = controller;
      } catch {
        // Ignore if browser does not support setFocusBehavior
      }
    }

    const stream = await navigator.mediaDevices.getDisplayMedia(displayOptions);
    const video = document.createElement("video");
    video.muted = true;
    video.playsInline = true;
    video.srcObject = stream;

    let timer;
    try {
      await Promise.race([
        video.play(),
        new Promise((_, reject) => {
          timer = setTimeout(() => reject(Error("Scheda non disponibile. Riprova o usa File.")), 10000);
        }),
      ]);
    } catch (err) {
      stream.getTracks().forEach((track) => track.stop());
      throw err;
    } finally {
      clearTimeout(timer);
    }

    activeStream = stream;
    activeVideo = video;
    const track = stream.getVideoTracks()[0];
    track?.addEventListener("ended", () => stopCaptureSession(), { once: true });
    notifyCaptureState();
  } else if (url) {
    openEarthTab(url);
  }

  const track = activeStream?.getVideoTracks()[0];
  await waitMs(delayMs, track, onCountdown);

  if (!activeVideo || !activeVideo.videoWidth || !activeVideo.videoHeight) {
    throw Error("Scheda non pronta. Riprova.");
  }

  const canvas = document.createElement("canvas");
  canvas.width = activeVideo.videoWidth;
  canvas.height = activeVideo.videoHeight;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(activeVideo, 0, 0);

  let sig = sampleSignature(canvas);
  if (sig.spread < 8) {
    throw Error("Immagine uniforme. Attendi il caricamento e riprova.");
  }

  // Duplicate-angle guard: verify Earth actually navigated before saving the frame.
  if (previousSignature && delayMs > 0 && signatureDiff(sig.luma, previousSignature) < 3.0) {
    for (let extra = 1; extra <= 8; extra++) {
      onCountdown?.("attesa cambio…");
      if (extra === 3 && url) openEarthTab(url);
      await waitMs(1000, track);
      if (!activeVideo || !activeVideo.videoWidth) break;
      ctx.drawImage(activeVideo, 0, 0);
      sig = sampleSignature(canvas);
      if (sig.spread >= 8 && signatureDiff(sig.luma, previousSignature) >= 3.0) break;
    }
    if (signatureDiff(sig.luma, previousSignature) < 3.0) {
      throw Error("Google Earth non ha cambiato visuale (stessa schermata). Riprova o controlla la scheda Earth.");
    }
  }

  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
  if (blob) blob.frameSignature = sig.luma;
  return blob;
}

export function asUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

export async function review(url, title, replacing) {
  const dialog = document.querySelector("#preview");
  const img = dialog.querySelector("img");
  img.src = url;
  await img.decode();
  const w = img.naturalWidth, h = img.naturalHeight;
  const sig = sampleSignature(img);
  if (sig.spread < 8) throw Error("Immagine uniforme. Attendi il caricamento e riprova.");
  dialog.querySelector("h3").textContent = title;
  dialog.querySelector("#quality").textContent = [
    w + " × " + h + " px",
    w < 1280 || h < 720 ? "Risoluzione bassa. Prova a ingrandire la finestra." : "",
    replacing ? "La sostituzione azzera linee e porte di questa direzione." : ""
  ].filter(Boolean).join(" · ");
  dialog.returnValue = "";
  dialog.showModal();
  await new Promise((resolve) => dialog.addEventListener("close", resolve, { once: true }));
  img.removeAttribute("src");
  return dialog.returnValue === "save";
}
