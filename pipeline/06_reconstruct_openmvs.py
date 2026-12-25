#!/usr/bin/env python3
"""06 — Reproducible OpenMVS dense reconstruction, meshing & texturing (CPU multicore).

Ideal for AMD RX 7800 XT + Ryzen 7 5800X (no CUDA required).

Usage:
  .venv/bin/python3 pipeline/06_reconstruct_openmvs.py \
      --colmap-dir data/pipeline_runs/demacs_pilot/colmap \
      --images data/pipeline_runs/demacs_pilot/frames \
      --out data/pipeline_runs/demacs_pilot/openmvs
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path


def run(cmd: list[str], cwd: Path) -> None:
    print("[06] $", " ".join(cmd))
    subprocess.run(cmd, cwd=str(cwd), check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--colmap-dir", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--resolution-level", type=int, default=1, help="OpenMVS DensifyPointCloud resolution level (1=half-res balanced)")
    ap.add_argument("--skip-refine", action="store_true", help="Skip RefineMesh for faster pilot runs")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    bins = {
        "InterfaceCOLMAP": shutil.which("InterfaceCOLMAP"),
        "DensifyPointCloud": shutil.which("DensifyPointCloud"),
        "ReconstructMesh": shutil.which("ReconstructMesh"),
        "RefineMesh": shutil.which("RefineMesh"),
        "TextureMesh": shutil.which("TextureMesh"),
    }
    missing = [k for k, v in bins.items() if v is None and not (args.skip_refine and k == "RefineMesh")]
    if missing and not args.dry_run:
        print(f"ERROR: Missing OpenMVS binaries: {', '.join(missing)}")
        print("Arch/CachyOS install: paru -S openmvs")
        return 2

    threads = str(max(1, os.cpu_count() or 8))
    sparse_model = args.colmap_dir / "sparse_estimated" / "0"
    undist_dir = args.colmap_dir / "undistorted"
    scene_mvs = args.out / "scene.mvs"
    dense_mvs = args.out / "scene_dense.mvs"
    mesh_mvs = args.out / "scene_dense_mesh.mvs"
    refined_mvs = args.out / "scene_dense_mesh_refine.mvs"

    cmds = [
        [shutil.which("colmap") or "colmap", "image_undistorter",
         "--image_path", str(args.images),
         "--input_path", str(sparse_model),
         "--output_path", str(undist_dir),
         "--output_type", "COLMAP"],
        [bins["InterfaceCOLMAP"] or "InterfaceCOLMAP",
         "-i", str(undist_dir), "-o", str(scene_mvs), "--image-folder", str(undist_dir / "images")],
        [bins["DensifyPointCloud"] or "DensifyPointCloud",
         "-i", str(scene_mvs), "-o", str(dense_mvs),
         "--resolution-level", str(args.resolution_level), "--max-threads", threads],
        [bins["ReconstructMesh"] or "ReconstructMesh",
         "-i", str(dense_mvs), "-o", str(mesh_mvs), "--max-threads", threads],
    ]
    mesh_for_tex = mesh_mvs
    if not args.skip_refine:
        cmds.append([bins["RefineMesh"] or "RefineMesh", "-i", str(mesh_mvs), "-o", str(refined_mvs), "--max-threads", threads])
        mesh_for_tex = refined_mvs
    cmds.append([
        bins["TextureMesh"] or "TextureMesh",
        "-i", str(mesh_for_tex), "-o", str(args.out / "scene_textured.mvs"),
        "--export-type", "obj", "--max-threads", threads,
    ])

    if args.dry_run:
        for c in cmds:
            print("[DRY-RUN]", " ".join(c))
        return 0

    args.out.mkdir(parents=True, exist_ok=True)
    undist_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for c in cmds:
        run(c, args.out)
    elapsed = round(time.time() - t0, 2)

    meta = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "classification": "estimated_mvs",
        "resolution_level": args.resolution_level,
        "skip_refine": args.skip_refine,
        "threads": int(threads),
        "elapsed_s": elapsed,
        "textured_obj": str(args.out / "scene_textured.obj"),
    }
    (args.out / "openmvs_report.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[06] OpenMVS complete in {elapsed}s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
