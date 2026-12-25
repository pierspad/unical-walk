"""Mediterranean vegetation & authentic UniCal twin-globe street lampposts."""
from __future__ import annotations

import math
import bmesh
import bpy
from mathutils import Matrix, Vector
from kits.materials import apply_box_uv


def _set_verts_mat(verts, mat_idx: int, smooth: bool = False) -> None:
    seen = set()
    for v in verts:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                f.material_index = mat_idx
                if smooth:
                    f.smooth = True


def _add_cyl(bm: bmesh.types.BMesh, base: Vector, r0: float, r1: float, h: float, segs: int, mat_idx: int) -> None:
    mat = Matrix.Translation(base + Vector((0, 0, h * 0.5)))
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=h, matrix=mat)
    _set_verts_mat(res["verts"], mat_idx)


def _add_limb(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, r0: float, r1: float, segs: int, mat_idx: int) -> None:
    vec = p1 - p0
    length = vec.length
    if length < 1e-3:
        return
    mid = (p0 + p1) * 0.5
    z_axis = vec.normalized()
    up_ref = Vector((0, 0, 1)) if abs(z_axis.z) < 0.92 else Vector((1, 0, 0))
    x_axis = up_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, mid.x),
        (x_axis.y, y_axis.y, z_axis.y, mid.y),
        (x_axis.z, y_axis.z, z_axis.z, mid.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=length, matrix=rot)
    _set_verts_mat(res["verts"], mat_idx)


def _add_foliage_blob(bm: bmesh.types.BMesh, center: Vector, rx: float, ry: float, rz: float, seed: float, mat_idx: int, subdiv: int = 2) -> None:
    res = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    verts = res["verts"]
    for v in verts:
        p = v.co
        # Deterministic organic silhouette perturbation (fluffy Mediterranean crowns, not spheres!)
        wobble = (
            1.0
            + 0.17 * math.sin(p.x * 3.7 + seed * 1.3) * math.cos(p.y * 3.1 + seed * 0.7)
            + 0.11 * math.sin(p.z * 5.2 + seed * 2.1)
        )
        v.co = center + Vector((p.x * rx * wobble, p.y * ry * wobble, p.z * rz * (0.94 + 0.10 * wobble)))
    _set_verts_mat(verts, mat_idx, smooth=True)


def _add_ico(bm: bmesh.types.BMesh, center: Vector, sx: float, sy: float, sz: float, subdiv: int, mat_idx: int) -> None:
    mat = Matrix.Translation(center) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0, matrix=mat)
    _set_verts_mat(res["verts"], mat_idx, smooth=True)


