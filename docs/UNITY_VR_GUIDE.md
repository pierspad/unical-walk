# Unity & VR Import Guide

`exports/unity/` contains modular, metric-scaled (`1 unit = 1 m`) glTF 2.0 `.glb` files split by semantic zone so you can control colliders, LODs, culling, and lightmaps independently.

## Recommended Unity Packages
- **glTFast** (`com.unity.cloud.gltfast`) — fast native runtime & editor glTF 2.0 importer for URP/HDRP.
- **XR Interaction Toolkit** (if targeting VR headsets).

## Zone Breakdown & Collider Setup
Check `exports/manifest.json` for exact object names and triangle counts:

| File | Content | Recommended Collider | Static Flags |
|---|---|---|---|
| `unical_terrain.glb` | Arcavacata/Rende elevation mesh | `MeshCollider` (non-convex) | Contribute GI, Occludee Static |
| `unical_bridge.glb` | Ponte Pietro Bucci (upper + lower deck + piers) | `MeshCollider` (non-convex) | Contribute GI, Occluder/ee Static |
| `unical_cubi.glb` | UniCal Cubi buildings | `MeshCollider` or simplified box colliders | Contribute GI, Occluder Static |
| `unical_landmarks.glb` | Aula Magna, Mense, Biblioteca, Teatro | `MeshCollider` | Contribute GI, Occluder Static |
| `unical_context.glb` | Surrounding campus & residential buildings | `MeshCollider` (or disable far away) | Contribute GI, Occludee Static |
| `unical_roads.glb` | Roads, footpaths, parking, plazas, water | Optional (or raycast ground layer) | Batching Static |
| `unical_vegetation.glb` | Mediterranean pines, oaks, cypresses | **None** (or thin trunk capsule) | Dynamic / Instanced |
| `unical_props.glb` | Streetlights | **None** | Batching Static |

## VR Performance Tips
- Keep `XR Origin` scale at `(1, 1, 1)` — eye height is naturally ~1.7 m on Ponte Pietro Bucci.
- Enable **GPU Instancing** on materials shared across repeated zones.
- Set `Mat_GlassRail` to Transparent / Alpha Blend; all other materials are Opaque PBR.
- For mobile standalone headsets (e.g., Quest), consider baking directional shadows (`Mixed` or `Baked` mode) and lowering texture resolution to 512 px / ASTC compression.
