#!/usr/bin/env python3
"""Deterministic QA validator for exported UniCal GLB assets and manifest.

Checks binary glTF 2.0 integrity, triangle budgets, file sizes, NaN/Inf bounds,
material/texture counts, and Unity/Web readiness — zero token cost!
"""
from __future__ import annotations

import json
import math
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "project.json"
MANIFEST_PATH = ROOT / "exports" / "manifest.json"


def inspect_glb(path: pathlib.Path) -> dict:
    data = path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"{path.name}: file too small ({len(data)} bytes)")
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:  # 'glTF'
        raise ValueError(f"{path.name}: invalid glTF magic header")
    if version != 2:
        raise ValueError(f"{path.name}: expected glTF version 2, got {version}")
    if total_len != len(data):
        raise ValueError(f"{path.name}: header length {total_len} != actual {len(data)}")

    chunk_len, chunk_type = struct.unpack_from("<II", data, 12)
    if chunk_type != 0x4E4F534A:  # 'JSON'
        raise ValueError(f"{path.name}: first chunk is not JSON")
    gltf = json.loads(data[20 : 20 + chunk_len].decode("utf-8"))

    meshes = gltf.get("meshes", [])
    materials = gltf.get("materials", [])
    textures = gltf.get("textures", [])
    images = gltf.get("images", [])
    accessors = gltf.get("accessors", [])

    # Check bounds for NaN/Inf across all POSITION accessors
    bad_bounds = 0
    min_xyz = [float("inf")] * 3
    max_xyz = [float("-inf")] * 3
    for acc in accessors:
        if acc.get("type") == "VEC3" and "min" in acc and "max" in acc:
            mn, mx = acc["min"], acc["max"]
            if any(not math.isfinite(v) for v in mn + mx):
                bad_bounds += 1
            else:
                for i in range(3):
                    min_xyz[i] = min(min_xyz[i], mn[i])
                    max_xyz[i] = max(max_xyz[i], mx[i])

    # Count primitives with normals and UVs
    prims_total = 0
    prims_with_normals = 0
    prims_with_uv = 0
    for m in meshes:
        for p in m.get("primitives", []):
            prims_total += 1
            attrs = p.get("attributes", {})
            if "NORMAL" in attrs:
                prims_with_normals += 1
            if "TEXCOORD_0" in attrs:
                prims_with_uv += 1

    return {
        "file": str(path.relative_to(ROOT)),
        "size_mb": round(len(data) / (1024 * 1024), 3),
        "meshes": len(meshes),
        "primitives": prims_total,
        "prims_with_normals": prims_with_normals,
        "prims_with_uv": prims_with_uv,
        "materials": len(materials),
        "textures": len(textures),
        "images": len(images),
        "bad_bounds": bad_bounds,
        "bbox_min": [round(v, 2) for v in min_xyz] if min_xyz[0] < 1e9 else None,
        "bbox_max": [round(v, 2) for v in max_xyz] if max_xyz[0] > -1e9 else None,
    }


