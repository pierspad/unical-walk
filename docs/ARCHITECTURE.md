# Architecture — `unical-walk`

## Why Python + NumPy + Shapely + Blender now (and Rust/C++ later)
Most compute-heavy work is already running in compiled C/C++:
- **Blender 5.3** (`bmesh`, GLB exporter, Cycles) is C/C++.
- **Shapely** (GEOS) and **NumPy** are C/C++/Fortran.

The thin orchestration layer is Python so iteration stays fast, readable, and extremely **token-efficient** (far less boilerplate and compile debugging than writing a custom C++/Rust glTF + geometry kernel from scratch).

### Clean upgrade path for `cosenza-walk`
The intermediate contract in `data/processed/` is plain, language-agnostic JSON in local ENU metres (`+X` East, `+Y` North, `+Z` Up):
- `terrain.json`
- `bridge.json`
- `buildings.json`
- `roads.json`
- `areas.json`
- `trees.json`

When scaling to the entire Cosenza–Rende valley (tens of thousands of buildings or raw LAZ LiDAR point clouds), you can swap **only** `tools/fetch_data.py` + `tools/process_data.py` with a Rust (`geo`, `las`, `rayon`) or C++ ETL binary emitting the exact same JSON/binary chunks without touching the Blender kits, Unity exporter, or Web viewer.

## PBR Texture Strategy (Engine-Agnostic)
Instead of relying on Blender-only procedural shader nodes (which break on glTF export), `blender/kits/materials.py` generates seamless tileable **albedo, roughness, and normal PNG maps** using NumPy and wires them into standard `Principled BSDF` sockets. Every exported `.glb` carries real embedded PBR maps ready for **Unity, Godot, Unreal, VR, and Three.js**.

## Coordinate System Mapping
| Stage | Handedness | Up Axis | Scale |
|---|---|---|---|
| `data/processed/*.json` & Blender | Right-handed ENU | `+Z` up (`+Y` North, `+X` East) | `1 unit = 1 m` |
| glTF 2.0 / Unity / Three.js | Right-handed | `+Y` up (`-Z` North, `+X` East) | `1 unit = 1 m` |

Conversion is applied cleanly once at export (`export_yup=True`), and `exports/manifest.json` stores camera/spawn presets already converted to `+Y` up.
