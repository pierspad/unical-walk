"""Architectural generators for UniCal landmarks (incl. Polifunzionale red-ribbon style)
and surrounding residential/campus context buildings.
"""
from __future__ import annotations

import math
import bmesh
import bpy
from mathutils import Vector
from kits.south_entrance import _add_cyl, _add_box_between
from kits.cubo import _create_prism, _inset_polygon
from kits.materials import apply_box_uv


def build_landmarks_batch(buildings: list[dict], mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    if not buildings:
        return []
    mat_list = [
        mats["cubo_terracotta"],  # 0
        mats["concrete"],         # 1
        mats["cubo_window"],      # 2
        mats["solar_panel"],      # 3
        mats["roof_membrane"],    # 4
    ]
    bm = bmesh.new()
    for b in buildings:
        fp = [(float(x), float(y)) for x, y in b["footprint"]]
        if len(fp) < 3:
            continue
        base_z = float(b["base_z"]) - 3.0
        top_z = float(b["top_z"])
        total_h = max(8.0, top_z - base_z)
        levels = max(2, int(round(total_h / 4.2)))
        floor_h = total_h / levels

        inner_fp = _inset_polygon(fp, 0.25)
        eave_fp = _inset_polygon(fp, -0.55)
        roof_fp = _inset_polygon(fp, 0.5)

        _create_prism(bm, inner_fp, base_z, top_z, 2, cap_top=True)
        _create_prism(bm, fp, base_z, base_z + min(floor_h * 0.65, 2.8), 0, cap_top=True)
        for lvl in range(1, levels):
            fz = base_z + lvl * floor_h
            _create_prism(bm, fp, fz - 0.35, fz + 0.95, 0, cap_top=True, cap_bot=True)

        _create_prism(bm, eave_fp, top_z - 0.55, top_z + 0.45, 1, cap_top=True, cap_bot=True)
        _create_prism(bm, roof_fp, top_z + 0.45, top_z + 0.68, 4, cap_top=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Landmarks_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UniCal_Landmarks", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.16)
    collection.objects.link(obj)
    return [obj]


def build_context_batch(buildings: list[dict], mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    if not buildings:
        return []
    mat_list = [
        mats["stucco_warm"],      # 0
        mats["stucco_ochre"],     # 1
        mats["stucco_stone"],     # 2
        mats["stucco_sand"],      # 3
        mats["concrete_dark"],    # 4
        mats["glass"],            # 5
        mats["terracotta"],       # 6
        mats["roof_membrane"],    # 7
        mats["concrete"],         # 8
        mats["poli_red_ribbon"],  # 9
    ]
    bm = bmesh.new()
    for idx, b in enumerate(buildings):
        fp = [(float(x), float(y)) for x, y in b["footprint"]]
        if len(fp) < 3:
            continue
        base_z = float(b["base_z"]) - 3.5
        top_z = float(b["top_z"])
        total_h = max(4.5, top_z - base_z)
        levels = max(1, int(round(total_h / 3.4)))
        floor_h = total_h / levels

        is_poli = b.get("building_type") in ("university", "college", "school", "public") or float(b["area_m2"]) > 650
        plinth_z = min(float(b["ground_max"]) + 0.6, top_z - 1.5)
        if b.get("arcade"):
            # Separate the straight open-air colonnade from the covered arc
            # around the back. The two paths meet at both ends.
            a, end = [Vector((*pt, 0)) for pt in (b["arcade"][0], b["arcade"][-1])]
            along = (end-a).normalized()
            across = Vector((-along.y, along.x, 0))
            for ring in b["supports"]:
                _create_prism(bm, ring, base_z, b["soffit"], 8)
            for side in (-1,1):
                # Roof outlines are clipped in the processing stage.
                for roof in b["arcade_roofs"][str(side)]:
                    _create_prism(bm, roof, b["soffit"], top_z, 8, cap_bot=True)
                    _create_prism(bm, roof, top_z, top_z+.3, 7)
            for i in range(1,11):
                center = a.lerp(end, i/11)
                center.z = b["soffit"]+.18
                _add_box_between(bm, center-across*3.5, center+across*3.5, .19,.23,8)
                foot = center+across*2.7
                foot.z = base_z
                _add_cyl(bm,foot,.23,.23,center.z-base_z,10,8)
            continue
        if "supports" in b:
            plinth_z = b["soffit"]
            for ring in b["supports"]:
                _create_prism(bm, ring, base_z, plinth_z, 4)
            _create_prism(bm, fp, plinth_z, plinth_z+.1, 8, cap_bot=True)
        else:
            _create_prism(bm, fp, base_z, plinth_z, 4, cap_top=True)

        if is_poli:
            _create_prism(bm, fp, plinth_z, top_z, 8, cap_top=True)
            win_band = _inset_polygon(fp, -0.06)
            for lvl in range(levels):
                wz0 = plinth_z + lvl * floor_h + 1.05
                wz1 = wz0 + min(1.35, floor_h * 0.44)
                if wz1 < top_z - 0.55 and wz0 > plinth_z + 0.15:
                    _create_prism(bm, win_band, wz0, wz1, 9, cap_top=False, cap_bot=False)
            eave_fp = _inset_polygon(fp, -0.25)
            _create_prism(bm, eave_fp, top_z - 0.35, top_z + 0.55, 8, cap_top=True, cap_bot=True)
            _create_prism(bm, _inset_polygon(fp, 0.55), top_z + 0.35, top_z + 0.60, 7, cap_top=True)
            if float(b["area_m2"]) > 900:
                _create_prism(bm, _inset_polygon(fp, min(14.0, math.sqrt(float(b["area_m2"])) * 0.28)), top_z + 0.58, top_z + 2.1, 4, cap_top=True)
        else:
            wall_mat = idx % 4
            _create_prism(bm, fp, plinth_z, top_z, wall_mat, cap_top=True)
            if levels >= 2 and float(b["area_m2"]) > 35.0:
                inner_band = _inset_polygon(fp, -0.05)
                for lvl in range(levels):
                    wz0 = plinth_z + lvl * floor_h + 1.15
                    wz1 = wz0 + min(1.25, floor_h * 0.42)
                    if wz1 < top_z - 0.55 and wz0 > plinth_z + 0.2:
                        _create_prism(bm, inner_band, wz0, wz1, 5, cap_top=False, cap_bot=False)
            eave_fp = _inset_polygon(fp, -0.25)
            _create_prism(bm, eave_fp, top_z - 0.35, top_z + 0.25, 8, cap_top=True, cap_bot=True)
            if b.get("roof_shape") == "flat":
                _create_prism(bm, _inset_polygon(fp, 0.45), top_z + 0.25, top_z + 0.48, 7, cap_top=True)
            else:
                cx = sum(p[0] for p in eave_fp) / len(eave_fp)
                cy = sum(p[1] for p in eave_fp) / len(eave_fp)
                roof_h = min(3.4, max(1.3, math.sqrt(float(b["area_m2"])) * 0.16))
                ridge_fp = [(cx + (x - cx) * 0.35, cy + (y - cy) * 0.35) for x, y in eave_fp]
                bot_v = [bm.verts.new((x, y, top_z + 0.25)) for x, y in eave_fp]
                top_v = [bm.verts.new((x, y, top_z + 0.25 + roof_h)) for x, y in ridge_fp]
                n = len(eave_fp)
                for i in range(n):
                    j = (i + 1) % n
                    f = bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
                    f.material_index = 6
                ft = bm.faces.new(top_v)
                ft.material_index = 6

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Context_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UniCal_Context", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.16)
    collection.objects.link(obj)
    return [obj]
