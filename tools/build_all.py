#!/usr/bin/env python3
"""Single-command orchestrator for the full unical-walk build pipeline."""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_PY = ROOT / ".venv" / "bin" / "python3"


def run(cmd: list[str], label: str) -> None:
    print(f"\n>>> [{label}] {' '.join(cmd)}")
    subprocess.run(cmd, cwd=ROOT, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force-fetch", action="store_true", help="Re-download raw OSM and DEM data")
    ap.add_argument("--no-render", action="store_true", help="Skip Blender Cycles preview renders")
    ap.add_argument("--skip-fetch", action="store_true", help="Skip fetch stage (use existing raw cache)")
    args = ap.parse_args()

    py = str(VENV_PY if VENV_PY.exists() else sys.executable)

    if not args.skip_fetch:
        fetch_cmd = [py, "tools/fetch_data.py"]
        if args.force_fetch:
            fetch_cmd.append("--force")
        run(fetch_cmd, "fetch")

    run([py, "tools/process_data.py"], "process")

    blender_cmd = ["blender", "--background", "--factory-startup", "--python-exit-code", "1", "--python", "blender/builders/build_campus.py", "--"]
    if args.no_render:
        blender_cmd.append("--no-render")
    run(blender_cmd, "blender-build")

    run([py, "tools/validate_assets.py"], "validate")
    print("\nDone! Preview renders in renders/, Unity GLBs in exports/unity/, Web viewer in web/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
