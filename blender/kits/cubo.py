"""Procedural UniCal 'Cubo' generator matched to real reference photos:
- Solid matte terracotta-red masonry walls (no dark curtain fins)
- Recessed WHITE-framed multi-pane modular window bays (5-6 vertical casements)
- Crisp thin light-concrete parapet coping along the roofline
- Flat waterproof roof membrane + dark blue-grey solar PV arrays + HVAC units
- Grounded concrete plinth anchored deep into slopes
"""
from __future__ import annotations

import math
import bmesh
import bpy
from mathutils import Matrix, Vector
from kits.materials import apply_box_uv


def _create_prism(bm: bmesh.types.BMesh, footprint: list[tuple[float, float]], z0: float, z1: float, mat_idx: int, cap_top: bool = True, cap_bot: bool = False) -> None:
    bot = [bm.verts.new((x, y, z0)) for x, y in footprint]
    top = [bm.verts.new((x, y, z1)) for x, y in footprint]
    n = len(footprint)
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot[i], bot[j], top[j], top[i]))
        f.material_index = mat_idx
    if cap_top and n >= 3:
        ft = bm.faces.new(top)
        ft.material_index = mat_idx
    if cap_bot and n >= 3:
        fb = bm.faces.new(list(reversed(bot)))
        fb.material_index = mat_idx


def _inset_polygon(pts: list[tuple[float, float]], amount: float) -> list[tuple[float, float]]:
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = []
    for x, y in pts:
        vx, vy = x - cx, y - cy
        d = math.hypot(vx, vy)
        if d < 1e-3:
            out.append((x, y))
        else:
            factor = max(0.25, (d - amount) / d)
            out.append((cx + vx * factor, cy + vy * factor))
    return out


def _add_facade_pier(bm: bmesh.types.BMesh, p: Vector, n_out: Vector, t_dir: Vector, z0: float, z1: float, depth: float, thick: float, mat_idx: int) -> None:
    h = z1 - z0
    if h < 0.2:
        return
    c = Vector((p.x, p.y, (z0 + z1) * 0.5)) + n_out * (depth * 0.5)
    rot = Matrix((
        (t_dir.x, n_out.x, 0.0, c.x),
        (t_dir.y, n_out.y, 0.0, c.y),
        (0.0, 0.0, 1.0, c.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot @ Matrix.Diagonal((thick, depth, h, 1.0)))
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def build_cubi_batch(buildings: list[dict], mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    if not buildings:
        return []

    mat_list = [
        mats["cubo_terracotta"],  # 0 matte brick-red terracotta wall
        mats["cubo_window"],      # 1 crisp white-framed multi-pane window bay
        mats["concrete"],         # 2 parapet coping & concrete trim
        mats["roof_membrane"],    # 3 flat waterproof roof membrane
        mats["solar_panel"],      # 4 dark PV solar arrays on Cubi roofs
        mats["concrete_dark"],    # 5 HVAC penthouse & deep foundation
    ]

    bm = bmesh.new()
    for idx, b in enumerate(buildings):
        fp = [(float(x), float(y)) for x, y in b["footprint"]]
        if len(fp) < 3:
            continue

        base_z = float(b["base_z"]) - 2.5
        top_z = float(b["top_z"])
        total_h = max(10.0, top_z - base_z)
        levels = max(3, int(round(total_h / 3.8)))
        floor_h = total_h / levels

        win_fp = _inset_polygon(fp, 0.24)
        roof_inner_fp = _inset_polygon(fp, 0.55)
        coping_fp = _inset_polygon(fp, -0.14)

        _create_prism(bm, fp, base_z, base_z + 2.4, 5, cap_top=True)
        _create_prism(bm, win_fp, base_z + 2.4, top_z - 0.5, 1, cap_top=True)

        for lvl in range(levels):
            fz0 = base_z + lvl * floor_h
            band_top = fz0 + min(1.38, floor_h * 0.36)
            _create_prism(bm, fp, max(base_z + 2.4, fz0 - 0.25), band_top, 0, cap_top=True, cap_bot=True)

        _create_prism(bm, fp, top_z - 1.25, top_z + 0.55, 0, cap_top=True)

        n = len(fp)
        for i in range(n):
            p0 = Vector((fp[i][0], fp[i][1], 0.0))
            p1 = Vector((fp[(i + 1) % n][0], fp[(i + 1) % n][1], 0.0))
            edge = p1 - p0
            elen = edge.length
            if elen < 2.5:
                continue
            t_dir = edge.normalized()
            n_out = Vector((t_dir.y, -t_dir.x, 0.0)).normalized()

            _add_facade_pier(bm, p0, n_out, t_dir, base_z + 2.4, top_z + 0.55, depth=0.34, thick=1.85, mat_idx=0)
            num_bays = max(1, int(elen // 6.5))
            if num_bays >= 2:
                for k in range(1, num_bays):
                    u = k / num_bays
                    pier_pt = p0.lerp(p1, u)
                    _add_facade_pier(bm, pier_pt, n_out, t_dir, base_z + 2.4, top_z + 0.55, depth=0.30, thick=1.15, mat_idx=0)

        _create_prism(bm, coping_fp, top_z + 0.50, top_z + 0.82, 2, cap_top=True)
        _create_prism(bm, roof_inner_fp, top_z + 0.52, top_z + 0.86, 3, cap_top=True)

        if idx % 10 < 7 and float(b["area_m2"]) > 180.0:
            solar_fp = _inset_polygon(fp, max(2.2, min(4.2, math.sqrt(float(b["area_m2"])) * 0.14)))
            if len(solar_fp) >= 3:
                _create_prism(bm, solar_fp, top_z + 0.90, top_z + 1.25, 4, cap_top=True)

        if idx % 2 == 0 and float(b["area_m2"]) > 240.0:
            hvac_fp = _inset_polygon(fp, max(4.2, min(8.5, math.sqrt(float(b["area_m2"])) * 0.28)))
            if len(hvac_fp) >= 3:
                _create_prism(bm, hvac_fp, top_z + 1.22, top_z + 2.85, 5, cap_top=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Cubi_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("UniCal_Cubi", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.22)
    collection.objects.link(obj)
    return [obj]
