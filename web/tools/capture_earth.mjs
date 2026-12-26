#!/usr/bin/env node
// Local headless Chromium worker for capturing 3D Google Earth orbital views.
// Reads a single JSON job from stdin and streams NDJSON events to stdout.
import {existsSync, mkdirSync, readdirSync, renameSync, unlinkSync, writeFileSync} from "node:fs";
import {join} from "node:path";
import {chromium} from "playwright-core";

const CANDIDATE_BROWSERS = [
  process.env.CHROMIUM,
  "/usr/bin/chromium",
  "/usr/bin/google-chrome-stable",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium-browser",
].filter(Boolean);

function resolveExecutable() {
  for (const bin of CANDIDATE_BROWSERS) {
    if (existsSync(bin)) return bin;
  }
  return undefined;
}

function emit(obj) {
  process.stdout.write(JSON.stringify(obj) + "\n");
}

function parseEarthUrl(url) {
  const m = String(url || "").match(
    /@([-\d.]+),([-\d.]+),([-\d.]+)a,([-\d.]+)d,([-\d.]+)y,([-\d.]+)h,([-\d.]+)t,([-\d.]+)r/
  );
  if (!m) return null;
  const nums = m.slice(1).map(Number);
  if (!nums.every(Number.isFinite)) return null;
  const [lat, lon, alt_m, dist_m, fov_deg, heading_deg, tilt_deg] = nums;
  return {
    lat: Number(lat.toFixed(7)),
    lon: Number(lon.toFixed(7)),
    alt_m: Number(alt_m.toFixed(2)),
    dist_m: Number(dist_m.toFixed(2)),
    fov_deg: Number(fov_deg.toFixed(2)),
    heading_deg: Number(heading_deg.toFixed(2)),
    tilt_deg: Number(tilt_deg.toFixed(2)),
  };
}

function readStdin() {
  return new Promise((resolve, reject) => {
    let data = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => { data += chunk; });
    process.stdin.on("end", () => {
      try {
        resolve(JSON.parse(data));
      } catch (err) {
        reject(err);
      }
    });
    process.stdin.on("error", reject);
  });
}

async function enableFlutterSemantics(page) {
  try {
    await page.evaluate(() => {
      const placeholder = document.querySelector("flt-semantics-placeholder");
      if (placeholder) placeholder.click();
    });
  } catch {
    // Ignore if Flutter semantics is not present or already enabled
  }
}

async function readEarthText(page) {
  try {
    return await page.evaluate(() => {
      const parts = [];
      if (document.body?.innerText) parts.push(document.body.innerText);
      const nodes = document.querySelectorAll("flt-semantics[aria-label], flt-semantics");
      for (const el of nodes) {
        const a = el.getAttribute("aria-label");
        if (a) parts.push(a);
        const t = el.textContent;
        if (t && t.length < 40) parts.push(t);
      }
      return parts.join(" ");
    });
  } catch {
    return "";
  }
}

async function dismissOverlays(page) {
  let clicked = 0;
  for (let pass = 0; pass < 3; pass++) {
    let target = null;
    try {
      target = await page.evaluate(() => {
        const MODAL_DISMISS = new Set([
          "close",
          "chiudi",
          "dismiss",
          "ignora",
          "got it",
          "ho capito",
          "no thanks",
          "no grazie",
          "not now",
          "non ora",
          "skip",
          "salta",
          "ok",
          "maybe later",
          "forse più tardi",
          "×",
          "✕",
        ]);
        const SAFE_GLOBAL_DISMISS = new Set([
          "dismiss",
          "ignora",
          "got it",
          "ho capito",
          "no thanks",
          "no grazie",
          "not now",
          "non ora",
          "reject all",
          "rifiuta tutto",
          "accept all",
          "accetta tutto",
        ]);

        function isVisibleRect(r) {
          return r && r.width >= 8 && r.height >= 8 && r.width < 600 && r.height < 200;
        }

        function isAttribution(el) {
          if (el.tagName === "A" && el.getAttribute("href")) return true;
          const txt = ((el.textContent || "") + " " + (el.getAttribute("aria-label") || "")).toLowerCase();
          return txt.includes("attribution") || txt.includes("termini") || txt.includes("privacy");
        }

        function inDialog(el) {
          return Boolean(el.closest?.('dialog, [role="dialog"], [role="alertdialog"], [aria-modal="true"]'));
        }

        const seen = new Set();
        const candidates = [];

        function scan(root) {
          if (!root || seen.has(root)) return;
          seen.add(root);
          let els;
          try {
            els = root.querySelectorAll('flt-semantics[role="button"], button, [role="button"]');
          } catch {
            return;
          }
          for (const el of els) {
            if (isAttribution(el)) continue;
            const r = el.getBoundingClientRect();
            if (!isVisibleRect(r)) continue;
            const label = ((el.getAttribute("aria-label") || "").trim() || (el.innerText || el.textContent || "").trim())
              .replace(/\s+/g, " ")
              .toLowerCase();
            if (!label) continue;
            const dialog = inDialog(el);
            if (dialog && MODAL_DISMISS.has(label)) {
              candidates.push({x: r.left + r.width / 2, y: r.top + r.height / 2, label, priority: 1});
            } else if (!dialog && SAFE_GLOBAL_DISMISS.has(label)) {
              candidates.push({x: r.left + r.width / 2, y: r.top + r.height / 2, label, priority: 2});
            }
          }
          let all;
          try {
            all = root.querySelectorAll("*");
          } catch {
            return;
          }
          for (const el of all) {
            if (el.shadowRoot) scan(el.shadowRoot);
          }
        }

        scan(document);
        candidates.sort((a, b) => a.priority - b.priority);
        return candidates[0] || null;
      });
    } catch {
      break;
    }

    if (!target) break;
    try {
      await page.mouse.click(target.x, target.y);
      clicked++;
      await page.waitForTimeout(350);
    } catch {
      break;
    }
  }
  return clicked;
}

