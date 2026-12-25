"""Dedicated procedural generator for UniCal's iconic South Entrance & Pensiline bus terminal.

Built directly from real OpenStreetMap coordinates in data/processed/bridge.json['south_entrance']
and cross-checked against Google Earth & campus reference photography:
- Circular paved South Entrance plaza (Piazza Ingresso Sud) flush with Ponte Pietro Bucci s=0
- Pink/terracotta border curb, perimeter safety railings & central green island with monument stele
- Two pedestrian approaches from the terminal
- Le Pensiline (Rende, Cosenza Università): 3 parallel raised boarding islands with iconic blue-fascia
  steel canopies, glass windbreak panels, green waiting benches, LED light bars, bay totems & asphalt apron
- Consorzio Autolinee ticket kiosk & connecting stepped walkway up to the South Plaza
- Sw lawn 'UNICAL' clipped boxwood hedge block letters + minimalist campus monolith sculptures
"""
from __future__ import annotations

import math
import bmesh
import bpy
from mathutils import Matrix, Vector
from kits.materials import apply_box_uv


def _sample_terrain(terrain: dict, x: float, y: float) -> float:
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


def _add_oriented_box(
    bm: bmesh.types.BMesh,
    center: Vector,
    fwd: Vector,
    right: Vector,
    up: Vector,
    w: float,
    l: float,
    h: float,
    mat_idx: int,
) -> None:
    rot = Matrix((
        (right.x, fwd.x, up.x, center.x),
        (right.y, fwd.y, up.y, center.y),
        (right.z, fwd.z, up.z, center.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot @ Matrix.Diagonal((w, l, h, 1.0)))
    verts = set(res["verts"])
    for f in {face for vert in verts for face in vert.link_faces}:
        f.material_index = mat_idx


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
    for f in {face for vert in verts for face in vert.link_faces}:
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
    for f in {face for vert in verts for face in vert.link_faces}:
        f.material_index = mat_idx


def _add_polygon_slab(
    bm: bmesh.types.BMesh,
    poly: list[tuple[float, float]],
    z_bot: float,
    z_top: float,
    mat_top: int,
    mat_side: int,
) -> None:
    if len(poly) < 3:
        return
    bot = [bm.verts.new((x, y, z_bot)) for x, y in poly]
    top = [bm.verts.new((x, y, z_top)) for x, y in poly]
    n = len(poly)
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot[i], bot[j], top[j], top[i]))
        f.material_index = mat_side
    ft = bm.faces.new(top)
    ft.material_index = mat_top


# Clean stroke definitions for 3D hedge letters in normalized [0..1] x [0..1] box
_LETTER_STROKES = {
    "U": [((0.1, 1.0), (0.1, 0.12)), ((0.1, 0.12), (0.9, 0.12)), ((0.9, 0.12), (0.9, 1.0))],
    "N": [((0.1, 0.0), (0.1, 1.0)), ((0.1, 1.0), (0.9, 0.0)), ((0.9, 0.0), (0.9, 1.0))],
    "I": [((0.5, 0.0), (0.5, 1.0)), ((0.2, 0.0), (0.8, 0.0)), ((0.2, 1.0), (0.8, 1.0))],
    "C": [((0.9, 0.9), (0.2, 0.9)), ((0.2, 0.9), (0.12, 0.5)), ((0.12, 0.5), (0.2, 0.1)), ((0.2, 0.1), (0.9, 0.1))],
    "A": [((0.05, 0.0), (0.5, 1.0)), ((0.5, 1.0), (0.95, 0.0)), ((0.22, 0.40), (0.78, 0.40))],
    "L": [((0.15, 1.0), (0.15, 0.08)), ((0.15, 0.08), (0.90, 0.08))],
}


