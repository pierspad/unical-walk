"""Procedural Ponte Pietro Bucci structural generator (double-level viaduct)."""
from __future__ import annotations

import math
import bmesh
import bpy
from mathutils import Matrix, Vector
from kits.materials import apply_box_uv


def _add_box_between(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, sx: float, sy: float, mat_idx: int) -> None:
    """Add an oriented rectangular beam connecting p0 and p1."""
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


def _add_quad(bm: bmesh.types.BMesh, v0: Vector, v1: Vector, v2: Vector, v3: Vector, mat_idx: int) -> None:
    f = bm.faces.new((bm.verts.new(v0), bm.verts.new(v1), bm.verts.new(v2), bm.verts.new(v3)))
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


def build_ponte_bucci(bridge_data: dict, mats: dict, collection: bpy.types.Collection) -> list[bpy.types.Object]:
    profile = bridge_data["profile"]
    width = float(bridge_data["width_m"])
    half_w = width * 0.5
    lower_drop = float(bridge_data["lower_height_m"])
    axis = Vector((bridge_data["axis"][0], bridge_data["axis"][1], 0.0)).normalized()
    right = Vector((axis.y, -axis.x, 0.0)).normalized()
    up = Vector((0.0, 0.0, 1.0))

    mat_list = [
        mats["paving"],        # 0 upper deck walkway
        mats["asphalt"],       # 1 lower vehicular deck
        mats["concrete"],      # 2 concrete piers & slabs
        mats["steel_dark"],    # 3 steel truss, arches, rail posts
        mats["glass_rail"],    # 4 glass balustrade panels
        mats["curb"],          # 5 edge curbs / central stripe
        mats["luminaire"],     # 6 lamp glow
        mats["wood_bench"],    # 7 benches
    ]

    bm = bmesh.new()
    deck_thick = 0.65
    lower_w = width * 0.86
    half_lw = lower_w * 0.5
    lower_thick = 0.55

    # Build continuous segmented upper & lower decks, trusses, curbs & balustrades
    for i in range(len(profile) - 1):
        p0 = profile[i]
        p1 = profile[i + 1]
        c0 = Vector((p0["x"], p0["y"], p0["deck_z"]))
        c1 = Vector((p1["x"], p1["y"], p1["deck_z"]))
        seg_len = (c1 - c0).length
        mid = (c0 + c1) * 0.5
        fwd3 = (c1 - c0).normalized()

        # Upper pedestrian deck slab
        _add_oriented_box(bm, mid - up * (deck_thick * 0.5), fwd3, right, up, width, seg_len + 0.05, deck_thick, 2)
        # Upper paving surface skin (slightly raised to avoid z-fighting)
        _add_oriented_box(bm, mid + up * 0.03, fwd3, right, up, width - 0.8, seg_len + 0.04, 0.06, 0)
        # Edge stone curbs + subtle dark architectural center runner
        for side in (-1.0, 1.0):
            _add_oriented_box(bm, mid + right * (side * (half_w - 0.25)) + up * 0.16, fwd3, right, up, 0.5, seg_len + 0.04, 0.32, 5)
        _add_oriented_box(bm, mid + up * 0.062, fwd3, right, up, 0.26, seg_len + 0.04, 0.015, 3)

        # Lower vehicular deck slab (only where ground clearance allows comfortably)
        g_min = min(p0["ground_z"], p1["ground_z"])
        if mid.z - lower_drop > g_min + 0.6:
            lm0 = c0 - up * lower_drop
            lm1 = c1 - up * lower_drop
            lmid = (lm0 + lm1) * 0.5
            _add_oriented_box(bm, lmid - up * (lower_thick * 0.5), fwd3, right, up, lower_w, seg_len + 0.05, lower_thick, 2)
            _add_oriented_box(bm, lmid + up * 0.03, fwd3, right, up, lower_w - 0.7, seg_len + 0.04, 0.06, 1)

            # Iconic UniCal diagonal Warren/Pratt steel trusses connecting upper & lower decks
            for side in (-1.0, 1.0):
                u0 = c0 + right * (side * (half_w - 0.35)) - up * (deck_thick * 0.7)
                u1 = c1 + right * (side * (half_w - 0.35)) - up * (deck_thick * 0.7)
                l0 = lm0 + right * (side * (half_lw - 0.15)) - up * 0.05
                l1 = lm1 + right * (side * (half_lw - 0.15)) - up * 0.05
                # Chords & verticals
                _add_box_between(bm, u0, u1, 0.30, 0.34, 3)
                _add_box_between(bm, l0, l1, 0.28, 0.32, 3)
                _add_box_between(bm, u0, l0, 0.26, 0.26, 3)
                # Alternating diagonals for authentic engineering truss rhythm
                if i % 2 == 0:
                    _add_box_between(bm, u0, l1, 0.20, 0.20, 3)
                else:
                    _add_box_between(bm, l0, u1, 0.20, 0.20, 3)

        # Steel & glass balustrades along upper pedestrian deck
        for side in (-1.0, 1.0):
            base_off = right * (side * (half_w - 0.14))
            b0 = c0 + base_off + up * 0.30
            b1 = c1 + base_off + up * 0.30
            t0 = b0 + up * 0.95
            t1 = b1 + up * 0.95
            # Top & mid handrails
            _add_box_between(bm, t0, t1, 0.09, 0.07, 3)
            _add_box_between(bm, b0 + up * 0.10, b1 + up * 0.10, 0.06, 0.06, 3)
            # Posts every segment end
            _add_box_between(bm, b0, t0, 0.08, 0.08, 3)
            # Semi-transparent glass panel
            _add_quad(bm, b0 + up * 0.12, b1 + up * 0.12, t1 - up * 0.06, t0 - up * 0.06, 4)

    # Reinforced concrete twin piers anchored deep into valley slopes (~every 30m)
    pier_spacing = 2
    for i in range(0, len(profile), pier_spacing):
        p = profile[i]
        top_pt = Vector((p["x"], p["y"], p["deck_z"] - lower_drop - lower_thick))
        ground_z = p["ground_z"]
        pier_top_z = top_pt.z
        pier_bot_z = ground_z - 4.0  # anchor deep below slope
        if pier_top_z - pier_bot_z < 1.2:
            continue
        height = pier_top_z - pier_bot_z
        cap_center = Vector((p["x"], p["y"], pier_top_z + 0.25))
        # Pier cross-beam cap
        _add_oriented_box(bm, cap_center, axis, right, up, width * 0.92, 1.65, 0.95, 2)
        # Twin columns per pier bent
        for side in (-1.0, 1.0):
            col_xy = Vector((p["x"], p["y"], 0.0)) + right * (side * (width * 0.34))
            col_center = Vector((col_xy.x, col_xy.y, (pier_top_z + pier_bot_z) * 0.5))
            _add_oriented_box(bm, col_center, axis, right, up, 1.15, 1.35, height, 2)
            # Plinth collar near ground
            _add_oriented_box(bm, Vector((col_xy.x, col_xy.y, ground_z + 0.4)), axis, right, up, 1.55, 1.75, 2.2, 2)
        # Horizontal tie-beam on tall piers (> 8m)
        if height > 8.0:
            tie_z = (pier_top_z + ground_z) * 0.5
            _add_oriented_box(bm, Vector((p["x"], p["y"], tie_z)), axis, right, up, width * 0.72, 0.85, 0.75, 2)

    # Overhead architectural portal frames / light masts & benches (iconic rhythm)
    for i in range(1, len(profile) - 1, 3):
        p = profile[i]
        c = Vector((p["x"], p["y"], p["deck_z"]))
        portal_h = 5.4
        l_base = c - right * (half_w - 0.15)
        r_base = c + right * (half_w - 0.15)
        l_top = l_base + up * portal_h
        r_top = r_base + up * portal_h
        _add_box_between(bm, l_base, l_top, 0.24, 0.30, 3)
        _add_box_between(bm, r_base, r_top, 0.24, 0.30, 3)
        _add_box_between(bm, l_top, r_top, 0.24, 0.34, 3)
        # Sleek twin hanging luminaires under portal
        for side in (-0.32, 0.32):
            lamp_pos = c + right * (side * width) + up * (portal_h - 0.22)
            _add_oriented_box(bm, lamp_pos, axis, right, up, 0.9, 0.26, 0.09, 6)

    # Pedestrian benches along alternating sides of upper deck
    for i in range(2, len(profile) - 2, 2):
        p = profile[i]
        side = 1.0 if (i // 2) % 2 == 0 else -1.0
        bc = Vector((p["x"], p["y"], p["deck_z"] + 0.06)) + right * (side * (half_w - 1.55))
        _add_oriented_box(bm, bc + up * 0.44, axis, right, up, 0.56, 2.4, 0.08, 7)
        _add_oriented_box(bm, bc + up * 0.22 - axis * 0.95, axis, right, up, 0.48, 0.14, 0.44, 3)
        _add_oriented_box(bm, bc + up * 0.22 + axis * 0.95, axis, right, up, 0.48, 0.14, 0.44, 3)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Ponte_Pietro_Bucci_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Ponte_Pietro_Bucci", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.18)
    collection.objects.link(obj)
    return [obj]