async function waitForEarthReady(page, delayMs) {
  await page.waitForSelector("canvas", {timeout: 20000});
  await page.waitForTimeout(900);
  await enableFlutterSemantics(page);

  const pollStart = Date.now();
  const maxPollMs = 14000;
  const fallbackMs = 8000;
  let lastDismiss = -9999;

  while (Date.now() - pollStart < maxPollMs) {
    const elapsed = Date.now() - pollStart;
    if (elapsed - lastDismiss >= 1200) {
      await enableFlutterSemantics(page);
      await dismissOverlays(page);
      lastDismiss = elapsed;
    }
    const text = await readEarthText(page);
    if (/\b100%\b/.test(text)) break;
    if (elapsed >= fallbackMs && !/\b\d{1,2}%\b/.test(text)) break;
    await page.waitForTimeout(450);
  }

  if (delayMs > 0) {
    await page.waitForTimeout(delayMs);
  }

  const dismissed = await dismissOverlays(page);
  if (dismissed > 0) {
    await page.waitForTimeout(350);
  }
}

function cleanupOldDirFiles(outDir, buildingId, dir, keepFilename) {
  const prefix = `${buildingId}_${dir}_`;
  const validExt = new Set([".jpg", ".jpeg", ".png", ".webp"]);
  for (const name of readdirSync(outDir)) {
    if (name === keepFilename || !name.startsWith(prefix)) continue;
    const dot = name.lastIndexOf(".");
    if (dot >= 0 && validExt.has(name.slice(dot).toLowerCase())) {
      try { unlinkSync(join(outDir, name)); } catch { /* ignore */ }
    }
  }
}

let context = null;
let shuttingDown = false;

async function shutdown(code = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  if (context) {
    try { await context.close(); } catch { /* ignore */ }
    context = null;
  }
  process.exit(code);
}

process.on("SIGTERM", () => { void shutdown(143); });
process.on("SIGINT", () => { void shutdown(130); });

try {
  const job = await readStdin();
  const outDir = job.outDir;
  const profileDir = job.profileDir;
  const buildingId = String(job.buildingId || "building");
  const delayMs = Number.isFinite(job.delayMs) ? Math.max(0, Math.min(15000, job.delayMs)) : 2000;
  const views = Array.isArray(job.views) ? job.views : [];

  if (!outDir || !profileDir || !views.length) {
    throw Error("Invalid capture job: outDir, profileDir and views are required");
  }

  mkdirSync(outDir, {recursive: true});
  mkdirSync(profileDir, {recursive: true});

  const executablePath = resolveExecutable();
  context = await chromium.launchPersistentContext(profileDir, {
    executablePath,
    headless: true,
    viewport: {width: 1600, height: 900},
    args: [
      "--use-gl=angle",
      "--use-angle=vulkan",
      "--enable-features=Vulkan",
      "--ignore-gpu-blocklist",
      "--enable-unsafe-swiftshader",
      "--disable-blink-features=AutomationControlled",
    ],
  });

  await context.addInitScript(() => {
    try {
      if (location.hostname === "earth.google.com") {
        localStorage.setItem("earth.promotions.earthLogo.numTimesSeen", "99");
      }
    } catch {
      // Ignore storage access errors
    }
  });

  const page = context.pages()[0] || await context.newPage();
  page.setDefaultTimeout(25000);

  for (let i = 0; i < views.length; i++) {
    if (shuttingDown) break;
    const v = views[i];
    const dir = String(v.dir || "N").toUpperCase();
    const heading = Math.round(Number(v.heading_deg || 0));
    const tilt = Math.round(Number(v.tilt_deg || 60));
    const url = String(v.earth_url || "");
    if (!url.startsWith("https://earth.google.com/web/@")) {
      throw Error(`Invalid earth_url for ${dir}`);
    }

    emit({event: "progress", dir, index: i + 1, total: views.length});

    await page.goto(url, {waitUntil: "domcontentloaded", timeout: 25000});
    await waitForEarthReady(page, delayMs);

    const actual_pose = parseEarthUrl(page.url());
    const filename = `${buildingId}_${dir}_h${heading}_t${tilt}.jpg`;
    const outPath = join(outDir, filename);
    const tmpPath = outPath + ".tmp";
    const buf = await page.screenshot({type: "jpeg", quality: 90});
    writeFileSync(tmpPath, buf);
    renameSync(tmpPath, outPath);
    cleanupOldDirFiles(outDir, buildingId, dir, filename);

    emit({
      event: "captured",
      dir,
      filename,
      index: i + 1,
      total: views.length,
      ...(actual_pose ? {actual_pose} : {}),
    });
  }
} catch (err) {
  emit({event: "error", error: err?.message || String(err)});
  await shutdown(1);
} finally {
  if (!shuttingDown) await shutdown(0);
}
