"""Procedural Ponte Pietro Bucci generator matched to real UniCal photos:
- NO invented black overhead steel portals
- Alternating light concrete & metallic-grate pedestrian deck sections
- Low brick-red terracotta parapet walls + light steel safety handrail
- Slender silver multi-globe / floodlight masts along deck sides
- Iconic international flagpoles lining both South & North approaches
- Lower vehicular/service deck, diagonal steel trusses & deep concrete piers
"""
from __future__ import annotations

import bmesh
import bpy
import math
from mathutils import Matrix, Vector
from kits.materials import apply_box_uv


def _add_box_between(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, sx: float, sy: float, mat_idx: int) -> None:
    vec = p1 - p0
    length = vec.length
    if length < 1e-4:
        return
    mid = (p0 + p1) * 0.5
    z_axis = vec.normalized()
    up_ref = Vector((0, 0, 1)) if abs(z_axis.z) < 0.95 else Vector((1, 0, 0))
    x_axis = up_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, mid.x),
        (x_axis.y, y_axis.y, z_axis.y, mid.y),
        (x_axis.z, y_axis.z, z_axis.z, mid.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot @ Matrix.Diagonal((sx, sy, length, 1.0)))
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def _add_oriented_box(bm: bmesh.types.BMesh, center: Vector, fwd: Vector, right: Vector, up: Vector, w: float, l: float, h: float, mat_idx: int) -> None:
    rot = Matrix((
        (right.x, fwd.x, up.x, center.x),
        (right.y, fwd.y, up.y, center.y),
        (right.z, fwd.z, up.z, center.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot @ Matrix.Diagonal((w, l, h, 1.0)))
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def _add_cyl(bm: bmesh.types.BMesh, base: Vector, r0: float, r1: float, h: float, segs: int, mat_idx: int) -> None:
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r0,
        radius2=r1,
        depth=h,
        matrix=Matrix.Translation(base + Vector((0, 0, h * 0.5))),
    )
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx


def build_ponte_bucci(bridge_data: dict, mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    profile = bridge_data["profile"]
    width = float(bridge_data["width_m"])
    half_w = width * 0.5
    lower_drop = float(bridge_data["lower_height_m"])
    axis = Vector((bridge_data["axis"][0], bridge_data["axis"][1], 0.0)).normalized()
    right = Vector((axis.y, -axis.x, 0.0)).normalized()
    up = Vector((0.0, 0.0, 1.0))

    mat_list = [
        mats["paving"],           # 0 concrete deck paving
        mats["bridge_grate"],     # 1 metallic pedestrian grate spans
        mats["asphalt"],          # 2 lower vehicular deck
        mats["concrete"],         # 3 concrete piers & structural slab
        mats["cubo_terracotta"],  # 4 low brick-red masonry walls / approach parapets
        mats["steel_silver"],     # 5 galvanized guardrail W-beam & multi-lamp masts
        mats["steel_dark"],       # 6 dark steel posts, top rail & lower trusses
        mats["lamp_globe"],       # 7 floodlight / walkway LED fixtures
        mats["wood_bench"],       # 8 dark green campus benches
        mats["flag_red"],         # 9
        mats["flag_blue"],        # 10
        mats["flag_green"],       # 11
        mats["flag_gold"],        # 12
        mats["parapet_mesh"],     # 13 real white grid-mesh parapet infill!
        mats["skybridge_glass"],  # 14 real glazed steel curtain-wall skybridges!
        mats["sidewalk_pink"],    # 15 pink/terracotta sidewalks beside asphalt
    ]

    bm = bmesh.new()
    deck_thick = 0.65
    lower_w = width * 0.86
    half_lw = lower_w * 0.5
    lower_thick = 0.55

    for i in range(len(profile) - 1):
        p0 = profile[i]
        p1 = profile[i + 1]
        c0 = Vector((p0["x"], p0["y"], p0["deck_z"]))
        c1 = Vector((p1["x"], p1["y"], p1["deck_z"]))
        seg_len = (c1 - c0).length
        mid = (c0 + c1) * 0.5
        fwd3 = (c1 - c0).normalized()

        _add_oriented_box(bm, mid - up * (deck_thick * 0.5), fwd3, right, up, width, seg_len + 0.05, deck_thick, 3)

        # Authentic Ponte Pietro Bucci deck: alternating concrete+pink-sidewalks & galvanized steel grating
        is_grate = (i % 5 in (2, 3))
        if is_grate:
            _add_oriented_box(bm, mid + up * 0.03, fwd3, right, up, width - 0.9, seg_len + 0.04, 0.06, 1)
        else:
            _add_oriented_box(bm, mid + up * 0.03, fwd3, right, up, width - 3.0, seg_len + 0.04, 0.06, 0)
            for side in (-1.0, 1.0):
                _add_oriented_box(bm, mid + right * (side * (half_w - 0.95)) + up * 0.045, fwd3, right, up, 1.35, seg_len + 0.04, 0.09, 15)

        # REAL Mapillary railing system (mly_625806582802185.jpg):
        # white grid-mesh panels, dark steel posts + top cap rail, inner silver W-beam guardrail, low LED strip lamps!
        for side in (-1.0, 1.0):
            edge_off = right * (side * (half_w - 0.22))
            # White grid-mesh parapet panel
            _add_oriented_box(bm, mid + edge_off + up * 0.54, fwd3, right, up, 0.14, seg_len + 0.04, 0.92, 13)
            # Dark steel top cap rail & vertical posts
            _add_box_between(bm, c0 + edge_off + up * 1.04, c1 + edge_off + up * 1.04, 0.14, 0.10, 6)
            _add_box_between(bm, c0 + edge_off, c0 + edge_off + up * 1.08, 0.12, 0.12, 6)
            # Inner galvanized highway W-beam guardrail (exact Mapillary detail!)
            w_off = right * (side * (half_w - 0.42))
            _add_oriented_box(bm, mid + w_off + up * 0.44, fwd3, right, up, 0.12, seg_len + 0.04, 0.28, 5)
            # Mounted low walkway LED fixture every segment midpoint
            if i % 2 == 0:
                l_off = right * (side * (half_w - 0.34))
                _add_oriented_box(bm, mid + l_off + up * 0.80, fwd3, right, up, 0.14, 0.58, 0.12, 7)

        g_min = min(p0["ground_z"], p1["ground_z"])
        if mid.z - lower_drop > g_min - 0.25:
            lm0 = c0 - up * lower_drop
            lm1 = c1 - up * lower_drop
            lmid = (lm0 + lm1) * 0.5
            _add_oriented_box(bm, lmid - up * (lower_thick * 0.5), fwd3, right, up, lower_w, seg_len + 0.05, lower_thick, 3)
            _add_oriented_box(bm, lmid + up * 0.03, fwd3, right, up, lower_w - 0.7, seg_len + 0.04, 0.06, 2)

            for side in (-1.0, 1.0):
                u0 = c0 + right * (side * (half_w - 0.38)) - up * (deck_thick * 0.7)
                u1 = c1 + right * (side * (half_w - 0.38)) - up * (deck_thick * 0.7)
                l0 = lm0 + right * (side * (half_lw - 0.16)) - up * 0.05
                l1 = lm1 + right * (side * (half_lw - 0.16)) - up * 0.05
                _add_box_between(bm, u0, u1, 0.28, 0.32, 6)
                _add_box_between(bm, l0, l1, 0.26, 0.30, 6)
                _add_box_between(bm, u0, l0, 0.24, 0.24, 6)
                if i % 2 == 0:
                    _add_box_between(bm, u0, l1, 0.18, 0.18, 6)
                else:
                    _add_box_between(bm, l0, u1, 0.18, 0.18, 6)

    for i in range(0, len(profile), 2):
        p = profile[i]
        pier_top_z = p["deck_z"] - lower_drop - lower_thick
        ground_z = p["ground_z"]
        pier_bot_z = ground_z - 4.5
        if pier_top_z - pier_bot_z < 1.2:
            continue
        height = pier_top_z - pier_bot_z
        _add_oriented_box(bm, Vector((p["x"], p["y"], pier_top_z + 0.25)), axis, right, up, width * 0.92, 1.65, 0.95, 3)
        for side in (-1.0, 1.0):
            col_xy = Vector((p["x"], p["y"], 0.0)) + right * (side * (width * 0.34))
            _add_oriented_box(bm, Vector((col_xy.x, col_xy.y, (pier_top_z + pier_bot_z) * 0.5)), axis, right, up, 1.15, 1.35, height, 3)
            _add_oriented_box(bm, Vector((col_xy.x, col_xy.y, ground_z + 0.4)), axis, right, up, 1.55, 1.75, 2.2, 3)
        if height > 8.0:
            _add_oriented_box(bm, Vector((p["x"], p["y"], (pier_top_z + ground_z) * 0.5)), axis, right, up, width * 0.72, 0.85, 0.75, 3)

    for i in range(2, len(profile) - 2, 3):
        p = profile[i]
        side = 1.0 if (i // 3) % 2 == 0 else -1.0
        base = Vector((p["x"], p["y"], p["deck_z"] + 0.04)) + right * (side * (half_w - 0.55))
        _add_cyl(bm, base, 0.11, 0.07, 7.6, 8, 5)
        for tier_z in (6.1, 7.0):
            for lside in (-0.38, 0.38):
                arm = base + Vector((0, 0, tier_z)) + right * lside
                _add_box_between(bm, base + Vector((0, 0, tier_z)), arm, 0.05, 0.05, 5)
                _add_oriented_box(bm, arm, axis, right, up, 0.24, 0.24, 0.20, 7)

    for i in range(3, len(profile) - 3, 2):
        p = profile[i]
        side = -1.0 if (i // 2) % 2 == 0 else 1.0
        bc = Vector((p["x"], p["y"], p["deck_z"] + 0.06)) + right * (side * (half_w - 1.55))
        _add_oriented_box(bm, bc + up * 0.44, axis, right, up, 0.54, 2.3, 0.08, 8)
        _add_oriented_box(bm, bc + up * 0.22 - axis * 0.9, axis, right, up, 0.46, 0.14, 0.44, 6)
        _add_oriented_box(bm, bc + up * 0.22 + axis * 0.9, axis, right, up, 0.46, 0.14, 0.44, 6)

    flag_indices = list(range(0, min(6, len(profile)))) + list(range(max(0, len(profile) - 6), len(profile)))
    for k, i in enumerate(sorted(set(flag_indices))):
        p = profile[i]
        for s_idx, side in enumerate((-1.0, 1.0)):
            base = Vector((p["x"], p["y"], p["deck_z"] + 0.04)) + right * (side * (half_w + 0.35))
            _add_cyl(bm, base, 0.06, 0.035, 6.4, 6, 5)
            fmat = 9 + ((k + s_idx) % 4)
            fcenter = base + up * 5.65 + right * (side * 0.68)
            _add_oriented_box(bm, fcenter, axis, right, up, 1.25, 0.05, 0.82, fmat)

    # Continuous approach ramps at South & North ends grounded into hillside terrain!
    for end_idx, end_dir in ((0, -axis), (len(profile) - 1, axis)):
        ep = profile[end_idx]
        deck_end = Vector((ep["x"], ep["y"], ep["deck_z"]))
        ground_end = Vector((ep["x"], ep["y"], ep["ground_z"])) + end_dir * 34.0
        # Build sloped concrete & paving ramp connecting Ponte Bucci flush onto ground plaza
        steps = 4
        for s_i in range(steps):
            u0 = s_i / steps
            u1 = (s_i + 1) / steps
            p0r = deck_end.lerp(ground_end, u0)
            p1r = deck_end.lerp(ground_end, u1)
            midr = (p0r + p1r) * 0.5
            seg_l = (p1r - p0r).length
            fwd_r = (p1r - p0r).normalized()
            _add_oriented_box(bm, midr - up * 0.35, fwd_r, right, up, width * (1.0 + u0 * 0.35), seg_l + 0.1, 0.70, 3)
            _add_oriented_box(bm, midr + up * 0.03, fwd_r, right, up, width * (1.0 + u0 * 0.35) - 0.8, seg_l + 0.08, 0.06, 0)
            # Approach terracotta parapet taper
            for side in (-1.0, 1.0):
                off = right * (side * (width * (1.0 + u0 * 0.35) * 0.5 - 0.22))
                _add_oriented_box(bm, midr + off + up * 0.36, fwd_r, right, up, 0.44, seg_l + 0.1, 0.72, 4)

    # ICONIC glazed steel curtain-wall skybridges spanning between opposing Cubi (mly_625806582802185.jpg!)
    # Positioned ~6.4 m above pedestrian deck so Omino walks cleanly underneath!
    for i in range(8, len(profile) - 8, 12):
        p = profile[i]
        sc = Vector((p["x"], p["y"], p["deck_z"] + 6.4))
        span_w = width + 18.0
        # Glazed main body
        _add_oriented_box(bm, sc, axis, right, up, span_w, 8.2, 3.8, 14)
        # Dark steel lower fascia girder & white soffit underside
        _add_oriented_box(bm, sc - up * 2.05, axis, right, up, span_w + 0.4, 8.5, 0.62, 6)
        _add_oriented_box(bm, sc - up * 2.38, axis, right, up, span_w + 0.2, 8.3, 0.14, 3)
        # Top dark steel roof trim
        _add_oriented_box(bm, sc + up * 2.02, axis, right, up, span_w + 0.4, 8.4, 0.32, 6)
        # Crisp white corner stair/elevator abutment core on alternating side
        a_side = 1.0 if (i // 12) % 2 == 0 else -1.0
        abut_c = Vector((p["x"], p["y"], p["deck_z"] + 4.4)) + right * (a_side * (half_w + 3.2))
        _add_oriented_box(bm, abut_c, axis, right, up, 5.2, 7.6, 8.8, 3)

    # Real Anfiteatro UniCal (open-air semicircular stage + green bench terraces from photos 12 & 13)
    anfi = bridge_data.get("anfiteatro")
    if anfi and anfi.get("footprint"):
        acx, acy = float(anfi["center"][0]), float(anfi["center"][1])
        az = float(anfi["avg_z"])
        stage_c = Vector((acx, acy, az + 0.35))
        _add_cyl(bm, Vector((acx, acy, az - 0.4)), 8.5, 8.5, 0.9, 20, 0)
        # Raw concrete back stage curved wall
        for k in range(5):
            ang = math.radians(-50 + k * 25)
            wp = stage_c + right * (math.sin(ang) * 9.0) + axis * (math.cos(ang) * 9.0)
            _add_oriented_box(bm, wp + up * 2.1, axis, right, up, 4.4, 0.65, 4.2, 3)
        # Stepped green bench arcs radiating outward
        for row in range(6):
            rad = 11.5 + row * 2.3
            rz = az + 0.4 + row * 0.55
            for k in range(-3, 4):
                ang = math.radians(k * 18)
                bp = Vector((acx, acy, rz)) + right * (math.sin(ang) * rad) - axis * (math.cos(ang) * rad)
                _add_oriented_box(bm, bp, axis, right, up, 3.0, 0.65, 0.48, 8)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Ponte_Pietro_Bucci_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Ponte_Pietro_Bucci", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.20)
    collection.objects.link(obj)
    return [obj]
