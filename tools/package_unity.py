#!/usr/bin/env python3
"""Bundle only validated Unity assets and editor helpers, never raw captures."""
import json
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from validate_assets import inspect_glb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "exports"
ZONES = "terrain roads bridge cubi landmarks context props vegetation".split()
TREES = {"Tree_Cypress", "Tree_Oak", "Tree_Pine"}


def main():
    assets = OUT / "unity"
    manifest = json.loads((OUT / "manifest.json").read_text())
    instances = json.loads((assets / "instances.json").read_text())["instances"]
    if any(t["prefab"] not in TREES or len(t["pos"]) != 3 for t in instances):
        raise ValueError("Invalid instances.json")
    files = {"instances.json": assets / "instances.json"}
    for zone in ZONES:
        name = f"unical_{zone}.glb"
        if ROOT / manifest["zones"][zone]["unity_glb"] != assets / name:
            raise ValueError(f"Unexpected zone path for {zone}")
        files["Models/"+name] = assets / name
    for tree in sorted(TREES):
        files[f"Prefabs/{tree}.glb"] = assets / "prefabs" / f"{tree}.glb"
    for script in ("UnicalScene.cs", "UnicalPrefabSpawner.cs"):
        files["Editor/"+script] = ROOT / "unity" / script
    archive = OUT / "UniCal-Unity.zip"
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        tmp = Path(work) / archive.name
        with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=4) as dst:
            for name, path in files.items():
                if path.suffix == ".glb":
                    info = inspect_glb(path)
                    if info["bad_bounds"] or not info["primitives"] or info["primitives"] != info["prims_with_normals"]:
                        raise ValueError(f"Invalid mesh: {name}")
                dst.write(path, "Assets/UniCal/"+name)
            guide = (ROOT / "docs/UNITY_PASSO_PASSO.md").read_text()
            dst.writestr("LEGGIMI.md", guide.replace("../README.md#", "Progetto-e-crediti.md#"))
            dst.write(ROOT / "docs/UNITY_VR_GUIDE.md", "UNITY_VR_GUIDE.md")
            dst.write(ROOT / "LICENSE", "LICENSE")
            dst.write(ROOT / "README.md", "Progetto-e-crediti.md")
        with ZipFile(tmp) as src:
            if src.testzip() is not None:
                raise ValueError("Zip integrity check failed")
        tmp.replace(archive)
    print(f"{archive} · {len(ZONES)} zones · {len(instances)} tree instances")


if __name__ == "__main__":
    main()
