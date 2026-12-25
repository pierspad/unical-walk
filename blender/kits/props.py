"""Mediterranean vegetation & authentic UniCal twin-globe street lampposts."""
from __future__ import annotations

import bmesh
import bpy
from mathutils import Matrix, Vector
from kits.materials import apply_box_uv


def _add_cyl(bm: bmesh.types.BMesh, base: Vector, r0: float, r1: float, h: float, segs: int, mat_idx: int) -> None:
    mat = Matrix.Translation(base + Vector((0, 0, h * 0.5)))
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=h, matrix=mat)
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def _add_ico(bm: bmesh.types.BMesh, center: Vector, sx: float, sy: float, sz: float, subdiv: int, mat_idx: int) -> None:
    mat = Matrix.Translation(center) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0, matrix=mat)
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            f.smooth = True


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
    for t in trees:
        p = Vector((float(t["x"]), float(t["y"]), float(t["z"]) - 0.35))
        s = float(t["scale"])
        kind = t.get("kind", "oak")
        if kind == "cypress":
            _add_cyl(bm, p, 0.22 * s, 0.14 * s, 2.2 * s, 6, 0)
            _add_cyl(bm, p + Vector((0, 0, 1.6 * s)), 1.35 * s, 0.12 * s, 10.5 * s, 7, 3)
        elif kind == "pine":
            _add_cyl(bm, p, 0.34 * s, 0.20 * s, 8.2 * s, 6, 0)
            _add_ico(bm, p + Vector((0, 0, 8.6 * s)), 4.6 * s, 4.3 * s, 1.75 * s, 1, 2)
            _add_ico(bm, p + Vector((1.4 * s, 0.8 * s, 9.2 * s)), 2.8 * s, 2.6 * s, 1.25 * s, 1, 2)
        else:
            _add_cyl(bm, p, 0.32 * s, 0.18 * s, 3.6 * s, 6, 0)
            _add_ico(bm, p + Vector((0, 0, 5.4 * s)), 3.2 * s, 3.0 * s, 2.5 * s, 1, 1)
            _add_ico(bm, p + Vector((-1.1 * s, 0.9 * s, 4.8 * s)), 2.0 * s, 1.9 * s, 1.7 * s, 1, 1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Trees_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UniCal_Trees", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.25)
    collection.objects.link(obj)
    return [obj]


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
