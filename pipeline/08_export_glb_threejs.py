#!/usr/bin/env python3
"""08 — Export reconstructed mesh (.obj/.ply) to optimized Three.js GLB via headless Blender.

Converts local ENU +Z up -> glTF +Y up, optionally applies Decimate LOD ratio,
and embeds textures cleanly.

Usage:
  .venv/bin/python3 pipeline/08_export_glb_threejs.py \
      --input data/pipeline_runs/demacs_pilot/openmvs/scene_textured.obj \
      --out exports/web/segments/demacs_pilot.glb \
      --decimate-ratio 0.5
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

BLENDER_SCRIPT = """
import bpy, sys
argv = sys.argv[sys.argv.index("--") + 1:]
in_path, out_path, ratio = argv[0], argv[1], float(argv[2])
bpy.ops.wm.read_factory_settings(use_empty=True)
low = in_path.lower()
if low.endswith(".obj"):
    bpy.ops.wm.obj_import(filepath=in_path)
elif low.endswith(".ply"):
    bpy.ops.wm.ply_import(filepath=in_path)
else:
    raise RuntimeError(f"Unsupported mesh format: {in_path}")

for obj in bpy.context.scene.objects:
    if obj.type == "MESH" and 0.0 < ratio < 1.0:
        mod = obj.modifiers.new("DecimateLOD", type="DECIMATE")
        mod.ratio = ratio
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)

bpy.ops.export_scene.gltf(
    filepath=out_path,
    export_format="GLB",
    export_yup=True,
    export_apply=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
)
print(f"[08-blender] Exported GLB -> {out_path}")
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--decimate-ratio", type=float, default=1.0, help="0.0..1.0 polygon budget ratio")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    blender_bin = shutil.which("blender")
    if not blender_bin and not args.dry_run:
        print("ERROR: blender not installed. Install with: sudo pacman -S blender")
        return 2
    if not args.input.is_file() and not args.dry_run:
        print(f"ERROR: input mesh not found: {args.input}")
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
        tf.write(BLENDER_SCRIPT)
        script_path = Path(tf.name)
    try:
        cmd = [
            blender_bin or "blender",
            "--background",
            "--python", str(script_path),
            "--", str(args.input), str(args.out), str(args.decimate_ratio),
        ]
        if args.dry_run:
            print("[DRY-RUN]", " ".join(cmd))
            return 0
        subprocess.run(cmd, check=True)
    finally:
        script_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
