#!/usr/bin/env python3
"""Build the complete UniCal 3D campus in Blender, export Unity/Web GLBs, and render QA views.

Run headless:
  blender --background --factory-startup --python blender/builders/build_campus.py -- [--no-render]
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

import bmesh
import bpy
from mathutils import Vector

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "blender"))

from kits.bridge import build_ponte_bucci
from kits.context import build_context_batch, build_landmarks_batch
from kits.cubo import build_cubi_batch
from kits.materials import apply_box_uv, build_material_library
from kits.props import build_streetlights_batch, build_trees_batch


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_collection(name: str) -> bpy.types.Collection:
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def build_terrain_mesh(terrain: dict, mats: dict, col: bpy.types.Collection) -> bpy.types.Object:
    nx = int(terrain["nx"])
    ny = int(terrain["ny"])
    step = float(terrain["step_m"])
    x0 = float(terrain["x_min"])
    y0 = float(terrain["y_min"])
    heights = terrain["heights"]

    bm = bmesh.new()
    grid = []
    for j in range(ny):
        row = []
        y = y0 + j * step
        for i in range(nx):
            x = x0 + i * step
            z = float(heights[j][i])
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)

    for j in range(ny - 1):
        for i in range(nx - 1):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            f.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Terrain_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("UniCal_Terrain", mesh)
    obj.data.materials.append(mats["grass"])
    apply_box_uv(obj, scale=0.045)
    col.objects.link(obj)
    return obj


def sample_terrain_height(terrain: dict, x: float, y: float) -> float:
    x0 = float(terrain["x_min"])
    y0 = float(terrain["y_min"])
    step = float(terrain["step_m"])
    nx = int(terrain["nx"])
    ny = int(terrain["ny"])
    heights = terrain["heights"]
    fx = max(0.0, min(nx - 1.001, (x - x0) / step))
    fy = max(0.0, min(ny - 1.001, (y - y0) / step))
    i0, j0 = int(fx), int(fy)
    ax, ay = fx - i0, fy - j0
    v00, v10 = heights[j0][i0], heights[j0][i0 + 1]
    v01, v11 = heights[j0 + 1][i0], heights[j0 + 1][i0 + 1]
    return float((v00 * (1 - ax) + v10 * ax) * (1 - ay) + (v01 * (1 - ax) + v11 * ax) * ay)


def build_roads_and_areas(roads: list[dict], areas: list[dict], terrain: dict, mats: dict, col: bpy.types.Collection) -> list[bpy.types.Object]:
    """Build draped terrain ribbons for roads/footpaths and polygonal overlays for parks/parking/plazas/water."""
    mat_list = [
        mats["asphalt"],     # 0 vehicle roads
        mats["paving"],      # 1 pedestrian paths / plazas
        mats["grass_park"],  # 2 campus parks / green lawns
        mats["water"],       # 3 water bodies
        mats["curb"],        # 4 parking edge / curb
    ]
    bm = bmesh.new()

    # 1. Grounded roads & footpaths following terrain closely
    for r in roads:
        pts = r["points"]
        if len(pts) < 2:
            continue
        half_w = float(r["width"]) * 0.5
        mat_idx = 1 if r["kind"] == "foot" else 0
        lift = 0.30 if r["kind"] == "foot" else 0.24

        left_verts = []
        right_verts = []
        for i, p in enumerate(pts):
            cur = Vector((float(p[0]), float(p[1]), 0.0))
            if i == 0:
                nxt = Vector((float(pts[i + 1][0]), float(pts[i + 1][1]), 0.0))
                tangent = nxt - cur
            elif i == len(pts) - 1:
                prv = Vector((float(pts[i - 1][0]), float(pts[i - 1][1]), 0.0))
                tangent = cur - prv
            else:
                prv = Vector((float(pts[i - 1][0]), float(pts[i - 1][1]), 0.0))
                nxt = Vector((float(pts[i + 1][0]), float(pts[i + 1][1]), 0.0))
                tangent = nxt - prv
            if tangent.length < 1e-4:
                continue
            tangent.normalize()
            perp = Vector((tangent.y, -tangent.x, 0.0))
            lp = cur - perp * half_w
            rp = cur + perp * half_w
            lz = sample_terrain_height(terrain, lp.x, lp.y) + lift
            rz = sample_terrain_height(terrain, rp.x, rp.y) + lift
            # Keep center raised slightly above terrain chord
            left_verts.append(bm.verts.new((lp.x, lp.y, lz)))
            right_verts.append(bm.verts.new((rp.x, rp.y, rz)))

        for i in range(len(left_verts) - 1):
            try:
                f = bm.faces.new((left_verts[i], right_verts[i], right_verts[i + 1], left_verts[i + 1]))
                f.material_index = mat_idx
            except ValueError:
                pass

    # 2. Area polygons (parking, plazas, water, parks) gently draped above terrain
    kind_cfg = {
        "parking": (0, 0.12),
        "plaza": (1, 0.14),
        "green": (2, 0.08),
        "water": (3, 0.18),
    }
    for a in areas:
        k = a.get("kind")
        if k not in kind_cfg:
            continue
        poly = a.get("polygon", [])
        if len(poly) < 3:
            continue
        mat_idx, lift = kind_cfg[k]
        # Fan from centroid so concave/hilly polygons conform nicely to slope
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        cz = sample_terrain_height(terrain, cx, cy) + lift
        c_vert = bm.verts.new((cx, cy, cz))
        ring = [bm.verts.new((float(p[0]), float(p[1]), sample_terrain_height(terrain, float(p[0]), float(p[1])) + lift)) for p in poly]
        for i in range(len(ring)):
            try:
                f = bm.faces.new((c_vert, ring[i], ring[(i + 1) % len(ring)]))
                f.material_index = mat_idx
            except ValueError:
                pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_GroundLayers_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("UniCal_GroundLayers", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.14)
    col.objects.link(obj)
    return [obj]


def setup_lighting(cfg: dict) -> None:
    scene = bpy.context.scene
    # Sun light matching Calabrian late-afternoon angle
    elev = math.radians(float(cfg["sun"]["elevation_deg"]))
    az = math.radians(float(cfg["sun"]["azimuth_deg"]))
    sun_dir = Vector((math.cos(elev) * math.sin(az), math.cos(elev) * math.cos(az), math.sin(elev)))

    sun_data = bpy.data.lights.new(name="Sun_Calabria", type="SUN")
    sun_data.energy = 4.2
    sun_data.color = (1.0, 0.95, 0.87)
    sun_data.angle = math.radians(1.2)
    sun_obj = bpy.data.objects.new(name="Sun_Calabria", object_data=sun_data)
    sun_obj.rotation_euler = sun_dir.to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(sun_obj)

    # Sky background (clean gradient for crisp outdoor renders)
    world = bpy.data.worlds.new("World_UniCal")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.42, 0.62, 0.88, 1.0)
    bg.inputs["Strength"].default_value = 0.95
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def blender_to_gltf(p: tuple[float, float, float]) -> list[float]:
    """Convert Blender Z-up (x, y, z) to glTF/Unity/Three.js Y-up (x, z, -y)."""
    return [round(float(p[0]), 2), round(float(p[2]), 2), round(float(-p[1]), 2)]


def make_camera(name: str, loc: tuple[float, float, float], target: tuple[float, float, float], lens_mm: float = 28.0) -> bpy.types.Object:
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.clip_start = 0.5
    cam_data.clip_end = 4000.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(cam_obj)
    return cam_obj


def export_glb(objects: list[bpy.types.Object], out_path: pathlib.Path, export_yup: bool = True, webp_textures: bool = False) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    kwargs = dict(
        filepath=str(out_path),
        export_format="GLB",
        use_selection=True,
        export_yup=export_yup,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="WEBP" if webp_textures else "AUTO",
    )
    if webp_textures:
        kwargs["export_image_quality"] = 80
    bpy.ops.export_scene.gltf(**kwargs)
    mb = out_path.stat().st_size / (1024 * 1024)
    print(f"[export] {out_path.relative_to(ROOT)} ({mb:.2f} MB)")


def configure_render_engine() -> None:
    scene = bpy.context.scene
    # Prefer Cycles CPU for ultra-clean deterministic headless renders (EEVEE headless can fail without DISPLAY on Linux)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-render", action="store_true", help="Skip verification PNG renders")
    args = ap.parse_args(argv)

    cfg = json.loads((ROOT / "config" / "project.json").read_text(encoding="utf-8"))
    proc = ROOT / "data" / "processed"
    terrain = json.loads((proc / "terrain.json").read_text(encoding="utf-8"))
    bridge = json.loads((proc / "bridge.json").read_text(encoding="utf-8"))
    buildings = json.loads((proc / "buildings.json").read_text(encoding="utf-8"))
    roads = json.loads((proc / "roads.json").read_text(encoding="utf-8"))
    areas = json.loads((proc / "areas.json").read_text(encoding="utf-8"))
    trees = json.loads((proc / "trees.json").read_text(encoding="utf-8"))

    clear_scene()
    mats = build_material_library(proc / "textures")

    cols = {name: make_collection(f"Zone_{name.capitalize()}") for name in cfg["zones"].keys()}

    cubi_list = [b for b in buildings if b["category"] == "cubo"]
    landmark_list = [b for b in buildings if b["category"] == "landmark"]
    context_list = [b for b in buildings if b["category"] == "context"]

    zone_objects: dict[str, list[bpy.types.Object]] = {}
    zone_objects["terrain"] = [build_terrain_mesh(terrain, mats, cols["terrain"])]
    zone_objects["roads"] = build_roads_and_areas(roads, areas, terrain, mats, cols["roads"])
    zone_objects["bridge"] = build_ponte_bucci(bridge, mats, cols["bridge"])
    cubi_objs, cubi_floor_objs, enterable_meta = build_cubi_batch(cubi_list, mats, cols["cubi"], bridge_data=bridge)
    zone_objects["cubi"] = cubi_objs + cubi_floor_objs
    zone_objects["landmarks"] = build_landmarks_batch(landmark_list, mats, cols["landmarks"])
    zone_objects["context"] = build_context_batch(context_list, mats, cols["context"])
    zone_objects["vegetation"] = build_trees_batch(trees, mats, cols["vegetation"])
    zone_objects["props"] = build_streetlights_batch(roads, int(cfg["campus"]["max_streetlights"]), mats, cols["props"])

    setup_lighting(cfg)

    # Compute exact dynamic camera views along Ponte Pietro Bucci from real processed data
    prof = bridge["profile"]
    p_south = prof[min(5, len(prof) - 1)]
    p_mid = prof[len(prof) // 2]
    p_north = prof[max(0, len(prof) - 6)]
    p_q1 = prof[len(prof) // 4]
    p_q3 = prof[(3 * len(prof)) // 4]

    axis = Vector((bridge["axis"][0], bridge["axis"][1], 0.0)).normalized()
    right = Vector((axis.y, -axis.x, 0.0)).normalized()

    cam_specs = {
        "overview": (
            "Vista Aerea",
            (p_mid["x"] + right.x * 380 - axis.x * 460, p_mid["y"] + right.y * 380 - axis.y * 460, p_mid["deck_z"] + 195),
            (p_mid["x"], p_mid["y"], p_mid["deck_z"] + 5),
            30.0,
            "orbit",
        ),
        "bridge_south": (
            "Ponte Bucci (Sud)",
            (p_south["x"], p_south["y"], p_south["deck_z"] + 1.85),
            (p_q1["x"], p_q1["y"], p_q1["deck_z"] + 1.85),
            24.0,
            "walk",
        ),
        "bridge_mid": (
            "Ponte Bucci (Centro)",
            (p_mid["x"], p_mid["y"], p_mid["deck_z"] + 1.85),
            (p_q3["x"], p_q3["y"], p_q3["deck_z"] + 1.85),
            24.0,
            "walk",
        ),
        "bridge_north": (
            "Ponte Bucci (Nord)",
            (p_north["x"], p_north["y"], p_north["deck_z"] + 1.85),
            (p_q3["x"], p_q3["y"], p_q3["deck_z"] + 1.85),
            24.0,
            "walk",
        ),
        "cubi_side": (
            "Cubi & Viadotto",
            (p_mid["x"] - right.x * 165 - axis.x * 95, p_mid["y"] - right.y * 165 - axis.y * 95, p_mid["deck_z"] + 28),
            (p_mid["x"], p_mid["y"], p_mid["deck_z"] + 4),
            28.0,
            "orbit",
        ),
    }

    # Export per-zone GLBs for Unity streaming & modular colliders
    all_objs = []
    zone_stats = {}
    for zname, objs in zone_objects.items():
        if not objs:
            continue
        all_objs.extend(objs)
        tris = sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons) for o in objs if o.type == "MESH")
        verts = sum(len(o.data.vertices) for o in objs if o.type == "MESH")
        out_u = ROOT / "exports" / "unity" / f"unical_{zname}.glb"
        export_glb(objs, out_u, export_yup=True)
        zone_stats[zname] = {
            "objects": [o.name for o in objs],
            "vertices": verts,
            "triangles": tris,
            "collider": bool(cfg["zones"][zname]["collider"]),
            "unity_glb": str(out_u.relative_to(ROOT)),
            "size_mb": round(out_u.stat().st_size / (1024 * 1024), 3),
        }

    # Export standalone Unity Prefab GLBs + instances.json (edit 1 prefab -> all 650+ instances update!)
    prefab_dir = ROOT / "exports" / "unity" / "prefabs"
    prefab_dir.mkdir(parents=True, exist_ok=True)
    prefab_col = make_collection("_TempPrefabs")
    prefab_defs = {
        "Tree_Oak": lambda: build_trees_batch([{"x": 0, "y": 0, "z": 0, "scale": 1.0, "kind": "oak"}], mats, prefab_col),
        "Tree_Pine": lambda: build_trees_batch([{"x": 0, "y": 0, "z": 0, "scale": 1.0, "kind": "pine"}], mats, prefab_col),
        "Tree_Cypress": lambda: build_trees_batch([{"x": 0, "y": 0, "z": 0, "scale": 1.0, "kind": "cypress"}], mats, prefab_col),
    }
    for pname, builder in prefab_defs.items():
        pobjs = builder()
        export_glb(pobjs, prefab_dir / f"{pname}.glb", export_yup=True, webp_textures=False)
        for po in pobjs:
            bpy.data.objects.remove(po, do_unlink=True)
    bpy.data.collections.remove(prefab_col)

    instances_out = []
    for t in trees:
        kind = t.get("kind", "oak")
        pname = {"pine": "Tree_Pine", "cypress": "Tree_Cypress"}.get(kind, "Tree_Oak")
        instances_out.append({
            "prefab": pname,
            "pos": blender_to_gltf((float(t["x"]), float(t["y"]), float(t["z"]))),
            "yaw_deg": round(float((hash((t["x"], t["y"])) % 360)), 1),
            "scale": round(float(t.get("scale", 1.0)), 2),
        })
    (ROOT / "exports" / "unity" / "instances.json").write_text(
        json.dumps({"coordinate_system": "Unity Y-up metres", "instances": instances_out}, indent=2),
        encoding="utf-8",
    )
    print(f"[unity-prefabs] Exported {len(prefab_defs)} prefab GLBs + {len(instances_out)} instances -> exports/unity/instances.json")

    # Export unified WebP-compressed GLB for fast Web & GitHub Pages loading
    web_glb = ROOT / "exports" / "web" / "unical_campus.glb"
    export_glb(all_objs, web_glb, export_yup=True, webp_textures=True)

    # Copy to web/public/models/ for zero-config serving
    web_public = ROOT / "web" / "public" / "models" / "unical_campus.glb"
    web_public.parent.mkdir(parents=True, exist_ok=True)
    web_public.write_bytes(web_glb.read_bytes())

    # Save Blender master scene for direct inspection / manual tweaking
    blend_path = ROOT / "blender" / "unical_campus.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"[save] {blend_path.relative_to(ROOT)}")

    # Export manifest with glTF/Unity/Three.js (+Y up) coordinates
    # Pick a real road spawn near the middle of campus for Car Drive mode
    road_candidates = [r for r in roads if r.get("kind") == "road" and r.get("highway") in ("tertiary", "unclassified", "service") and len(r.get("points", [])) >= 2]
    car_spawn_b = (p_south["x"] + right.x * 28, p_south["y"] + right.y * 28, p_south["ground_z"] + 0.5)
    car_heading_b = (axis.x, axis.y)
    if road_candidates:
        best_r = min(road_candidates, key=lambda r: abs(r["points"][0][1] - p_mid["y"]))
        rp0, rp1 = best_r["points"][0], best_r["points"][1]
        car_spawn_b = (rp0[0], rp0[1], rp0[2] + 0.45)
        dx, dy = rp1[0] - rp0[0], rp1[1] - rp0[1]
        dlen = math.hypot(dx, dy) or 1.0
        car_heading_b = (dx / dlen, dy / dlen)

    # Add dedicated "Ponte Coperto (Sotto)" preset directly on the lower covered vehicular/pedestrian deck!
    if p_mid["deck_z"] - float(bridge["lower_height_m"]) > p_mid["ground_z"] - 0.1:
        lower_z = p_mid["deck_z"] - float(bridge["lower_height_m"])
        cam_specs["bridge_covered"] = (
            "Ponte Coperto (Sotto)",
            (p_mid["x"], p_mid["y"], lower_z + 1.85),
            (p_q3["x"], p_q3["y"], lower_z + 1.85),
            24.0,
            "walk",
        )

    # Add "Dentro Cubo" preset right outside an enterable Cubo's open doorway!
    if enterable_meta:
        em0 = enterable_meta[len(enterable_meta) // 2]
        ep = em0["entry"]
        ip = em0["inside"]
        cam_specs["inside_cubo"] = (
            f"Dentro {em0['name']}",
            (ep[0], ep[1], ep[2] + 1.75),
            (ip[0], ip[1], ip[2] + 1.75),
            24.0,
            "walk",
        )

    # Export compact building colliders (AABB for solid buildings, wall segments for enterable Cubi!)
    enterable_ids = {m["id"] for m in enterable_meta}
    colliders = []
    wall_colliders = []
    for b in buildings:
        if b["id"] in enterable_ids:
            continue
        fp = b.get("footprint", [])
        if len(fp) < 3:
            continue
        xs_b = [float(p[0]) for p in fp]
        zs_b = [float(-p[1]) for p in fp]  # Blender +Y -> glTF -Z
        colliders.append([
            round(min(xs_b), 1),
            round(min(zs_b), 1),
            round(max(xs_b), 1),
            round(max(zs_b), 1),
            round(float(b["base_z"]) - 2.0, 1),
            round(float(b["top_z"]), 1),
        ])
    for em in enterable_meta:
        for wx0, wy0, wx1, wy1 in em["wall_segments"]:
            wall_colliders.append([
                round(wx0, 2), round(-wy0, 2),
                round(wx1, 2), round(-wy1, 2),
                round(em["lobby_z"] - 0.5, 2),
                round(em["lobby_z"] + 3.8, 2),
            ])

    manifest = {
        "name": cfg["name"],
        "version": cfg["version"],
        "coordinate_system": "glTF 2.0 right-handed Y-up (metres, 1 unit = 1 m)",
        "origin_latlon": cfg["origin"],
        "ref_elevation_m": terrain["ref_elevation_m"],
        "bridge_length_m": bridge["length_m"],
        "sun": cfg["sun"],
        "colliders": colliders,
        "wall_colliders": wall_colliders,
        "enterable_cubi_count": len(enterable_meta),
        "spawns": {
            "omino": {
                "pos": blender_to_gltf((p_south["x"], p_south["y"], p_south["deck_z"] + 0.15)),
                "heading": [round(float(axis.x), 4), 0.0, round(float(-axis.y), 4)],
            },
            "omino_covered": {
                "pos": blender_to_gltf((p_mid["x"], p_mid["y"], p_mid["deck_z"] - float(bridge["lower_height_m"]) + 0.15)),
                "heading": [round(float(axis.x), 4), 0.0, round(float(-axis.y), 4)],
            },
            "car": {
                "pos": blender_to_gltf(car_spawn_b),
                "heading": [round(float(car_heading_b[0]), 4), 0.0, round(float(-car_heading_b[1]), 4)],
            },
        },
        "bridge_spine_gltf": {
            "start": blender_to_gltf((bridge["start"][0], bridge["start"][1], p_south["deck_z"])),
            "end": blender_to_gltf((bridge["end"][0], bridge["end"][1], p_north["deck_z"])),
        },
        "terrain_bounds_gltf": {
            "x_min": float(terrain["x_min"]),
            "x_max": float(terrain["x_max"]),
            "z_min": float(-terrain["y_max"]),
            "z_max": float(-terrain["y_min"]),
        },
        "totals": {
            "vertices": sum(z["vertices"] for z in zone_stats.values()),
            "triangles": sum(z["triangles"] for z in zone_stats.values()),
            "buildings": len(buildings),
            "cubi": len(cubi_list),
            "landmarks": len(landmark_list),
            "context": len(context_list),
            "trees": len(trees),
            "web_glb_mb": round(web_glb.stat().st_size / (1024 * 1024), 3),
        },
        "zones": zone_stats,
        "presets": [
            {
                "id": cid,
                "label": label,
                "pos": blender_to_gltf(pos),
                "target": blender_to_gltf(tgt),
                "mode": mode,
            }
            for cid, (label, pos, tgt, _lens, mode) in cam_specs.items()
        ],
    }
    manifest_path = ROOT / "exports" / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    # Also place manifest next to the web GLB
    (ROOT / "web" / "public" / "models" / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[manifest] {manifest_path.relative_to(ROOT)}")

    # Render crisp verification PNGs in headless Cycles
    if not args.no_render:
        configure_render_engine()
        renders_dir = ROOT / "renders"
        renders_dir.mkdir(parents=True, exist_ok=True)
        for cid in ("overview", "bridge_mid", "cubi_side", "bridge_south"):
            _label, pos, tgt, lens, _mode = cam_specs[cid]
            cam = make_camera(f"Cam_{cid}", pos, tgt, lens)
            bpy.context.scene.camera = cam
            out_png = renders_dir / f"{cid}.png"
            bpy.context.scene.render.filepath = str(out_png)
            bpy.ops.render.render(write_still=True)
            print(f"[render] {out_png.relative_to(ROOT)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
