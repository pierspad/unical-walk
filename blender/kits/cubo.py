"""Procedural UniCal 'Cubo' generator matched to real reference & Mapillary photos:
- Solid matte terracotta-red masonry walls
- Recessed WHITE-framed multi-pane modular window bays (5-6 vertical casements)
- Crisp thin light-concrete parapet coping along the roofline
- Flat waterproof roof membrane + dark blue-grey solar PV arrays + HVAC units
- ENTERABLE hollow ground/bridge-level lobbies for bridge-flanking Cubi:
  open 3.4 m doorway facing Ponte Pietro Bucci, walkable tiled lobby floor,
  threshold apron connecting seamlessly to the bridge, central column, and
  doorway-aware split wall collider metadata!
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
    for f in {face for vert in verts for face in vert.link_faces}:
        f.material_index = mat_idx


def _add_wall_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, z0: float, z1: float, thick: float, mat_idx: int) -> None:
    edge = p1 - p0
    elen = edge.length
    if elen < 0.05 or z1 <= z0:
        return
    mid = (p0 + p1) * 0.5
    t_dir = edge.normalized()
    n_out = Vector((t_dir.y, -t_dir.x, 0.0)).normalized()
    c = Vector((mid.x, mid.y, (z0 + z1) * 0.5))
    rot = Matrix((
        (t_dir.x, n_out.x, 0.0, c.x),
        (t_dir.y, n_out.y, 0.0, c.y),
        (0.0, 0.0, 1.0, c.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot @ Matrix.Diagonal((elen, thick, z1 - z0, 1.0)))
    verts = set(res["verts"])
    for f in {face for vert in verts for face in vert.link_faces}:
        f.material_index = mat_idx


def _add_ground_door_portal(
    bm: bmesh.types.BMesh,
    center: Vector,
    t_dir: Vector,
    n_out: Vector,
    z_base: float,
    door_w: float,
    door_h: float,
    mat_frame: int = 6,
    mat_glass: int = 1,
    mat_step: int = 2,
) -> None:
    """Recessed glazed ground-level doorway with steel frame, lintel canopy & threshold step (<=0.42m out)."""
    def _box(offset_n: float, offset_t: float, z0: float, z1: float, w_t: float, d_n: float, mat_idx: int) -> None:
        h = z1 - z0
        if h < 0.04 or w_t < 0.04 or d_n < 0.04:
            return
        c = Vector((center.x, center.y, (z0 + z1) * 0.5)) + n_out * offset_n + t_dir * offset_t
        rot = Matrix((
            (t_dir.x, n_out.x, 0.0, c.x),
            (t_dir.y, n_out.y, 0.0, c.y),
            (0.0, 0.0, 1.0, c.z),
            (0.0, 0.0, 0.0, 1.0),
        ))
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot @ Matrix.Diagonal((w_t, d_n, h, 1.0)))
        for f in {face for vert in set(res["verts"]) for face in vert.link_faces}:
            f.material_index = mat_idx

    # Concrete threshold step flush at door base (strictly <= 0.42m projection)
    _box(0.20, 0.0, z_base - 0.16, z_base + 0.12, door_w + 0.42, 0.42, mat_step)
    # Recessed glazed door leaf panel
    _box(0.04, 0.0, z_base + 0.10, z_base + door_h, door_w - 0.24, 0.10, mat_glass)
    # Dark steel jambs, central mullion, and lintel header
    _box(0.11, -(door_w * 0.5 - 0.08), z_base + 0.08, z_base + door_h + 0.12, 0.16, 0.22, mat_frame)
    _box(0.11, (door_w * 0.5 - 0.08), z_base + 0.08, z_base + door_h + 0.12, 0.16, 0.22, mat_frame)
    _box(0.09, 0.0, z_base + 0.10, z_base + door_h, 0.08, 0.14, mat_frame)
    _box(0.12, 0.0, z_base + door_h, z_base + door_h + 0.16, door_w + 0.16, 0.26, mat_frame)
    # Slim weather canopy lintel (strictly <= 0.38m projection to avoid blocking alleys!)
    _box(0.20, 0.0, z_base + door_h + 0.14, z_base + door_h + 0.24, door_w + 0.38, 0.38, mat_step)


def build_cubi_batch(
    buildings: list[dict],
    mats: dict,
    collection: bpy.types.Collection,
    bridge_data: dict | None = None,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object], list[dict]]:
    if not buildings:
        return [], [], []

    mat_list = [
        mats["cubo_terracotta"],  # 0 matte brick-red terracotta wall
        mats["cubo_window"],      # 1 crisp white-framed multi-pane window bay
        mats["concrete"],         # 2 parapet coping & interior ceiling/column
        mats["roof_membrane"],    # 3 flat waterproof roof membrane
        mats["solar_panel"],      # 4 dark PV solar arrays on Cubi roofs
        mats["concrete_dark"],    # 5 HVAC penthouse & deep foundation
        mats["steel_dark"],       # 6 doorway portal frame
    ]

    profile = bridge_data["profile"] if bridge_data else []

    def nearest_deck_info(cx: float, cy: float) -> tuple[float, Vector] | None:
        if not profile:
            return None
        best = min(profile, key=lambda p: (p["x"] - cx) ** 2 + (p["y"] - cy) ** 2)
        return float(best["deck_z"]), Vector((best["x"], best["y"], 0.0))

    bm = bmesh.new()
    bm_floor = bmesh.new()
    enterable_meta: list[dict] = []

    for idx, b in enumerate(buildings):
        fp = [(float(x), float(y)) for x, y in b["footprint"]]
        if len(fp) < 3:
            continue

        base_z = float(b["base_z"])
        top_z = float(b["top_z"])
        total_h = max(7.0, top_z - base_z)
        cubo_role = b.get("cubo_role", "tower")
        levels = max(2, int(round(float(b.get("levels", total_h / 3.8)))))
        floor_h = total_h / levels

        cx = sum(p[0] for p in fp) / len(fp)
        cy = sum(p[1] for p in fp) / len(fp)
        deck_info = nearest_deck_info(cx, cy)
        is_south_blind = bool(b.get("south_blind_wall", False))
        is_enterable = (
            cubo_role == "tower"
            and not is_south_blind
            and deck_info is not None
            and float(b.get("dist_to_bridge", 999)) <= 12.5
            and float(b.get("area_m2", 0)) >= 220.0
            and top_z > deck_info[0] + 5.5
        )

        win_fp = _inset_polygon(fp, 0.24)
        roof_inner_fp = _inset_polygon(fp, 0.55)
        coping_fp = _inset_polygon(fp, -0.14)

        # --- ROLE 1: MONUMENTAL WHITE BRIDGING WING (e.g. 29B, 32B over open Piano Terra underpass!) ---
        if cubo_role == "bridge_wing":
            wing_bot_z = float(b.get("bridge_deck_z", deck_info[0] if deck_info else base_z + 10.5)) - 0.6
            wing_bot_z = max(wing_bot_z, base_z + 5.5)
            # Corner terracotta/concrete structural columns leaving HUGE open underpass below!
            for vx, vy in fp:
                _add_facade_pier(
                    bm,
                    Vector((vx, vy, 0.0)),
                    Vector((1.0, 0.0, 0.0)),
                    Vector((0.0, 1.0, 0.0)),
                    base_z, wing_bot_z + 0.4,
                    depth=1.7, thick=1.7, mat_idx=0,
                )
            # Elevated white concrete bridging box
            wing_h = max(6.0, top_z - wing_bot_z)
            _create_prism(bm, win_fp, wing_bot_z + 1.35, top_z - 1.35, 1, cap_top=True)
            _create_prism(bm, fp, wing_bot_z, wing_bot_z + 1.45, 2, cap_top=True, cap_bot=True)
            _create_prism(bm, fp, top_z - 1.45, top_z + 0.45, 2, cap_top=True, cap_bot=True)
            # Wide vertical white concrete frame piers flanking the giant horizontal window wall
            n_w = len(fp)
            for i in range(n_w):
                p0 = Vector((fp[i][0], fp[i][1], 0.0))
                p1 = Vector((fp[(i + 1) % n_w][0], fp[(i + 1) % n_w][1], 0.0))
                edge = p1 - p0
                if edge.length < 2.2:
                    continue
                t_dir = edge.normalized()
                n_out = Vector((t_dir.y, -t_dir.x, 0.0)).normalized()
                _add_facade_pier(bm, p0, n_out, t_dir, wing_bot_z, top_z + 0.45, depth=0.38, thick=2.1, mat_idx=2)
            _create_prism(bm, coping_fp, top_z + 0.40, top_z + 0.72, 2, cap_top=True)
            _create_prism(bm, roof_inner_fp, top_z + 0.42, top_z + 0.76, 3, cap_top=True)
            continue

        # --- ROLE 2: COMPACT 2-STORY OUTER ANNEX (A / D wings like DeMaCS foreground buildings!) ---
        if cubo_role == "annex":
            ground_avg_b = float(b.get("ground_avg", base_z + 1.4))
            ground_max_b = float(b.get("ground_max", ground_avg_b))
            plinth_top = max(base_z + 1.4, ground_max_b + 0.45)
            plinth_top = min(plinth_top, top_z - 4.2)
            _create_prism(bm, fp, base_z, plinth_top, 5, cap_top=True)
            _create_prism(bm, win_fp, plinth_top, top_z - 0.5, 1, cap_top=True)
            for lvl in range(2):
                fz0 = plinth_top + lvl * ((top_z - plinth_top) * 0.5)
                _create_prism(bm, fp, max(plinth_top - 0.1, fz0 - 0.15), fz0 + 1.18, 0, cap_top=True, cap_bot=True)
            _create_prism(bm, fp, top_z - 0.95, top_z + 0.35, 0, cap_top=True)
            n_a = len(fp)
            best_door_edge = None
            best_door_len = 0.0
            for i in range(n_a):
                p0 = Vector((fp[i][0], fp[i][1], 0.0))
                p1 = Vector((fp[(i + 1) % n_a][0], fp[(i + 1) % n_a][1], 0.0))
                edge = p1 - p0
                if edge.length < 2.2:
                    continue
                t_dir = edge.normalized()
                n_out = Vector((t_dir.y, -t_dir.x, 0.0)).normalized()
                mid_e = (p0 + p1) * 0.5
                if n_out.dot(mid_e - Vector((cx, cy, 0.0))) < 0:
                    n_out = -n_out
                _add_facade_pier(bm, p0, n_out, t_dir, base_z + 1.2, top_z + 0.35, depth=0.30, thick=1.4, mat_idx=0)
                num_bays = max(1, int(edge.length // 6.0))
                for k in range(1, num_bays):
                    _add_facade_pier(bm, p0.lerp(p1, k / num_bays), n_out, t_dir, base_z + 1.2, top_z + 0.35, depth=0.26, thick=0.95, mat_idx=0)
                # Candidate longest edge for 2-3 ground-floor entrance bays (away from bridge centerline)
                if edge.length > best_door_len and edge.length >= 10.0:
                    dist_b = (mid_e - deck_info[1]).length if deck_info else 99.0
                    if dist_b > 7.5:
                        best_door_len = edge.length
                        best_door_edge = (p0, p1, t_dir, n_out)
            if best_door_edge is not None:
                p0, p1, t_dir, n_out = best_door_edge
                door_count = 3 if best_door_len >= 18.0 else 2
                door_z = max(ground_avg_b, float(b.get("ground_min", base_z)) + 0.2)
                for dk in range(door_count):
                    u = (dk + 1) / (door_count + 1)
                    _add_ground_door_portal(bm, p0.lerp(p1, u), t_dir, n_out, door_z, door_w=3.0, door_h=2.65)
            _create_prism(bm, coping_fp, top_z + 0.32, top_z + 0.62, 2, cap_top=True)
            _create_prism(bm, roof_inner_fp, top_z + 0.34, top_z + 0.66, 3, cap_top=True)
            continue

        # --- ROLE 3: MAIN TALL BRIDGE CUBO TOWER (e.g. 28B, 30B, 31B, 33B) ---

        if is_enterable and deck_info is not None:
            deck_z, bridge_pt = deck_info
            lobby_z0 = deck_z
            lobby_z1 = min(top_z - 1.5, deck_z + 3.8)
            upper_z0 = lobby_z1

        # Foundation BELOW lobby floor only so lobby interior stays hollow (tightly anchored under hillside)
            # Lower-storey windows face the courts below the deck.
            _create_prism(bm, win_fp, base_z, lobby_z0-.12, 1)
            _create_prism(bm, fp, base_z, base_z+2, 0)
            for level in range(3):
                band = lobby_z0 - level*3.85
                if band > base_z+2:
                    _create_prism(bm, fp, band-1, band-.12, 0, cap_bot=True)
            for x, y in fp:
                _add_facade_pier(bm, Vector((x,y,0)), Vector((1,0,0)), Vector((0,1,0)),
                                 base_z, lobby_z0-.1, .32, .56, 0)

            # Walkable lobby floor slab (exported separately for crisp raycasting)
            floor_fp = _inset_polygon(fp, 0.16)
            _create_prism(bm_floor, floor_fp, lobby_z0 - 0.14, lobby_z0 + 0.05, 0, cap_top=True)

            # Ceiling slab above lobby
            _create_prism(bm, floor_fp, lobby_z1 - 0.16, lobby_z1 + 0.08, 2, cap_top=True, cap_bot=True)

            # Pick the facade edge closest to Ponte Pietro Bucci for the open doorway
            n = len(fp)
            best_edge_idx = 0
            best_edge_dist = 1e9
            for i in range(n):
                e0 = Vector((fp[i][0], fp[i][1], 0.0))
                e1 = Vector((fp[(i + 1) % n][0], fp[(i + 1) % n][1], 0.0))
                d_e = (((e0 + e1) * 0.5) - bridge_pt).length
                if d_e < best_edge_dist and (e1 - e0).length >= 5.0:
                    best_edge_dist = d_e
                    best_edge_idx = i

            wall_segs_meta = []
            door_entry_pt = None
            door_inside_pt = None
            for i in range(n):
                e0 = Vector((fp[i][0], fp[i][1], 0.0))
                e1 = Vector((fp[(i + 1) % n][0], fp[(i + 1) % n][1], 0.0))
                elen = (e1 - e0).length
                if elen < 0.2:
                    continue
                if i == best_edge_idx:
                    t_dir = (e1 - e0).normalized()
                    door_w = min(3.6, elen * 0.42)
                    d0 = e0.lerp(e1, 0.5) - t_dir * (door_w * 0.5)
                    d1 = e0.lerp(e1, 0.5) + t_dir * (door_w * 0.5)
                    _add_wall_segment(bm, e0, d0, lobby_z0, lobby_z1, 0.42, 0)
                    _add_wall_segment(bm, d1, e1, lobby_z0, lobby_z1, 0.42, 0)
                    _add_wall_segment(bm, d0, d1, lobby_z0 + 3.0, lobby_z1, 0.44, 0)
                    _add_wall_segment(bm, d0, d1, lobby_z0 + 2.92, lobby_z0 + 3.06, 0.52, 6)
                    _add_facade_pier(bm, d0, Vector((t_dir.y, -t_dir.x, 0.0)), t_dir, lobby_z0, lobby_z0 + 3.0, 0.48, 0.22, 6)
                    _add_facade_pier(bm, d1, Vector((t_dir.y, -t_dir.x, 0.0)), t_dir, lobby_z0, lobby_z0 + 3.0, 0.48, 0.22, 6)

                    mid_door = (d0 + d1) * 0.5
                    axis = Vector((*bridge_data["axis"], 0)).normalized()
                    transverse = Vector((axis.y,-axis.x,0))
                    offset = (mid_door-bridge_pt).dot(transverse)
                    to_center = transverse if offset > 0 else -transverse
                    reach = max(1.0, abs(offset) - bridge_data["width_m"]/2)
                    station = (mid_door-Vector((*bridge_data["start"],0))).dot(axis)
                    door_entry_pt = mid_door - to_center * 3.2
                    door_inside_pt = mid_door + to_center * 4.5

                    # Seamless walkable threshold ramp from bridge edge into Cubo doorway
                    apron_c = mid_door - to_center * (reach*.5)
                    rot_a = Matrix((
                        (t_dir.x, to_center.x, 0.0, apron_c.x),
                        (t_dir.y, to_center.y, 0.0, apron_c.y),
                        (0.0, 0.0, 1.0, lobby_z0 - 0.02),
                        (0.0, 0.0, 0.0, 1.0),
                    ))
                    res_a = bmesh.ops.create_cube(bm_floor, size=1.0, matrix=rot_a @ Matrix.Diagonal((door_w + 0.8, reach+.65, 0.14, 1.0)))
                    verts_a = set(res_a["verts"])
                    for f in {face for vert in verts_a for face in vert.link_faces}:
                        f.material_index = 0

                    for ws, we in ((e0, d0), (d1, e1)):
                        if (we - ws).length > 0.35:
                            wall_segs_meta.append([round(ws.x, 2), round(ws.y, 2), round(we.x, 2), round(we.y, 2)])
                else:
                    _add_wall_segment(bm, e0, e1, lobby_z0, lobby_z1, 0.42, 0)
                    wall_segs_meta.append([round(e0.x, 2), round(e0.y, 2), round(e1.x, 2), round(e1.y, 2)])

            # Interior structural concrete column
            col_res = bmesh.ops.create_cube(
                bm,
                size=1.0,
                matrix=Matrix.Translation((cx, cy, (lobby_z0 + lobby_z1) * 0.5)) @ Matrix.Diagonal((0.75, 0.75, lobby_z1 - lobby_z0, 1.0)),
            )
            col_verts = set(col_res["verts"])
            for f in {face for vert in col_verts for face in vert.link_faces}:
                f.material_index = 2

            _create_prism(bm, win_fp, upper_z0, top_z - 0.5, 1, cap_top=True)
            for lvl in range(levels):
                fz0 = upper_z0 + lvl * 3.8
                if fz0 >= top_z - 1.2:
                    break
                _create_prism(bm, fp, fz0 - 0.2, min(top_z - 0.4, fz0 + 1.32), 0, cap_top=True, cap_bot=True)

            if door_entry_pt is not None and door_inside_pt is not None:
                enterable_meta.append({
                    "id": b["id"],
                    "name": b.get("name") or b["id"],
                    "lobby_z": round(lobby_z0, 2),
                    "top_z": round(top_z, 2),
                    "entry": [round(door_entry_pt.x, 2), round(door_entry_pt.y, 2), round(lobby_z0, 2)],
                    "inside": [round(door_inside_pt.x, 2), round(door_inside_pt.y, 2), round(lobby_z0, 2)],
                    "wall_segments": wall_segs_meta,
                    "opening": (station, offset, door_w, reach),
                })
        else:
            _create_prism(bm, fp, base_z, base_z + 2.4, 5, cap_top=True)
            _create_prism(bm, win_fp, base_z + 2.4, top_z - 0.5, 1, cap_top=True)
            for lvl in range(levels):
                fz0 = base_z + lvl * floor_h
                band_top = fz0 + min(1.38, floor_h * 0.36)
                _create_prism(bm, fp, max(base_z + 2.4, fz0 - 0.25), band_top, 0, cap_top=True, cap_bot=True)

        _create_prism(bm, fp, top_z - 1.25, top_z + 0.55, 0, cap_top=True)

        n = len(fp)
        pier_z0 = (deck_info[0] + 3.8) if (is_enterable and deck_info is not None) else (base_z + 2.4)
        for i in range(n):
            p0 = Vector((fp[i][0], fp[i][1], 0.0))
            p1 = Vector((fp[(i + 1) % n][0], fp[(i + 1) % n][1], 0.0))
            edge = p1 - p0
            elen = edge.length
            if elen < 2.5:
                continue
            t_dir = edge.normalized()
            n_out = Vector((t_dir.y, -t_dir.x, 0.0)).normalized()
            _add_facade_pier(bm, p0, n_out, t_dir, pier_z0, top_z + 0.55, depth=0.34, thick=1.85, mat_idx=0)
            num_bays = max(1, int(elen // 6.5))
            if num_bays >= 2:
                for k in range(1, num_bays):
                    u = k / num_bays
                    pier_pt = p0.lerp(p1, u)
                    _add_facade_pier(bm, pier_pt, n_out, t_dir, pier_z0, top_z + 0.55, depth=0.30, thick=1.15, mat_idx=0)

        # Solid iconic blind terracotta front walls on Cubo 0B & 0C facing Piazza Ingresso Sud
        if is_south_blind:
            n_f = len(fp)
            for i in range(n_f):
                p0 = Vector((fp[i][0], fp[i][1], 0.0))
                p1 = Vector((fp[(i + 1) % n_f][0], fp[(i + 1) % n_f][1], 0.0))
                edge = p1 - p0
                elen = edge.length
                if elen < 3.0:
                    continue
                t_dir = edge.normalized()
                # Verify outward normal points strongly south (assuming CCW winding, right-hand normal is outward)
                n_out = Vector((t_dir.y, -t_dir.x, 0.0)).normalized()
                # Guard against reversed winding: push away from centroid
                mid_e = (p0 + p1) * 0.5
                if n_out.dot(mid_e - Vector((cx, cy, 0.0))) < 0:
                    n_out = -n_out
                if n_out.y < -0.65:
                    _add_wall_segment(bm, p0, p1, base_z, top_z + 0.55, 0.72, 0)

        _create_prism(bm, coping_fp, top_z + 0.50, top_z + 0.82, 2, cap_top=True)
        _create_prism(bm, roof_inner_fp, top_z + 0.52, top_z + 0.86, 3, cap_top=True)

        # Ground-level recessed entrance portal on tower's longest non-bridge-facing edge
        if not is_south_blind:
            best_g_edge = None
            best_g_len = 0.0
            for i in range(n):
                p0 = Vector((fp[i][0], fp[i][1], 0.0))
                p1 = Vector((fp[(i + 1) % n][0], fp[(i + 1) % n][1], 0.0))
                edge = p1 - p0
                if edge.length < 7.0:
                    continue
                t_dir = edge.normalized()
                n_out = Vector((t_dir.y, -t_dir.x, 0.0)).normalized()
                mid_e = (p0 + p1) * 0.5
                if n_out.dot(mid_e - Vector((cx, cy, 0.0))) < 0:
                    n_out = -n_out
                if deck_info is not None:
                    # Skip the bridge-facing edge (handled by upper-deck lobby doorway)
                    if (mid_e - deck_info[1]).length < 10.5 and n_out.dot(deck_info[1] - mid_e) > 0:
                        continue
                if edge.length > best_g_len:
                    best_g_len = edge.length
                    best_g_edge = (p0, p1, t_dir, n_out)
            if best_g_edge is not None:
                p0, p1, t_dir, n_out = best_g_edge
                door_z = float(b.get("ground_avg", base_z + 1.5))
                if not is_enterable or (deck_info is None or door_z + 3.0 < deck_info[0]):
                    _add_ground_door_portal(bm, p0.lerp(p1, 0.5), t_dir, n_out, door_z, door_w=2.4, door_h=2.6)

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

    floor_objs = []
    if len(bm_floor.faces) > 0:
        bmesh.ops.recalc_face_normals(bm_floor, faces=bm_floor.faces)
        fmesh = bpy.data.meshes.new("UniCal_CubiFloors_Mesh")
        bm_floor.to_mesh(fmesh)
        bm_floor.free()
        fobj = bpy.data.objects.new("UniCal_CubiFloors", fmesh)
        fobj.data.materials.append(mats["paving"])
        apply_box_uv(fobj, scale=0.28)
        collection.objects.link(fobj)
        floor_objs.append(fobj)
    else:
        bm_floor.free()

    print(f"[cubo] Built {len(buildings)} Cubi ({len(enterable_meta)} with ENTERABLE open lobbies!)")
    return [obj], floor_objs, enterable_meta