def main() -> int:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    qa = cfg["qa"]
    errors: list[str] = []

    if not MANIFEST_PATH.exists():
        print("FAIL: exports/manifest.json missing")
        return 1

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    totals = manifest["totals"]
    print("=== UniCal Walk QA Validation ===")
    print(f"Total vertices : {totals['vertices']:,}")
    print(f"Total triangles: {totals['triangles']:,}")
    print(f"Buildings      : {totals['buildings']} (cubi={totals['cubi']}, landmarks={totals['landmarks']}, context={totals['context']})")
    print(f"Trees          : {totals['trees']}")

    if totals["triangles"] > qa["max_total_triangles"]:
        errors.append(f"Triangle count {totals['triangles']} exceeds budget {qa['max_total_triangles']}")
    if totals["buildings"] < qa["min_expected_buildings"]:
        errors.append(f"Building count {totals['buildings']} below minimum {qa['min_expected_buildings']}")

    web_glb = ROOT / "exports" / "web" / "unical_campus.glb"
    web_info = inspect_glb(web_glb)
    print(f"\nWeb GLB: {json.dumps(web_info, indent=2)}")
    if web_info["size_mb"] > qa["max_web_glb_mb"]:
        errors.append(f"Web GLB {web_info['size_mb']} MB exceeds budget {qa['max_web_glb_mb']} MB")
    if web_info["bad_bounds"] > 0:
        errors.append(f"Web GLB has {web_info['bad_bounds']} non-finite accessor bounds")
    if web_info["prims_with_normals"] != web_info["primitives"]:
        errors.append("Some primitives are missing NORMAL attributes")
    if web_info["images"] < 5:
        errors.append(f"Expected embedded PBR textures, found only {web_info['images']} images")

    print("\nUnity Zone GLBs:")
    for zname, zinfo in manifest["zones"].items():
        zp = ROOT / zinfo["unity_glb"]
        info = inspect_glb(zp)
        status = "OK" if info["bad_bounds"] == 0 and info["prims_with_normals"] == info["primitives"] else "FAIL"
        print(f"  [{status}] {zname:10s} | {info['size_mb']:6.3f} MB | tris={zinfo['triangles']:7,} | mats={info['materials']:2d} | imgs={info['images']:2d} | collider={zinfo['collider']}")
        if status != "OK":
            errors.append(f"Zone {zname} failed GLB check")

    if errors:
        print("\nQA RESULT: FAILED")
        for e in errors:
            print("  -", e)
        return 1

    # Check mathematical clearance along Ponte Pietro Bucci AND verify enterable Cubo doorways align with bridge deck!
    bridge_path = ROOT / "data" / "processed" / "bridge.json"
    bldgs_path = ROOT / "data" / "processed" / "buildings.json"
    if bridge_path.exists() and bldgs_path.exists():
        from shapely.geometry import LineString, Polygon
        bdata = json.loads(bridge_path.read_text(encoding="utf-8"))
        bldgs = json.loads(bldgs_path.read_text(encoding="utf-8"))
        spine = LineString([bdata["start"], bdata["end"]])
        min_clear = float(bdata["width_m"]) * 0.5
        intrusions = []
        for b in bldgs:
            d = Polygon(b["footprint"]).distance(spine)
            if d < min_clear - 0.05:
                intrusions.append((b["id"], b["name"], round(d, 2)))
        if intrusions:
            errors.append(f"Bridge walkway blocked by {len(intrusions)} buildings: {intrusions[:5]}")
        else:
            print(f"\nBridge corridor check: OK (0 buildings intruding within {min_clear:.2f} m of centerline)")

        # Check the whole centreline against the actual solids below each
        # crossing, including headroom above the highest sampled point.
        roads = json.loads((bridge_path.parent / "roads.json").read_text())
        by_id = {b["id"]: b for b in bldgs}
        routes = {r["id"]: r for r in roads}
        for way, block in ((31321562, 1279375197), (340920776, 259932481),
                           (1159179710, 440912260), (1159179717, 440912260)):
            building = by_id.get(f"w{block}")
            route = routes.get(f"w{way}_0")
            if not building or not route or not building.get("supports"):
                errors.append(f"Missing ground passage for way {way} through {block}")
                continue
            line = LineString([p[:2] for p in route["points"]])
            space = min(line.distance(Polygon(ring)) for ring in building["supports"])
            headroom = building["soffit"] - max(pt[2] for pt in route["points"])
            print(f"Passage {way}: lateral clearance {space:.2f} m, headroom >= {headroom:.2f} m before paving")
            if space < route["width"] / 2 or headroom < 2.4:
                errors.append(f"Restricted passage for way {way} through {block}")

        # Verify enterable Cubo presets sit flush on bridge deck (NOT underground!)
        prof = bdata["profile"]
        for preset in manifest.get("presets", []):
            if preset.get("id") == "inside_cubo":
                px, py, pz = preset["pos"][0], preset["pos"][1], preset["pos"][2]
                best = min(prof, key=lambda p: (p["x"] - px) ** 2 + (p["y"] - (-pz)) ** 2)
                delta = py - (best["deck_z"] + 1.75)
                print(f"Doorway check ({preset['label']}): eye_y={py:.2f}m vs deck+1.75={best['deck_z']+1.75:.2f}m (delta={delta:+.2f}m)")
                if abs(delta) > 0.6:
                    errors.append(f"Enterable Cubo doorway misaligned from bridge deck by {delta:+.2f}m")

        # Verify Cubi foundations aren't buried excessively deep below ground_min
        deep_cubi = [b for b in bldgs if b["category"] == "cubo" and (b["ground_min"] - b["base_z"]) > 4.0]
        if deep_cubi:
            errors.append(f"{len(deep_cubi)} Cubi anchored >4m below ground_min")
        else:
            print("Cubi foundation check: OK (all anchored cleanly within 0..4m below ground_min)")

    if errors:
        print("\nQA RESULT: FAILED")
        for e in errors:
            print("  -", e)
        return 1

    print("\nQA RESULT: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
