"""Architectural generators for UniCal landmarks and surrounding context buildings."""
from __future__ import annotations

import math
import bmesh
import bpy
from mathutils import Vector
from kits.cubo import _create_prism, _inset_polygon
from kits.materials import apply_box_uv


def build_landmarks_batch(buildings: list[dict], mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    if not buildings:
        return []
    mat_list = [
        mats["stucco_stone"],    # 0 architectural stone/plaster
        mats["concrete"],        # 1 slabs / colonnades / cornices
        mats["glass"],           # 2 curtain glazing
        mats["cubo_cladding"],   # 3 accent panels
        mats["roof_membrane"],   # 4 roof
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
        eave_fp = _inset_polygon(fp, -0.85)
        roof_fp = _inset_polygon(fp, 0.5)

        # Solid recessed glazing & stone base
        _create_prism(bm, inner_fp, base_z, top_z, 2, cap_top=True)
        _create_prism(bm, fp, base_z, base_z + min(floor_h, 3.8), 0, cap_top=True)
        for lvl in range(1, levels):
            fz = base_z + lvl * floor_h
            _create_prism(bm, _inset_polygon(fp, -0.18), fz - 0.22, fz + 0.35, 1, cap_top=True, cap_bot=True)
            _create_prism(bm, fp, fz + 0.35, fz + min(1.05, floor_h * 0.30), 3, cap_top=True, cap_bot=True)

        # Prominent overhanging cornice roof typical of Aula Magna / campus halls
        _create_prism(bm, eave_fp, top_z - 0.65, top_z + 0.55, 1, cap_top=True, cap_bot=True)
        _create_prism(bm, roof_fp, top_z + 0.55, top_z + 0.72, 4, cap_top=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Landmarks_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UniCal_Landmarks", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.14)
    collection.objects.link(obj)
    return [obj]


def build_context_batch(buildings: list[dict], mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    """Batch surrounding residential/Polifunzionale/campus buildings efficiently."""
    if not buildings:
        return []
    mat_list = [
        mats["stucco_warm"],     # 0 warm cream stucco
        mats["stucco_ochre"],    # 1 Calabrian ochre stucco
        mats["stucco_stone"],    # 2 light stone/concrete plaster
        mats["stucco_sand"],     # 3 muted sand stucco
        mats["concrete_dark"],   # 4 foundation plinth
        mats["glass"],           # 5 window ribbon glazing
        mats["terracotta"],      # 6 pitched/hipped roof tiles
        mats["roof_membrane"],   # 7 flat roof membrane
        mats["concrete"],        # 8 cornice / floor bands
    ]
    bm = bmesh.new()
    for idx, b in enumerate(buildings):
        fp = [(float(x), float(y)) for x, y in b["footprint"]]
        if len(fp) < 3:
            continue
        base_z = float(b["base_z"]) - 3.5
        top_z = float(b["top_z"])
        total_h = max(4.5, top_z - base_z)
        wall_mat = idx % 4
        levels = max(1, int(round(total_h / 3.4)))
        floor_h = total_h / levels

        # Foundation anchor plinth
        plinth_z = min(float(b["ground_max"]) + 0.6, top_z - 1.5)
        _create_prism(bm, fp, base_z, plinth_z, 4, cap_top=True)

        # Wall core (stucco) + subtle horizontal window bands for architectural readability
        _create_prism(bm, fp, plinth_z, top_z, wall_mat, cap_top=True)
        if levels >= 2 and float(b["area_m2"]) > 35.0:
            inner_band = _inset_polygon(fp, -0.06)
            for lvl in range(levels):
                wz0 = plinth_z + lvl * floor_h + 1.15
                wz1 = wz0 + min(1.25, floor_h * 0.42)
                if wz1 < top_z - 0.55 and wz0 > plinth_z + 0.2:
                    _create_prism(bm, inner_band, wz0, wz1, 5, cap_top=False, cap_bot=False)

        # Cornice + roof (terracotta hipped look for residential, flat membrane for modern university halls)
        eave_fp = _inset_polygon(fp, -0.25)
        _create_prism(bm, eave_fp, top_z - 0.35, top_z + 0.25, 8, cap_top=True, cap_bot=True)
        is_modern = b.get("building_type") in ("university", "college", "industrial", "commercial", "warehouse") or b.get("roof_shape") == "flat"
        if is_modern or float(b["area_m2"]) > 650:
            # Recessed darker roof membrane inside concrete parapet + subtle rooftop HVAC box on large buildings
            _create_prism(bm, eave_fp, top_z + 0.25, top_z + 0.72, 8, cap_top=True)
            _create_prism(bm, _inset_polygon(fp, 0.55), top_z + 0.26, top_z + 0.76, 7, cap_top=True)
            if float(b["area_m2"]) > 900:
                _create_prism(bm, _inset_polygon(fp, min(14.0, math.sqrt(float(b["area_m2"])) * 0.28)), top_z + 0.72, top_z + 2.35, 4, cap_top=True)
        else:
            # Clean tapered hipped terracotta roof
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
    apply_box_uv(obj, scale=0.14)
    collection.objects.link(obj)
    return [obj]
