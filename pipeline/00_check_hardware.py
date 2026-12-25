#!/usr/bin/env python3
"""00 — Hardware & dependency audit for local photogrammetry on Arch/CachyOS Linux.

Read-only check. Writes:
  data/pipeline_runs/hardware_report.json
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "data" / "pipeline_runs" / "hardware_report.json"

CLI_TOOLS = [
    "python3",
    "ffmpeg",
    "ffprobe",
    "exiftool",
    "blender",
    "adb",
    "scrcpy",
    "node",
    "npm",
    "colmap",
    "glomap",
    "DensifyPointCloud",
    "ReconstructMesh",
    "RefineMesh",
    "TextureMesh",
    "InterfaceCOLMAP",
    "hugin",
    "alicevision_photogrammetry",
    "meshroom",
    "paru",
    "yay",
    "pacman",
]

PY_PACKAGES = [
    "numpy",
    "PIL",
    "shapely",
    "requests",
    "cv2",
    "scipy",
    "open3d",
    "trimesh",
    "pygltflib",
    "pupil_apriltags",
    "apriltag",
    "pycolmap",
    "torch",
]


def run_cmd(cmd: list[str], timeout: int = 8) -> str:
    if not shutil.which(cmd[0]):
        return ""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def parse_os_release() -> dict:
    p = Path("/etc/os-release")
    info = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                info[k] = v.strip().strip('"')
    return {
        "name": info.get("PRETTY_NAME") or info.get("NAME") or platform.system(),
        "id": info.get("ID", ""),
        "id_like": info.get("ID_LIKE", ""),
        "kernel": platform.release(),
        "arch": platform.machine(),
    }


def parse_cpu() -> dict:
    out = run_cmd(["lscpu"])
    model = ""
    cores = os.cpu_count() or 1
    physical = None
    for line in out.splitlines():
        if line.startswith("Model name:"):
            model = line.split(":", 1)[1].strip()
        elif line.startswith("Core(s) per socket:"):
            try:
                physical = int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
    return {
        "model": model or platform.processor(),
        "logical_threads": cores,
        "physical_cores": physical or cores,
    }


def parse_memory() -> dict:
    info = {}
    p = Path("/proc/meminfo")
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                info[parts[0].rstrip(":")] = int(parts[1])  # kB
    total_gb = round(info.get("MemTotal", 0) / (1024 * 1024), 2)
    avail_gb = round(info.get("MemAvailable", 0) / (1024 * 1024), 2)
    swap_gb = round(info.get("SwapTotal", 0) / (1024 * 1024), 2)
    return {"total_gib": total_gb, "available_gib": avail_gb, "swap_gib": swap_gb}


def parse_gpu() -> dict:
    lspci = run_cmd(["lspci"])
    gpu_lines = [ln for ln in lspci.splitlines() if any(t in ln.lower() for t in ("vga", "3d controller", "display"))]
    nvidia = run_cmd(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"])
    rocm = run_cmd(["rocm-smi", "--showproductname"]) or run_cmd(["rocm-smi"])
    vulkan = run_cmd(["vulkaninfo", "--summary"])
    vk_devices = [ln.split("=", 1)[1].strip() for ln in vulkan.splitlines() if "deviceName" in ln]
    vk_api = [ln.split("=", 1)[1].strip() for ln in vulkan.splitlines() if "apiVersion" in ln]

    has_cuda = bool(nvidia)
    has_amd = any("amd" in ln.lower() or "radeon" in ln.lower() for ln in gpu_lines)
    has_rocm = bool(rocm)

    if has_cuda:
        backend = "CUDA (COLMAP + OpenMVS / PyTorch CUDA)"
    elif has_amd:
        backend = "AMD OpenGL/Vulkan + CPU multicore (COLMAP/GLOMAP CPU-SIFT o OpenGL-SIFT + OpenMVS CPU; no CUDA)"
    else:
        backend = "CPU multicore (COLMAP CPU + OpenMVS CPU)"

    return {
        "devices": gpu_lines,
        "vulkan_devices": vk_devices[:4],
        "vulkan_api_versions": vk_api[:4],
        "has_cuda": has_cuda,
        "has_amd": has_amd,
        "has_rocm": has_rocm,
        "nvidia_smi": nvidia or None,
        "rocm_available": has_rocm,
        "recommended_backend": backend,
    }


def parse_disk() -> dict:
    du = shutil.disk_usage(ROOT)
    return {
        "path": str(ROOT),
        "total_gib": round(du.total / (1024**3), 1),
        "used_gib": round(du.used / (1024**3), 1),
        "free_gib": round(du.free / (1024**3), 1),
    }


def check_cli_tools() -> dict[str, str | None]:
    return {t: shutil.which(t) for t in CLI_TOOLS}


def check_py_packages() -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for pkg in PY_PACKAGES:
        try:
            mod = __import__(pkg)
            out[pkg] = str(getattr(mod, "__version__", "installed"))
        except Exception:
            out[pkg] = None
    return out


def build_recommendations(gpu: dict, tools: dict, py_pkgs: dict) -> dict:
    missing_cli = [k for k in ("colmap", "DensifyPointCloud", "ReconstructMesh", "TextureMesh") if not tools.get(k)]
    missing_py = [k for k in ("cv2", "scipy", "pupil_apriltags", "open3d", "trimesh") if not py_pkgs.get(k)]
    install_notes = []
    if not tools.get("colmap"):
        install_notes.append("COLMAP (con supporto OpenGL/CPU, NO CUDA): paru -S colmap   (oppure build da sorgente con -DCUDA_ENABLED=OFF)")
    if not tools.get("glomap"):
        install_notes.append("GLOMAP (mapper globale veloce su CPU, opzionale): paru -S glomap")
    if not tools.get("DensifyPointCloud"):
        install_notes.append("OpenMVS (ricostruzione densa/mesh/texture CPU): paru -S openmvs")
    if not tools.get("hugin"):
        install_notes.append("Hugin (stitching panorami 360° open source): sudo pacman -S hugin")
    if missing_py:
        install_notes.append(
            f"Pacchetti Python in .venv: .venv/bin/pip install opencv-python-headless scipy pupil-apriltags open3d trimesh"
        )
    return {
        "photogrammetry_ready": len(missing_cli) == 0 and py_pkgs.get("cv2") is not None,
        "missing_core_cli": missing_cli,
        "missing_core_py": missing_py,
        "recommended_stack": [
            "COLMAP (SIFT CPU/OpenGL) + opzionale GLOMAP per Sparse SfM",
            "OpenMVS (CPU multicore su 16 thread Ryzen) per Dense Cloud + Mesh + Texture",
            "OpenCV (calibrazione scacchiera + blur metric + undistort)",
            "pupil-apriltags (rilevamento tag36h11 per scala metrica)",
            "Blender 5.x headless (decimazione LOD, bake texture, export GLB Three.js)",
        ],
        "amd_caveat": gpu["has_amd"] and not gpu["has_cuda"],
        "install_notes": install_notes,
    }


def main() -> int:
    os_info = parse_os_release()
    cpu = parse_cpu()
    mem = parse_memory()
    gpu = parse_gpu()
    disk = parse_disk()
    tools = check_cli_tools()
    py_pkgs = check_py_packages()
    recs = build_recommendations(gpu, tools, py_pkgs)

    report = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "classification": "observed",
        "os": os_info,
        "cpu": cpu,
        "memory": mem,
        "gpu": gpu,
        "disk": disk,
        "cli_tools": tools,
        "python_packages": py_pkgs,
        "recommendations": recs,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== [00] Hardware & Dependency Audit ===")
    print(f"OS      : {os_info['name']} ({os_info['kernel']})")
    print(f"CPU     : {cpu['model']} ({cpu['physical_cores']}C / {cpu['logical_threads']}T)")
    print(f"RAM     : {mem['total_gib']} GiB total ({mem['available_gib']} GiB available)")
    print(f"GPU     : {', '.join(gpu['vulkan_devices'] or gpu['devices'])}")
    print(f"Backend : {gpu['recommended_backend']}")
    print(f"Disk    : {disk['free_gib']} GiB free / {disk['total_gib']} GiB total")
    print(f"Ready   : {'YES' if recs['photogrammetry_ready'] else 'NO (missing core SfM/MVS/CV packages)'}")
    if recs["missing_core_cli"]:
        print(f"Missing CLI: {', '.join(recs['missing_core_cli'])}")
    if recs["missing_core_py"]:
        print(f"Missing PY : {', '.join(recs['missing_core_py'])}")
    print(f"Saved   : {OUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
