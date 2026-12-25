// Online images stay in this browser. JSON exports contain only a reference.
export async function localImage(key, action, blob) {
  const cache = await caches.open("unical-studio-images-v1");
  const path = new URL("./private/" + encodeURIComponent(key), location.href);
  if (action === "put") return cache.put(path, new Response(blob));
  if (action === "remove") return cache.delete(path);
  const response = await cache.match(path);
  if (!response) throw Error("Foto non disponibile in questo browser");
  return response.blob();
}

export async function captureTab(delay = 0) {
  if (!navigator.mediaDevices?.getDisplayMedia) throw Error("Usa File o Ctrl+V in questo browser");
  const stream = await navigator.mediaDevices.getDisplayMedia({
    video: {displaySurface: "browser", width: {ideal: 2560}, height: {ideal: 1440}},
    audio: false, selfBrowserSurface: "exclude", monitorTypeSurfaces: "exclude"
  });
  try {
    const video = document.createElement("video");
    video.muted = true;
    video.srcObject = stream;
    let timer;
    try {
      await Promise.race([video.play(), new Promise((_, reject) => {
        timer = setTimeout(() => reject(Error("Scheda non disponibile. Riprova o usa File.")), 10000);
      })]);
    } finally { clearTimeout(timer); }
    if (delay) {
      await new Promise((resolve,reject) => {
        const timeout = setTimeout(resolve,delay);
        stream.getVideoTracks()[0].addEventListener("ended", () => {
          clearTimeout(timeout);
          reject(Error("Acquisizione interrotta"));
        }, {once:true});
      });
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    return await new Promise(resolve => canvas.toBlob(resolve, "image/png"));
  } finally {
    stream.getTracks().forEach(track => track.stop());
  }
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
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 32;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, 0, 0, 32, 32);
  const pixels = ctx.getImageData(0,0,32,32).data;
  const luminance = [];
  for (let i=0; i<pixels.length; i+=4) luminance.push((pixels[i]+pixels[i+1]+pixels[i+2])/3);
  if (Math.max(...luminance)-Math.min(...luminance) < 8) throw Error("Immagine uniforme. Attendi il caricamento e riprova.");
  dialog.querySelector("h3").textContent = title;
  dialog.querySelector("#quality").textContent = [
    w + " × " + h + " px",
    w < 1280 || h < 720 ? "Risoluzione bassa. Prova a ingrandire la finestra." : "",
    replacing ? "La sostituzione azzera linee e porte di questa direzione." : ""
  ].filter(Boolean).join(" · ");
  dialog.returnValue = "";
  dialog.showModal();
  await new Promise(resolve => dialog.addEventListener("close", resolve, {once:true}));
  img.removeAttribute("src");
  return dialog.returnValue === "save";
}