def build_trees_batch(trees: list[dict], mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    if not trees:
        return []
    mat_list = [
        mats["bark"],             # 0
        mats["foliage_oak"],      # 1
        mats["foliage_pine"],     # 2
        mats["foliage_cypress"],  # 3
    ]
    bm = bmesh.new()
    for t_idx, t in enumerate(trees):
        p = Vector((float(t["x"]), float(t["y"]), float(t["z"]) - 0.35))
        s = float(t["scale"])
        kind = t.get("kind", "oak")
        seed = (t_idx * 1.618) + (t["x"] * 0.03) + (t["y"] * 0.07)
        yaw = seed % math.tau
        ca, sa = math.cos(yaw), math.sin(yaw)

        if kind == "cypress":
            # Tapered trunk + 5 stacked organically wavy narrow foliage tiers tapering to a point
            _add_cyl(bm, p, 0.24 * s, 0.13 * s, 2.6 * s, 6, 0)
            tiers = [
                (2.6, 1.38, 1.9),
                (4.6, 1.52, 2.2),
                (6.8, 1.32, 2.1),
                (8.9, 0.96, 1.9),
                (10.8, 0.56, 1.5),
            ]
            for tz, rad, hz in tiers:
                ox = math.sin(seed + tz) * 0.12 * s
                oy = math.cos(seed + tz) * 0.12 * s
                _add_foliage_blob(bm, p + Vector((ox, oy, tz * s)), rad * s, rad * s, hz * s, seed + tz, 3, subdiv=1)
        elif kind == "pine":
            # Curved/tapered trunk + 3 diverging upper branches + layered 5-lobe umbrella canopy
            mid_pt = p + Vector((ca * 0.35 * s, sa * 0.35 * s, 4.4 * s))
            top_pt = p + Vector((-sa * 0.25 * s, ca * 0.25 * s, 7.6 * s))
            _add_limb(bm, p, mid_pt, 0.38 * s, 0.26 * s, 6, 0)
            _add_limb(bm, mid_pt, top_pt, 0.26 * s, 0.19 * s, 6, 0)
            for b_i in range(3):
                ang = yaw + b_i * (math.tau / 3.0)
                tip = top_pt + Vector((math.cos(ang) * 2.2 * s, math.sin(ang) * 2.2 * s, 1.3 * s))
                _add_limb(bm, top_pt, tip, 0.14 * s, 0.08 * s, 5, 0)
                _add_foliage_blob(bm, tip + Vector((0, 0, 0.45 * s)), 2.8 * s, 2.6 * s, 1.15 * s, seed + b_i * 2.3, 2, subdiv=1)
            # Flat broad central crown + upper sun cap
            _add_foliage_blob(bm, top_pt + Vector((0, 0, 1.85 * s)), 4.7 * s, 4.4 * s, 1.35 * s, seed + 5.1, 2, subdiv=2)
            _add_foliage_blob(bm, top_pt + Vector((ca * 0.8 * s, sa * 0.8 * s, 2.55 * s)), 3.1 * s, 2.9 * s, 0.95 * s, seed + 7.7, 2, subdiv=1)
        else:
            # Oak: flared trunk + 3 primary limbs + 6 overlapping irregular foliage clusters
            _add_cyl(bm, p, 0.44 * s, 0.28 * s, 1.5 * s, 6, 0)
            fork = p + Vector((ca * 0.18 * s, sa * 0.18 * s, 3.3 * s))
            _add_limb(bm, p + Vector((0, 0, 1.3 * s)), fork, 0.28 * s, 0.21 * s, 6, 0)
            for b_i in range(3):
                ang = yaw + b_i * (math.tau / 3.0) + 0.25
                limb_tip = fork + Vector((math.cos(ang) * 1.9 * s, math.sin(ang) * 1.9 * s, 1.9 * s))
                _add_limb(bm, fork, limb_tip, 0.15 * s, 0.09 * s, 5, 0)
                _add_foliage_blob(bm, limb_tip + Vector((0, 0, 0.6 * s)), 2.35 * s, 2.15 * s, 1.75 * s, seed + b_i * 1.9, 1, subdiv=1)
                _add_foliage_blob(
                    bm,
                    limb_tip + Vector((math.cos(ang + 0.6) * 0.9 * s, math.sin(ang + 0.6) * 0.9 * s, 1.45 * s)),
                    1.65 * s, 1.55 * s, 1.35 * s, seed + b_i * 3.4, 1, subdiv=1,
                )
            _add_foliage_blob(bm, fork + Vector((0, 0, 2.8 * s)), 2.75 * s, 2.6 * s, 2.1 * s, seed + 8.3, 1, subdiv=2)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Trees_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UniCal_Trees", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.25)
    collection.objects.link(obj)
    print(f"[props] Built {len(trees)} baked trees")
    return [obj]


def build_tree_prototypes(mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    """Build 6 lightweight origin-centered tree prototypes (LOD0 detailed + LOD1 smooth volumetric)
    for Draco-compressed Web GLB + Three.js spatial chunked LOD InstancedMesh rendering!"""
    mat_list = [
        mats["bark"],             # 0
        mats["foliage_oak"],      # 1
        mats["foliage_pine"],     # 2
        mats["foliage_cypress"],  # 3
    ]
    objs: list[bpy.types.Object] = []

    def _finish(name: str, bm: bmesh.types.BMesh) -> bpy.types.Object:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(f"{name}_Mesh")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        for m in mat_list:
            obj.data.materials.append(m)
        apply_box_uv(obj, scale=0.25)
        collection.objects.link(obj)
        return obj

    # --- OAK ---
    bm0 = bmesh.new()
    _add_cyl(bm0, Vector((0, 0, -0.25)), 0.42, 0.26, 1.6, 6, 0)
    fork = Vector((0.1, 0.0, 3.2))
    _add_limb(bm0, Vector((0, 0, 1.2)), fork, 0.26, 0.19, 6, 0)
    for b_i in range(3):
        ang = b_i * (math.tau / 3.0) + 0.2
        tip = fork + Vector((math.cos(ang) * 1.85, math.sin(ang) * 1.85, 1.85))
        _add_limb(bm0, fork, tip, 0.14, 0.08, 5, 0)
        _add_foliage_blob(bm0, tip + Vector((0, 0, 0.55)), 2.3, 2.1, 1.7, 1.1 + b_i, 1, subdiv=1)
    _add_foliage_blob(bm0, fork + Vector((0, 0, 2.6)), 2.65, 2.5, 2.0, 4.7, 1, subdiv=1)
    objs.append(_finish("Proto_Tree_Oak_LOD0", bm0))

    bm1 = bmesh.new()
    _add_cyl(bm1, Vector((0, 0, -0.25)), 0.36, 0.20, 3.6, 5, 0)
    _add_foliage_blob(bm1, Vector((0, 0, 5.5)), 3.25, 3.1, 2.55, 2.2, 1, subdiv=1)
    objs.append(_finish("Proto_Tree_Oak_LOD1", bm1))

    # --- PINE ---
    bm0 = bmesh.new()
    mid_pt = Vector((0.25, 0.1, 4.3))
    top_pt = Vector((-0.18, 0.15, 7.6))
    _add_limb(bm0, Vector((0, 0, -0.25)), mid_pt, 0.36, 0.24, 6, 0)
    _add_limb(bm0, mid_pt, top_pt, 0.24, 0.18, 6, 0)
    for b_i in range(3):
        ang = b_i * (math.tau / 3.0)
        tip = top_pt + Vector((math.cos(ang) * 2.15, math.sin(ang) * 2.15, 1.25))
        _add_limb(bm0, top_pt, tip, 0.13, 0.08, 5, 0)
        _add_foliage_blob(bm0, tip + Vector((0, 0, 0.45)), 2.7, 2.5, 1.1, 3.3 + b_i, 2, subdiv=1)
    _add_foliage_blob(bm0, top_pt + Vector((0, 0, 1.85)), 4.6, 4.3, 1.3, 6.2, 2, subdiv=1)
    objs.append(_finish("Proto_Tree_Pine_LOD0", bm0))

    bm1 = bmesh.new()
    _add_cyl(bm1, Vector((0, 0, -0.25)), 0.34, 0.18, 8.2, 5, 0)
    _add_foliage_blob(bm1, Vector((0, 0, 9.2)), 4.7, 4.4, 1.7, 3.7, 2, subdiv=1)
    objs.append(_finish("Proto_Tree_Pine_LOD1", bm1))

    # --- CYPRESS ---
    bm0 = bmesh.new()
    _add_cyl(bm0, Vector((0, 0, -0.25)), 0.22, 0.12, 2.5, 6, 0)
    for tz, rad, hz in ((2.6, 1.35, 1.9), (4.8, 1.48, 2.2), (7.2, 1.25, 2.0), (9.4, 0.85, 1.8)):
        _add_foliage_blob(bm0, Vector((0, 0, tz)), rad, rad, hz, tz, 3, subdiv=1)
    objs.append(_finish("Proto_Tree_Cypress_LOD0", bm0))

    bm1 = bmesh.new()
    _add_cyl(bm1, Vector((0, 0, -0.25)), 0.20, 0.12, 2.4, 5, 0)
    _add_cyl(bm1, Vector((0, 0, 1.8)), 1.45, 0.16, 9.8, 6, 3)
    objs.append(_finish("Proto_Tree_Cypress_LOD1", bm1))

    print(f"[props] Built {len(objs)} LOD tree prototype meshes (LOD0 + LOD1)")
    return objs


def build_streetlights_batch(roads: list[dict], max_lights: int, mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    mat_list = [mats["steel_dark"], mats["lamp_globe"]]
    bm = bmesh.new()
    count = 0
    for r in roads:
        if count >= max_lights:
            break
        if r["kind"] != "road" or r["highway"] not in ("tertiary", "unclassified", "residential", "service"):
            continue
        pts = r["points"]
        half_w = float(r["width"]) * 0.5 + 0.65
        acc = 0.0
        spacing = 26.0
        for i in range(len(pts) - 1):
            if count >= max_lights:
                break
            p0 = Vector(pts[i])
            p1 = Vector(pts[i + 1])
            d = p1 - p0
            seg_len = d.length
            if seg_len < 1.0:
                continue
            acc += seg_len
            if acc < spacing:
                continue
            acc = 0.0
            fwd = Vector((d.x, d.y, 0.0)).normalized()
            side = Vector((fwd.y, -fwd.x, 0.0))
            base = p0 + side * half_w - Vector((0, 0, 0.25))
            _add_cyl(bm, base, 0.09, 0.06, 4.8, 6, 0)
            bar_c = base + Vector((0, 0, 4.78))
            rot = Matrix((
                (side.x, fwd.x, 0.0, bar_c.x),
                (side.y, fwd.y, 0.0, bar_c.y),
                (0.0, 0.0, 1.0, bar_c.z),
                (0.0, 0.0, 0.0, 1.0),
            ))
            res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot @ Matrix.Diagonal((0.95, 0.07, 0.07, 1.0)))
            verts = set(res["verts"])
            for f in bm.faces:
                if all(v in verts for v in f.verts):
                    f.material_index = 0
            for gs in (-0.42, 0.42):
                _add_ico(bm, bar_c + side * gs + Vector((0, 0, 0.24)), 0.22, 0.22, 0.22, 1, 1)
            count += 1

    if count == 0:
        bm.free()
        return []
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Streetlights_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UniCal_Streetlights", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    collection.objects.link(obj)
    return [obj]


def build_benches_batch(benches: list[dict], mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    """Place authentic dark-green wooden benches at real OpenStreetMap amenity=bench nodes."""
    if not benches:
        return []
    mat_list = [mats["wood_bench"], mats["steel_dark"]]
    bm = bmesh.new()

    def _box(center: Vector, sx: float, sy: float, sz: float, mat_idx: int) -> None:
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(center) @ Matrix.Diagonal((sx, sy, sz, 1.0)))
        _set_verts_mat(res["verts"], mat_idx)

    for b in benches:
        p = Vector((float(b["x"]), float(b["y"]), float(b["z"]) + 0.08))
        # Seat slats & backrest
        _box(p + Vector((0.0, 0.0, 0.44)), 1.90, 0.50, 0.07, 0)
        _box(p + Vector((0.0, -0.22, 0.78)), 1.90, 0.07, 0.36, 0)
        # Cast-iron side legs
        for sx in (-0.78, 0.78):
            _box(p + Vector((sx, 0.0, 0.22)), 0.08, 0.44, 0.44, 1)
            _box(p + Vector((sx, -0.22, 0.60)), 0.08, 0.08, 0.40, 1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Benches_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UniCal_Benches", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    collection.objects.link(obj)
    print(f"[props] Built {len(benches)} real OSM benches")
    return [obj]