def build_south_entrance(
    bridge_data: dict,
    terrain: dict,
    mats: dict,
    collection: bpy.types.Collection,
    wall_out: list | None = None,
) -> list[bpy.types.Object]:
    def _add_wall(p0: Vector, p1: Vector, z0: float, z1: float, pad: float = 0.10) -> None:
        if wall_out is None:
            return
        wall_out.append([
            round(float(p0.x), 2), round(float(p0.y), 2),
            round(float(p1.x), 2), round(float(p1.y), 2),
            round(float(z0), 2), round(float(z1), 2),
            round(float(pad), 2),
        ])
    se = bridge_data.get("south_entrance") or {}
    profile = bridge_data["profile"]
    if not profile:
        return []

    axis = Vector((bridge_data["axis"][0], bridge_data["axis"][1], 0.0)).normalized()
    right = Vector((axis.y, -axis.x, 0.0)).normalized()
    up = Vector((0.0, 0.0, 1.0))

    mat_list = [
        mats["paving"],           # 0 concrete paving deck
        mats["sidewalk_pink"],    # 1 pink/terracotta border curb & sidewalks
        mats["concrete"],         # 2 structural concrete & curbs
        mats["asphalt"],          # 3 bus terminal asphalt apron
        mats["pensilina_blue"],   # 4 iconic UniCal blue shelter fascia
        mats["steel_silver"],     # 5 silver columns, flagpoles, railings
        mats["steel_dark"],       # 6 dark kiosk frames & bench legs
        mats["glass_shelter"],    # 7 shelter glass windbreak panels
        mats["lamp_globe"],       # 8 overhead LED bars
        mats["wood_bench"],       # 9 green waiting benches
        mats["grass_park"],       # 10 central island turf
        mats["hedge_dark"],       # 11 clipped boxwood UNICAL letters
        mats["marking_white"],    # 12 white lane/crosswalk markings
        mats["flag_blue"],        # 13 EU / flag
        mats["flag_green"],       # 14 IT / flag
        mats["cubo_terracotta"],  # 15 IT / flag
        mats["flag_gold"],        # 16
        mats["bridge_grate"],     # 17 stair treads
    ]

    bm = bmesh.new()

    # =========================================================================
    # 1. CIRCULAR SOUTH PLAZA (Piazza Ingresso Sud) — flush with bridge s=0
    # =========================================================================
    p0 = profile[0]
    bridge_s0 = Vector((p0["x"], p0["y"], p0["deck_z"]))
    # Flared forecourt, estimated from the overhead view. Keep the two
    # pedestrian openings clear and meet the entire width of the deck at s=0.
    plaza_top_z = bridge_s0.z
    pcx, pcy = (se.get("plaza") or {}).get("center", (bridge_s0.x, bridge_s0.y-11))
    half = bridge_data["width_m"]/2
    edge = [(half, 0), (half+1, -2), (11.8, -8), (13.5, -11),
            (13.5, -22), (12, -25), (7.5, -30)]
    def outline(extra):
        ring = [(u+extra, s) for u, s in edge]
        return [(q.x, q.y) for u, s in ring + [(-u,s) for u,s in reversed(ring)]
                for q in [bridge_s0 + right*u + axis*s]]
    for extra, dz, mat in [(1.35, 0, 1), (0, .04, 0)]:
        _add_polygon_slab(bm, outline(extra)[::-1], plaza_top_z-2, plaza_top_z+dz, mat, 2)

    def approach(points, width):
        for a, b in zip(points, points[1:]):
            fwd = (b-a).normalized()
            across = Vector((fwd.y, -fwd.x, 0)).normalized()
            _add_oriented_box(bm, (a+b)/2-up*.09, fwd, across, up, width, (b-a).length+.28, .18, 1)
            # Continue the approach sides down into the sloped terrain.
            corners = [p + across*side*width/2 for p in (a,b) for side in (-1,1)]
            bottom = min(_sample_terrain(terrain,p.x,p.y) for p in corners) - .45
            depth = max(.38, max(a.z,b.z)-bottom)
            _add_oriented_box(bm, (a+b)/2-up*(.16+depth/2), fwd, across, up,
                              width-.04, (b-a).length+.24, depth, 2)
    # Central green island with stone monument stele ("Ponte Pietro Bucci")
    island_info = se.get("island")
    if island_info:
        icx, icy = float(island_info["center"][0]), float(island_info["center"][1])
        isl_poly = [(float(x), float(y)) for x, y in island_info["polygon"]]
    else:
        icx, icy = pcx, pcy
        isl_poly = [(icx + math.cos(a) * 4.4, icy + math.sin(a) * 4.4) for a in [i * math.tau / 16 for i in range(16)]]
    _add_polygon_slab(bm, isl_poly, plaza_top_z - 0.1, plaza_top_z + 0.24, mat_top=10, mat_side=2)

    # Stone monument stele at center of island
    stele_c = Vector((icx, icy, plaza_top_z + 0.24))
    _add_oriented_box(bm, stele_c + up * 0.14, axis, right, up, 2.8, 1.1, 0.28, 2)
    _add_oriented_box(bm, stele_c + up * 1.12, axis, right, up, 2.15, 0.42, 1.72, 2)
    # Dark plaque recess facing South
    _add_oriented_box(bm, stele_c + up * 1.18 - axis * 0.22, axis, right, up, 1.65, 0.05, 0.92, 6)
    _add_wall(stele_c - right * 1.1, stele_c + right * 1.1, plaza_top_z - 0.5, plaza_top_z + 2.4, pad=0.22)

    # =========================================================================
    # 2. LE PENSILINE — Unical Bus Terminal (exact OSM coords W120516827 & lanes)
    # =========================================================================
    pens_info = se.get("pensilina_platform")
    if pens_info:
        mid_cx, mid_cy = float(pens_info["center"][0]), float(pens_info["center"][1])
        # Compute real bus-bay axis from W120516827 long edges (~16° east of north)
        p_pts = pens_info["polygon"]
        best_vec = Vector((0.28, 0.96, 0.0)).normalized()
        best_len = 0.0
        for i in range(len(p_pts)):
            a = Vector((p_pts[i][0], p_pts[i][1], 0.0))
            b = Vector((p_pts[(i + 1) % len(p_pts)][0], p_pts[(i + 1) % len(p_pts)][1], 0.0))
            d = b - a
            if d.length > best_len:
                best_len = d.length
                best_vec = d.normalized()
        if best_vec.y < 0:
            best_vec = -best_vec
        b_fwd = best_vec
    else:
        mid_cx, mid_cy = 117.7, -695.6
        b_fwd = Vector((0.27, 0.963, 0.0)).normalized()

    b_right = Vector((b_fwd.y, -b_fwd.x, 0.0)).normalized()
    # Raised asphalt terrace below the plaza.
    apron_w = 27.0
    apron_l = 37.0
    apron_samples = [
        _sample_terrain(terrain, mid_cx + b_right.x * ox + b_fwd.x * oy, mid_cy + b_right.y * ox + b_fwd.y * oy)
        for ox in (-13.5, 0.0, 13.5)
        for oy in (-18.5, 0.0, 18.5)
    ]
    term_z = plaza_top_z - 1.10
    apron_min_g = min(apron_samples)
    apron_bot = apron_min_g - 2.4
    _add_oriented_box(
        bm,
        Vector((mid_cx, mid_cy, (term_z + apron_bot) * 0.5)),
        b_fwd, b_right, up,
        apron_w, apron_l, term_z - apron_bot,
        3,
    )

    # White asphalt lane markings & pedestrian crosswalk zebra stripes at north end of bays
    for lane_off in (-12.4, -4.25, 4.25, 12.4):
        lc = Vector((mid_cx, mid_cy, term_z + 0.02)) + b_right * lane_off
        _add_oriented_box(bm, lc, b_fwd, b_right, up, 0.16, 26.0, 0.03, 12)
    for z_idx in range(-7, 8):
        zc = Vector((mid_cx, mid_cy, term_z + 0.025)) + b_fwd * 14.5 + b_right * (z_idx * 1.45)
        _add_oriented_box(bm, zc, b_fwd, b_right, up, 0.68, 2.8, 0.03, 12)

    # 3 Parallel Iconic UniCal Pensiline Boarding Islands & Blue-Fascia Canopies!
    island_offsets = [-9.0, -0.8, 7.4]  # West, Middle (W120516827), East (clear of ticket kiosk!)
    plat_w = 3.1
    plat_l = 22.0
    plat_h = 0.24
    canopy_clear_h = 3.35
    canopy_w = 3.85
    canopy_l = 20.8

    for bay_idx, off in enumerate(island_offsets):
        ic = Vector((mid_cx, mid_cy, term_z)) + b_right * off - b_fwd * 2.8
        plat_top = term_z + plat_h

        # Raised boarding island base & paving surface
        _add_oriented_box(bm, ic + up * (plat_h * 0.5), b_fwd, b_right, up, plat_w, plat_l, plat_h, 2)
        _add_oriented_box(bm, ic + up * (plat_h + 0.015), b_fwd, b_right, up, plat_w - 0.34, plat_l - 0.34, 0.03, 0)
        # Pink/terracotta curb tactile border along both boarding edges
        for side in (-1.0, 1.0):
            _add_oriented_box(bm, ic + b_right * (side * (plat_w * 0.5 - 0.12)) + up * (plat_h + 0.018), b_fwd, b_right, up, 0.24, plat_l - 0.1, 0.035, 1)

        # Paired silver steel structural columns supporting canopy (every 4.6 m)
        col_ys = [-9.2, -4.6, 0.0, 4.6, 9.2]
        for cy_off in col_ys:
            for side in (-0.88, 0.88):
                cb = ic + b_fwd * cy_off + b_right * side + up * plat_h
                _add_cyl(bm, cb, 0.11, 0.095, canopy_clear_h, 8, 5)
            # Transverse steel roof beam between pair
            beam_c = ic + b_fwd * cy_off + up * (plat_h + canopy_clear_h - 0.08)
            _add_oriented_box(bm, beam_c, b_fwd, b_right, up, canopy_w - 0.4, 0.18, 0.20, 5)

        # Glass windbreak screens between inner column bays
        for k in range(len(col_ys) - 1):
            y_mid = 0.5 * (col_ys[k] + col_ys[k + 1])
            seg_len = col_ys[k + 1] - col_ys[k] - 0.45
            # Alternating shelter windbreaks along center axis so passengers enter freely from both sides
            gc = ic + b_fwd * y_mid + up * (plat_h + 1.25)
            _add_oriented_box(bm, gc, b_fwd, b_right, up, 0.08, seg_len, 2.05, 7)
            _add_oriented_box(bm, gc + up * 1.04, b_fwd, b_right, up, 0.12, seg_len + 0.08, 0.08, 5)
            _add_oriented_box(bm, gc - up * 1.04, b_fwd, b_right, up, 0.12, seg_len + 0.08, 0.08, 5)

        # Waiting benches facing OUTWARD toward the bus lanes (backrest flush against central glass screen!)
        for side in (-1.0, 1.0):
            for by_off in (-6.9, 2.3):
                # Seat extends outward toward the road; backrest hugs central glass windbreak (b_right = 0)
                bc_seat = ic + b_fwd * by_off + b_right * (side * 0.40) + up * plat_h
                bc_back = ic + b_fwd * by_off + b_right * (side * 0.16) + up * plat_h
                _add_oriented_box(bm, bc_seat + up * 0.44, b_fwd, b_right, up, 0.46, 2.6, 0.08, 9)
                _add_oriented_box(bm, bc_back + up * 0.72, b_fwd, b_right, up, 0.08, 2.6, 0.42, 9)
                for leg_y in (-1.05, 1.05):
                    _add_oriented_box(bm, bc_seat + b_fwd * leg_y + up * 0.22, b_fwd, b_right, up, 0.42, 0.10, 0.44, 6)

        # Flat light concrete/metal canopy deck + iconic BLUE perimeter fascia trim!
        roof_c = ic + up * (plat_h + canopy_clear_h + 0.14)
        _add_oriented_box(bm, roof_c, b_fwd, b_right, up, canopy_w, canopy_l, 0.28, 2)
        fascia_h = 0.36
        # Left & right blue fascia beams
        for side in (-1.0, 1.0):
            _add_oriented_box(bm, roof_c + b_right * (side * (canopy_w * 0.5 + 0.06)), b_fwd, b_right, up, 0.12, canopy_l + 0.24, fascia_h, 4)
        # Front & rear blue fascia caps
        for end_s in (-1.0, 1.0):
            _add_oriented_box(bm, roof_c + b_fwd * (end_s * (canopy_l * 0.5 + 0.06)), b_fwd, b_right, up, canopy_w + 0.24, 0.12, fascia_h, 4)

        # Overhead LED strip fixtures mounted under canopy soffit
        for ly_off in (-7.2, 0.0, 7.2):
            lc = ic + b_fwd * ly_off + up * (plat_h + canopy_clear_h - 0.03)
            _add_oriented_box(bm, lc, b_fwd, b_right, up, 0.26, 2.4, 0.07, 8)

        # Bus-bay number totem post at North boarding head
        totem_c = ic + b_fwd * (plat_l * 0.5 - 0.85) + up * plat_h
        _add_oriented_box(bm, totem_c + up * 1.35, b_fwd, b_right, up, 0.52, 0.16, 2.7, 6)
        _add_oriented_box(bm, totem_c + up * 2.35, b_fwd, b_right, up, 0.62, 0.20, 0.62, 4)
        _add_oriented_box(bm, totem_c + up * 1.65, b_fwd, b_right, up, 0.44, 0.20, 0.55, 12)

    # Consorzio Autolinee Ticket Kiosk (W1171539697) — shifted 1.8m east of East Pensilina for clean clearance
    kiosk_info = se.get("ticket_kiosk")
    if kiosk_info:
        kcx, kcy = float(kiosk_info["center"][0]) + 1.8, float(kiosk_info["center"][1])
    else:
        kcx, kcy = 132.0, -688.2
    kz = _sample_terrain(terrain, kcx, kcy)
    kc = Vector((kcx, kcy, kz))
    _add_oriented_box(bm, kc + up * 0.15, b_fwd, b_right, up, 3.8, 4.3, 1.5, 2)  # skirted foundation
    _add_oriented_box(bm, kc + up * 1.55, b_fwd, b_right, up, 3.5, 4.0, 2.5, 2)  # main booth body
    # Ticket window glass band facing bus terminal (west side)
    _add_oriented_box(bm, kc - b_right * 1.74 + up * 1.80, b_fwd, b_right, up, 0.12, 2.9, 1.25, 7)
    _add_oriented_box(bm, kc - b_right * 1.78 + up * 1.16, b_fwd, b_right, up, 0.26, 3.1, 0.10, 6)  # counter ledge
    # Overhanging flat roof + blue fascia accent
    _add_oriented_box(bm, kc + up * 2.92, b_fwd, b_right, up, 4.3, 4.9, 0.26, 6)
    _add_oriented_box(bm, kc + up * 2.92, b_fwd, b_right, up, 4.38, 4.98, 0.14, 4)
    # Ticket kiosk wall colliders (prevents clipping inside the booth)
    kc_corners = [
        kc - b_right * 1.75 - b_fwd * 2.0,
        kc + b_right * 1.75 - b_fwd * 2.0,
        kc + b_right * 1.75 + b_fwd * 2.0,
        kc - b_right * 1.75 + b_fwd * 2.0,
    ]
    for ci in range(4):
        _add_wall(kc_corners[ci], kc_corners[(ci + 1) % 4], kz - 1.0, kz + 3.2, pad=0.14)

    # Walkable connecting steps & paved walkway from Pensiline up to East edge of South Plaza (W1171539694)
    # Note: W1171539694 runs West->East (points[0] is at Plaza edge, points[-1] is at Pensiline edge)
    steps_info = se.get("plaza_steps")
    if steps_info and len(steps_info["points"]) >= 2:
        p_a = Vector((steps_info["points"][0][0], steps_info["points"][0][1], 0.0))
        p_b = Vector((steps_info["points"][-1][0], steps_info["points"][-1][1], 0.0))
        if (p_a - Vector((pcx, pcy, 0.0))).length < (p_b - Vector((pcx, pcy, 0.0))).length:
            # p_a is Plaza (upper), p_b is Pensiline (lower)
            sp0 = Vector((p_b.x, p_b.y, term_z + 0.15))
            sp1 = Vector((p_a.x, p_a.y, plaza_top_z))
        else:
            sp0 = Vector((p_a.x, p_a.y, term_z + 0.15))
            sp1 = Vector((p_b.x, p_b.y, plaza_top_z))
    else:
        sp0 = Vector((mid_cx - 8.5, mid_cy + 10.0, term_z + 0.26))
        sp1 = Vector((pcx + 10.2, pcy + 1.8, plaza_top_z))
    step_vec = sp1 - sp0
    step_horiz = Vector((step_vec.x, step_vec.y, 0.0))
    step_len = max(4.0, step_horiz.length)
    s_fwd = step_horiz.normalized()
    s_right = Vector((s_fwd.y, -s_fwd.x, 0.0))
    num_steps = 10
    for si in range(num_steps):
        u = (si + 0.5) / num_steps
        tpos = sp0.lerp(sp1, u)
        t_bot = min(tpos.z - 0.8, _sample_terrain(terrain, tpos.x, tpos.y) - 0.8)
        _add_oriented_box(
            bm,
            Vector((tpos.x, tpos.y, (tpos.z + t_bot) * 0.5)),
            s_fwd, s_right, up,
            3.4, (step_len / num_steps) + 0.18, tpos.z - t_bot,
            0,
        )
    # Handrails along connecting stairway
    for side in (-1.0, 1.0):
        off = s_right * (side * 1.58)
        _add_box_between(bm, sp0 + off + up * 0.96, sp1 + off + up * 0.96, 0.07, 0.07, 5)
        _add_cyl(bm, sp0 + off - up * 0.2, 0.05, 0.05, 1.2, 6, 5)
        _add_cyl(bm, sp1 + off - up * 0.2, 0.05, 0.05, 1.2, 6, 5)
        _add_wall(sp0 + off, sp1 + off, min(sp0.z, sp1.z) - 1.2, max(sp0.z, sp1.z) + 1.4, pad=0.10)

    # The OSM stairs stop short of the plaza. Complete the upper landing and
    # the separate curved pavement between the bus stop and the east facade.
    approach([sp1, bridge_s0 + right*9.5-axis*4.6, bridge_s0 + right*8-axis*9], 3.2)
    def ground(u, station):
        pt = bridge_s0 + right*u + axis*station
        pt.z = _sample_terrain(terrain, pt.x, pt.y)
        return pt

    def low_wall(a, b, height):
        _add_box_between(bm, a+up*height*.42, b+up*height*.42, .24, height*1.14, 15)
        _add_box_between(bm, a+up*height, b+up*height, .31, .07, 2)
        _add_wall(a, b, min(a.z, b.z) - 0.8, max(a.z, b.z) + height + 0.4, pad=0.12)

    def twin_light(pt):
        _add_cyl(bm, pt, .065, .05, 3.45, 8, 6)
        top = pt+up*3.1
        _add_box_between(bm, top-right*.92, top+right*.92, .08, .08, 6)
        for side in (-1, 1):
            center = top + right*(side*.69) + up*.22
            globe = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=.2,
                                               matrix=Matrix.Translation(center))
            for face in {f for v in globe["verts"] for f in v.link_faces}:
                face.material_index = 8

    # Street View at the 0B corner shows a raised planting strip, a low
    # concrete edge on the inside of the bend and boards on the retaining wall.
    if se.get("side_path"):
        path = [ground(u,s) + up*.16 for u,s in [
            (25.7,-3.9), (22,-1.3), (17,1.1), (12.5,2.4), (10,3.8),
            (8.2,5.6), (7,8), (6.45,10.5), (6.4,14), (6.4,18)]]
        approach(path, 2.45)
        for a,b in zip(path[1:7], path[2:8]):
            d = (b-a).normalized()
            edge = Vector((-d.y,d.x,0))*1.22
            _add_box_between(bm, a+edge, b+edge, .19, .65, 2)
        for s in (15.8, 18.2, 20.6, 23):
            center = ground(4.79,s) + up*1.49
            _add_oriented_box(bm, center, axis, right, up, .09, 2.18, 1.24, 6)
            for k in range(5):
                card = center+axis*(k-2)*.39+right*.06+up*(.1 if k%2 else -.08)
                _add_oriented_box(bm, card, axis, right, up, .04, .34, .68, 0 if k%3 else 13)
            for off in (-.98,.98):
                _add_cyl(bm, center+axis*off-up*1.5, .04,.04,1.04,6,6)
        for s in (1, 5, 9):
            pt = bridge_s0 + axis*s + right*4.4
            _add_cyl(bm, pt, .055,.035,5.4,8,5)
            _add_oriented_box(bm, pt+up*4.75+axis*.5,axis,right,up,.06,1.0,.74,12+s%4)

    # Parapet separating the 1B terrace and the lower court. Leave the
    # mapped stair opening clear between the short and long returns.
    low_wall(ground(28.3,73.2),ground(30.65,73.2),1.08)
    low_wall(ground(34,73.2),ground(55.2,73.2),1.08)
    for u,s in ((38,72.8),(51,72.8),(40,90),(23,765),(49,759),(49,834)):
        twin_light(ground(u,s))
    for flight in se.get("court_stairs", []):
        a,b = [Vector(v)+up*.22 for v in flight["points"]]
        line = b-a
        flat = Vector((line.x,line.y,0))
        forward = flat.normalized()
        across = Vector((forward.y,-forward.x,0))
        count = flight["count"]
        for i in range(count):
            center = a.lerp(b,(i+.5)/count)
            _add_oriented_box(bm, center-up*.12, forward, across, up, 2.9,
                              flat.length/count+.02, .24, 17)
        for side in (-1,1):
            off = across*(side*1.38)
            for h in (.48, .98):
                _add_box_between(bm,a+off+up*h,b+off+up*h,.055,.055,5)
            for i in range(4):
                _add_cyl(bm,a.lerp(b,i/3)+off-up*.1,.04,.04,1.1,6,5)
            # Side balustrade collider stops player from clipping into stair flanks!
            _add_wall(a + off, b + off, min(a.z, b.z) - 1.5, max(a.z, b.z) + 1.4, pad=0.08)

    # =========================================================================
    # 3. PRATO "UNICAL" — Clipped boxwood hedge letters + monolith sculptures
    # =========================================================================
    lawn_info = se.get("unical_lawn")
    if lawn_info:
        lcx, lcy = float(lawn_info["center"][0]), float(lawn_info["center"][1])
    else:
        lcx, lcy = 65.9, -724.5

    word = "UNICAL"
    letter_h = 5.4
    letter_w = 3.8
    letter_gap = 1.45
    total_w = len(word) * letter_w + (len(word) - 1) * letter_gap
    l_right = Vector((0.94, 0.34, 0.0)).normalized()
    l_up_slope = Vector((-0.34, 0.94, 0.0)).normalized()
    origin_word = Vector((lcx, lcy, 0.0)) - l_right * (total_w * 0.5) - l_up_slope * (letter_h * 0.5)

    for ch_idx, ch in enumerate(word):
        ch_base = origin_word + l_right * (ch_idx * (letter_w + letter_gap))
        for (x0, y0), (x1, y1) in _LETTER_STROKES[ch]:
            a_xy = ch_base + l_right * (x0 * letter_w) + l_up_slope * (y0 * letter_h)
            b_xy = ch_base + l_right * (x1 * letter_w) + l_up_slope * (y1 * letter_h)
            za = _sample_terrain(terrain, a_xy.x, a_xy.y)
            zb = _sample_terrain(terrain, b_xy.x, b_xy.y)
            # Hedge block slightly embedded into grass so it sits flush on slopes
            _add_box_between(
                bm,
                Vector((a_xy.x, a_xy.y, za + 0.25)),
                Vector((b_xy.x, b_xy.y, zb + 0.25)),
                0.78, 0.92, 11,
            )

    # Two minimalist stone monolith sculptures visible on the SW lawn in ge_01_south_bus_plaza.jpg
    for m_off in ((-14.0, 12.0, 3.6), (-4.0, 22.0, 2.8)):
        mx, my = lcx + m_off[0], lcy + m_off[1]
        mz = _sample_terrain(terrain, mx, my)
        _add_oriented_box(bm, Vector((mx, my, mz + 0.15)), axis, right, up, 2.2, 1.5, 0.5, 2)
        _add_oriented_box(bm, Vector((mx, my, mz + m_off[2] * 0.5)), axis, right, up, 0.55, 1.25, m_off[2], 6)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_SouthEntrance_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("UniCal_SouthEntrance", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.20)
    collection.objects.link(obj)
    print("[south_entrance] Built South Plaza, 3 Pensiline blue-fascia shelters, Ticket Kiosk, Steps & UNICAL lawn letters")
    return [obj]
