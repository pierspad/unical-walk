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

sys.path.insert(0, str(ROOT / "tools"))
from terrain_mesh import sample
from kits.bridge import build_ponte_bucci
from kits.context import build_context_batch, build_landmarks_batch
from kits.cubo import build_cubi_batch
from kits.materials import apply_box_uv, build_material_library
from kits.props import build_benches_batch, build_streetlights_batch, build_tree_prototypes, build_trees_batch
from kits.south_entrance import build_south_entrance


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
            a, b = grid[j][i:i+2]
            d, c = grid[j+1][i:i+2]
            if terrain.get("centers") and terrain["centers"][j][i] is not None:
                mid = bm.verts.new((x0+(i+.5)*step, y0+(j+.5)*step, terrain["centers"][j][i]))
                for start, end in ((a,b),(b,c),(c,d),(d,a)):
                    bm.faces.new((start, end, mid)).smooth = True
                continue
            bm.faces.new((a, b, c)).smooth = True
            bm.faces.new((a, c, d)).smooth = True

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
    return sample(terrain["heights"], terrain.get("centers"), (x-x0)/step, (y-y0)/step)


def build_roads_and_areas(surfaces, mats, col):
    materials = {"lines": "marking_white", "road": "asphalt", "parking": "asphalt", "foot": "sidewalk_pink",
                 "court": "sidewalk_pink", "plaza": "paving", "green": "grass_park", "water": "water"}
    mat_list = []
    mesh = bpy.data.meshes.new("UniCal_GroundLayers_Mesh")
    vertices, faces, indices = {}, [], []
    for kind, triangles in surfaces.items():
        mat = mats[materials[kind]]
        if mat not in mat_list:
            mat_list.append(mat)
        for tri in triangles:
            a, b, c = tri
            if (b[0]-a[0])*(c[1]-a[1]) < (b[1]-a[1])*(c[0]-a[0]):
                tri.reverse()
            faces.append(tuple(vertices.setdefault(tuple(v), len(vertices)) for v in tri))
            indices.append(mat_list.index(mat))
    mesh.from_pydata(list(vertices), [], faces)
    obj = bpy.data.objects.new("UniCal_GroundLayers", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    mesh.polygons.foreach_set("material_index", indices)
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


def export_glb(
    objects: list[bpy.types.Object],
    out_path: pathlib.Path,
    export_yup: bool = True,
    webp_textures: bool = False,
    draco: bool = False,
    webp_quality: int = 72,
) -> None:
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
        kwargs["export_image_quality"] = webp_quality
    if draco:
        kwargs["export_draco_mesh_compression_enable"] = True
        kwargs["export_draco_mesh_compression_level"] = 6
        kwargs["export_draco_position_quantization"] = 18
        kwargs["export_draco_normal_quantization"] = 10
        kwargs["export_draco_texcoord_quantization"] = 12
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
    benches = json.loads((proc / "benches.json").read_text(encoding="utf-8")) if (proc / "benches.json").exists() else []
    venues = json.loads((proc / "venues.json").read_text(encoding="utf-8")) if (proc / "venues.json").exists() else []

    clear_scene()
    mats = build_material_library(proc / "textures")

    cols = {name: make_collection(f"Zone_{name.capitalize()}") for name in cfg["zones"].keys()}

    cubi_list = [b for b in buildings if b["category"] == "cubo"]
    landmark_list = [b for b in buildings if b["category"] == "landmark"]
    context_list = [b for b in buildings if b["category"] == "context"]

    zone_objects: dict[str, list[bpy.types.Object]] = {}
    zone_objects["terrain"] = [build_terrain_mesh(terrain, mats, cols["terrain"])]
    zone_objects["roads"] = build_roads_and_areas(json.loads((proc / "surfaces.json").read_text()), mats, cols["roads"])
    extra_walls_blender: list[list[float]] = []
    cubi_objs, cubi_floor_objs, enterable_meta = build_cubi_batch(cubi_list, mats, cols["cubi"], bridge_data=bridge)
    zone_objects["bridge"] = (
        build_ponte_bucci(bridge, mats, cols["bridge"], enterable_meta, wall_out=extra_walls_blender)
        + build_south_entrance(bridge, terrain, mats, cols["bridge"], wall_out=extra_walls_blender)
    )
    zone_objects["cubi"] = cubi_objs + cubi_floor_objs
    zone_objects["landmarks"] = build_landmarks_batch(landmark_list, mats, cols["landmarks"])
    zone_objects["context"] = build_context_batch(context_list, mats, cols["context"])
    # Limit BMesh operations to small batches. Web uses instanced prototypes.
    zone_objects["vegetation"] = [
        obj for i in range(0, len(trees), 32)
        for obj in build_trees_batch(trees[i:i + 32], mats, cols["vegetation"])
    ]
    zone_objects["props"] = (
        build_streetlights_batch(roads, int(cfg["campus"]["max_streetlights"]), mats, cols["props"])
        + build_benches_batch(benches, mats, cols["props"])
    )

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

    # Spawn right on Piazza Ingresso Sud looking straight north up the flag-lined ramp between 0C & 0B!
    se = bridge.get("south_entrance") or {}
    plaza_info = se.get("plaza")
    pens_info = se.get("pensilina_platform")
    plaza_z = float(prof[0]["deck_z"])
    if plaza_info:
        pcx, pcy = float(plaza_info["center"][0]), float(plaza_info["center"][1])
        # Position slightly right-of-center on South Plaza so monument stele frames the left,
        # flag-lined ramp leads straight ahead, and Pensiline are visible on the right!
        omino_spawn_b = (
            pcx - axis.x * 13 + right.x * 5.5,
            pcy - axis.y * 13 + right.y * 5.5,
            plaza_z + 0.15,
        )
    else:
        omino_spawn_b = (prof[0]["x"] - axis.x * 12.0, prof[0]["y"] - axis.y * 12.0, plaza_z + 0.15)

    pens_cx = float(pens_info["center"][0]) if pens_info else 117.7
    pens_cy = float(pens_info["center"][1]) if pens_info else -695.6
    pens_gz = sample_terrain_height(terrain, pens_cx, pens_cy)

    def station_point(u, s, h):
        x = prof[0]["x"] + right.x*u + axis.x*s
        y = prof[0]["y"] + right.y*u + axis.y*s
        return (x, y, sample_terrain_height(terrain, x, y)+h)

    cam_specs = {
        "terminal_walk": ("Dalle pensiline", station_point(28, -4.5, 1.8), station_point(10, -2, 1.8), 24, "walk"),
        "court_walk": ("Cortile DeMaCS", station_point(61, 768, 1.8), station_point(0, 766, 1.8), 24, "walk"),
        "court_1b": ("Scala 1B · Cortile 2", station_point(32.3, 69, 1.8), station_point(33, 85, 1), 24, "walk"),
        "south_lower": ("Accesso coperto", station_point(6.6, 24, 1.8), station_point(6.6, 60, 1.8), 24, "walk"),
        "overview": (
            "Vista Aerea",
            (p_mid["x"] + right.x * 380 - axis.x * 460, p_mid["y"] + right.y * 380 - axis.y * 460, p_mid["deck_z"] + 195),
            (p_mid["x"], p_mid["y"], p_mid["deck_z"] + 5),
            30.0,
            "orbit",
        ),
        "pensiline": (
            "Pensiline & Ingresso Sud",
            station_point(12, -60, 33),
            station_point(10, 4, 3),
            24.0,
            "orbit",
        ),
        "demacs_scale": (
            "DeMaCS & Ponte (Scala)",
            station_point(106, 737, 38),
            station_point(30, 770, 7),
            28.0,
            "orbit",
        ),
        "bridge_south": (
            "Ponte Bucci (Sud)",
            (omino_spawn_b[0], omino_spawn_b[1], omino_spawn_b[2] + 1.68),
            (prof[4]["x"], prof[4]["y"], prof[4]["deck_z"] + 1.68),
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

    # Build 6 lightweight LOD tree prototype meshes for Web GLB instancing + Draco compression!
    proto_col = make_collection("_WebTreeProtos")
    proto_objs = build_tree_prototypes(mats, proto_col)

    # Downscale oversized (>512px) packed images to 512px strictly for the fast Web GLB export
    resized_imgs = []
    for img in bpy.data.images:
        if img.size[0] > 512 or img.size[1] > 512:
            if not img.packed_file:
                try:
                    img.pack()
                except Exception:
                    continue
            orig_w, orig_h = img.size[0], img.size[1]
            scale = 512.0 / max(orig_w, orig_h)
            img.scale(max(1, int(orig_w * scale)), max(1, int(orig_h * scale)))
            resized_imgs.append(img.name)
    if resized_imgs:
        print(f"[web-opt] Downscaled {len(resized_imgs)} textures to <=512px for fast web download")

    # Export unified Draco + WebP compressed Web GLB (uses tiny LOD tree prototypes instead of 152k baked trees!)
    web_objs = [o for o in all_objs if o not in zone_objects["vegetation"]] + proto_objs
    web_glb = ROOT / "exports" / "web" / "unical_campus.glb"
    export_glb(web_objs, web_glb, export_yup=True, webp_textures=True, draco=True, webp_quality=72)

    # Copy to web/public/models/ for zero-config serving
    web_public = ROOT / "web" / "public" / "models" / "unical_campus.glb"
    web_public.parent.mkdir(parents=True, exist_ok=True)
    web_public.write_bytes(web_glb.read_bytes())

    # Remove temp proto collection from Blender master scene before saving
    for po in proto_objs:
        bpy.data.objects.remove(po, do_unlink=True)
    bpy.data.collections.remove(proto_col)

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

    # Footprint walls at street level. Elevated wings have a separate height range.
    enterable_ids = {m["id"] for m in enterable_meta}
    colliders = []
    wall_colliders = []
    # The southern ramp has solid sides up to the covered entrance.
    for side in (-1, 1):
        for a, end in zip(prof[:3], prof[1:4]):
            wall_colliders.append([a["x"]+side*4.48*right.x, -a["y"]-side*4.48*right.y,
                                   end["x"]+side*4.48*right.x, -end["y"]-side*4.48*right.y,
                                   min(a["ground_z"],end["ground_z"])-2, max(a["deck_z"],end["deck_z"])+.6])
    for b in buildings:
        fp = b.get("footprint", [])
        if len(fp) < 3:
            continue
        if "supports" in b:
            for ring in b["supports"]:
                for a, end in zip(ring, ring[1:] + ring[:1]):
                    wall_colliders.append([a[0], -a[1], end[0], -end[1], b["base_z"]-4, b["top_z"]])
            continue
        # Follow actual walls at street level, including the foundations beneath
        # enterable lobbies. A rotated bounding box would close narrow alleys.
        if b["cubo_role"] != "bridge_wing":
            upper = b["bridge_deck_z"] - 0.6 if b["id"] in enterable_ids else b["top_z"]
            for a, end in zip(fp, fp[1:] + fp[:1]):
                wall_colliders.append([a[0], -a[1], end[0], -end[1], b["base_z"]-2, upper])
            continue
        xs_b = [float(p[0]) for p in fp]
        zs_b = [float(-p[1]) for p in fp]  # Blender +Y -> glTF -Z
        # For monumental elevated white bridge wings (29B, 32B, etc.), lift collider base to deck_z - 0.8
        # so cars & Omino pass freely through the 11 m open Piano Terra underpass!
        col_y0 = b["bridge_deck_z"] - .8
        colliders.append([
            round(min(xs_b), 1),
            round(min(zs_b), 1),
            round(max(xs_b), 1),
            round(max(zs_b), 1),
            round(col_y0, 1),
            round(float(b["top_z"]), 1),
        ])
    for em in enterable_meta:
        for wx0, wy0, wx1, wy1 in em["wall_segments"]:
            wall_colliders.append([
                round(wx0, 2), round(-wy0, 2),
                round(wx1, 2), round(-wy1, 2),
                round(em["lobby_z"] - 0.5, 2),
                round(em["lobby_z"] + 4.2, 2),
            ])
    # Add railing, stair-side, parapet, stele, and kiosk wall colliders from bridge & south_entrance
    for seg in extra_walls_blender:
        wx0, wy0, wx1, wy1, wz0, wz1, pad = seg
        wall_colliders.append([
            round(wx0, 2), round(-wy0, 2),
            round(wx1, 2), round(-wy1, 2),
            round(wz0, 2), round(wz1, 2),
            round(pad, 2),
        ])

    # Export compact green polygons for real-time 3D instanced grass tufts in Three.js
    grass_zones = []
    if se.get("unical_lawn"):
        ul = se["unical_lawn"]
        grass_zones.append({
            "priority": 1,
            "polygon": [[round(float(px), 1), round(-float(py), 1)] for px, py in ul["polygon"]],
        })
    for a in areas:
        if a.get("kind") == "green" and float(a.get("area_m2", 0)) >= 250.0:
            poly = a.get("polygon", [])
            if len(poly) >= 3:
                cx_a = sum(p[0] for p in poly) / len(poly)
                cy_a = sum(p[1] for p in poly) / len(poly)
                # Prioritize lawns near Ponte Bucci & South Entrance
                near = (abs(cx_a) < 260.0 and -820.0 < cy_a < 700.0)
                if near or len(grass_zones) < 22:
                    grass_zones.append({
                        "priority": 2 if near else 3,
                        "polygon": [[round(float(px), 1), round(-float(py), 1)] for px, py in poly],
                    })

    # Compact tree instances array for Three.js spatial chunked LOD InstancedMesh: [x, y, z, yaw, scale, kindIdx]
    kind_map = {"oak": 0, "pine": 1, "cypress": 2}
    tree_instances_gltf = []
    for t in trees:
        tx, ty, tz = blender_to_gltf((float(t["x"]), float(t["y"]), float(t["z"])))
        yaw = round(float((hash((t["x"], t["y"])) % 360) * math.pi / 180.0), 2)
        tree_instances_gltf.append([tx, ty, tz, yaw, round(float(t.get("scale", 1.0)), 2), kind_map.get(t.get("kind", "oak"), 0)])

    # Build structured Points of Interest (POIs) in glTF coordinates for the expandable minimap
    def _find_bldg_poi(match_fn, poi_id: str, label: str, short: str, category: str) -> dict | None:
        for b in buildings:
            if match_fn(b):
                fp = b.get("footprint") or []
                if not fp:
                    continue
                bcx = sum(float(p[0]) for p in fp) / len(fp)
                bcy = sum(float(p[1]) for p in fp) / len(fp)
                bz = float(b.get("ground_avg", b.get("base_z", 20.0)))
                return {
                    "id": poi_id,
                    "label": label,
                    "short": short,
                    "category": category,
                    "pos": blender_to_gltf((bcx, bcy, bz + 0.5)),
                    "deck": "upper",
                }
        return None

    pois: list[dict] = [
        {
            "id": "poi_pensiline",
            "label": "Pensiline Terminal",
            "short": "BUS",
            "category": "transit",
            "pos": blender_to_gltf((pens_cx, pens_cy, pens_gz + 0.5)),
            "deck": "upper",
        },
        {
            "id": "poi_south",
            "label": "Ingresso Sud",
            "short": "SUD",
            "category": "bridge",
            "pos": blender_to_gltf((omino_spawn_b[0], omino_spawn_b[1], plaza_z + 0.2)),
            "deck": "upper",
        },
        {
            "id": "poi_0bc",
            "label": "Cubi 0B / 0C",
            "short": "0BC",
            "category": "cubo",
            "pos": blender_to_gltf((prof[min(2, len(prof) - 1)]["x"], prof[min(2, len(prof) - 1)]["y"], prof[min(2, len(prof) - 1)]["deck_z"] + 0.2)),
            "deck": "upper",
        },
        {
            "id": "poi_1b",
            "label": "Scala 1B",
            "short": "1B",
            "category": "cubo",
            "pos": blender_to_gltf(station_point(32.3, 69, 0.4)),
            "deck": "upper",
        },
        {
            "id": "poi_bridge_mid",
            "label": "Ponte Scoperto",
            "short": "SUP",
            "category": "bridge",
            "pos": blender_to_gltf((p_mid["x"], p_mid["y"], p_mid["deck_z"] + 0.2)),
            "deck": "upper",
        },
        {
            "id": "poi_bridge_low",
            "label": "Ponte Coperto",
            "short": "INF",
            "category": "bridge",
            "pos": blender_to_gltf((p_mid["x"], p_mid["y"], p_mid["deck_z"] - float(bridge["lower_height_m"]) + 0.2)),
            "deck": "lower",
        },
        {
            "id": "poi_demacs",
            "label": "DeMaCS (30B/31B)",
            "short": "MAT",
            "category": "dept",
            "pos": blender_to_gltf(station_point(30, 770, 0.5)),
            "deck": "upper",
        },
        {
            "id": "poi_north",
            "label": "Ingresso Nord",
            "short": "NORD",
            "category": "bridge",
            "pos": blender_to_gltf((p_north["x"], p_north["y"], p_north["deck_z"] + 0.2)),
            "deck": "upper",
        },
    ]
    anfi = bridge.get("anfiteatro")
    if anfi and anfi.get("center"):
        pois.append({
            "id": "poi_anfiteatro",
            "label": "Anfiteatro",
            "short": "ANF",
            "category": "landmark",
            "pos": blender_to_gltf((float(anfi["center"][0]), float(anfi["center"][1]), float(anfi.get("avg_z", 22.0)) + 0.5)),
            "deck": "upper",
        })
    for finder, pid, lbl, shrt, cat in (
        (lambda b: b.get("name", "").upper() == "12B", "poi_12b", "Cubo 12B", "12B", "cubo"),
        (lambda b: b.get("name", "").upper() == "14B", "poi_14b", "Cubo 14B", "14B", "cubo"),
        (lambda b: "polifunzionale" in (b.get("name") or "").lower(), "poi_poli", "Polifunzionale", "POL", "landmark"),
        (lambda b: b.get("landmark_kind") == "biblioteca", "poi_biblio", "Biblioteca", "BIB", "landmark"),
        (lambda b: b.get("landmark_kind") == "aula_magna", "poi_aula", "Aula Magna", "AM", "landmark"),
        (lambda b: b.get("landmark_kind") == "teatro", "poi_tau", "Teatro TAU", "TAU", "landmark"),
    ):
        item = _find_bldg_poi(finder, pid, lbl, shrt, cat)
        if item:
            pois.append(item)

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
        "grass_zones": grass_zones[:28],
        "tree_instances": tree_instances_gltf,
        "enterable_cubi_count": len(enterable_meta),
        "pois": pois,
        "venues": [
            {
                "id": v["id"],
                "label": v["name"],
                "kind": v["kind"],
                "pos": blender_to_gltf((float(v["x"]), float(v["y"]), float(v["z"]) + 0.5)),
            }
            for v in venues
            if v.get("kind") not in ("platform", "stop_position") and len(v.get("name", "")) >= 3
        ],
        "spawns": {
            "omino": {
                "pos": blender_to_gltf(omino_spawn_b),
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
        "deck_profile": [[v["s"], v["deck_z"], v["ground_z"]] for v in prof],
        "deck_drop": bridge["lower_height_m"],
        "deck_width": bridge["width_m"],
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
        for cid in ("overview", "demacs_scale", "pensiline", "bridge_mid", "cubi_side", "bridge_south"):
            _label, pos, tgt, lens, _mode = cam_specs[cid]
            cam = make_camera(f"Cam_{cid}", pos, tgt, lens)
            bpy.context.scene.camera = cam
            out_name = "south_pensiline" if cid == "pensiline" else cid
            out_png = renders_dir / f"{out_name}.png"
            bpy.context.scene.render.filepath = str(out_png)
            bpy.ops.render.render(write_still=True)
            print(f"[render] {out_png.relative_to(ROOT)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
