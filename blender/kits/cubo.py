"""Procedural UniCal 'Cubo' architectural generator.

Builds recognizable brutalist-modernist UniCal campus cubes:
- Grounded concrete foundation plinth deep into slope
- Protruding horizontal architectural concrete floor bands
- Recessed reflective glazed window ribbons
- Signature dark red-brown anodized cladding panels & vertical steel fins
- Corner structural pilasters
- Rooftop parapet, waterproof membrane & HVAC mechanical penthouse
"""
from __future__ import annotations

import math
import bmesh
import bpy
from mathutils import Vector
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
    """Simple centroid-based radial inset/outset suitable for convex/near-rectangular footprints."""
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


def _add_facade_fin(bm: bmesh.types.BMesh, p: Vector, n_out: Vector, t_dir: Vector, z0: float, z1: float, depth: float, thick: float, mat_idx: int) -> None:
    h = z1 - z0
    if h < 0.2:
        return
    c = Vector((p.x, p.y, (z0 + z1) * 0.5)) + n_out * (depth * 0.5)
    from mathutils import Matrix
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
    """Batch all Cubi into a single multi-material mesh (optimal draw calls for Unity/VR/Web)."""
    if not buildings:
        return []

    mat_list = [
        mats["concrete"],        # 0 concrete slabs, plinth, pilasters
        mats["cubo_cladding"],   # 1 dark red-brown anodized cladding
        mats["glass"],           # 2 recessed curtain glazing
        mats["steel_dark"],      # 3 vertical sun-shading fins & mullions
        mats["roof_membrane"],   # 4 dark waterproof roof membrane
        mats["concrete_dark"],   # 5 HVAC penthouse & deep plinth
    ]

    bm = bmesh.new()
    for b in buildings:
        fp = [(float(x), float(y)) for x, y in b["footprint"]]
        if len(fp) < 3:
            continue

        base_z = float(b["base_z"]) - 2.5  # deep hillside anchor
        top_z = float(b["top_z"])
        total_h = max(10.0, top_z - base_z)
        levels = max(3, int(round(total_h / 3.85)))
        floor_h = total_h / levels

        # Slightly recessed core glazing body
        inner_fp = _inset_polygon(fp, 0.28)
        outer_band_fp = _inset_polygon(fp, -0.22)
        roof_inner_fp = _inset_polygon(fp, 0.55)

        # 1. Grounded dark concrete foundation plinth
        plinth_top = base_z + min(floor_h * 0.9, 3.6)
        _create_prism(bm, outer_band_fp, base_z, plinth_top, 5, cap_top=True)

        # 2. Inner core (dark cladding base)
        _create_prism(bm, inner_fp, plinth_top, top_z - 0.8, 2, cap_top=True)

        # 3. Alternating floor spandrel bands (concrete + red-brown cladding ribbon)
        for lvl in range(levels):
            fz0 = base_z + lvl * floor_h
            fz1 = fz0 + floor_h
            if lvl >= 1:
                # Protruding exposed concrete slab edge
                _create_prism(bm, outer_band_fp, fz0 - 0.22, fz0 + 0.26, 0, cap_top=True, cap_bot=True)
                # Signature UniCal red-brown spandrel cladding panel
                _create_prism(bm, fp, fz0 + 0.26, fz0 + min(1.15, floor_h * 0.34), 1, cap_top=True, cap_bot=True)
                # Upper lintel band below next slab
                if fz1 - 0.55 > fz0 + 1.4:
                    _create_prism(bm, fp, fz1 - 0.52, fz1 - 0.22, 1, cap_top=True, cap_bot=True)

        # 4. Vertical steel sun-shading fins & corner concrete pilasters on every facade edge
        n = len(fp)
        for i in range(n):
            p0 = Vector((fp[i][0], fp[i][1], 0.0))
            p1 = Vector((fp[(i + 1) % n][0], fp[(i + 1) % n][1], 0.0))
            edge = p1 - p0
            elen = edge.length
            if elen < 2.0:
                continue
            t_dir = edge.normalized()
            n_out = Vector((t_dir.y, -t_dir.x, 0.0)).normalized()

            # Corner concrete pilaster
            _add_facade_fin(bm, p0, n_out, t_dir, base_z, top_z, depth=0.42, thick=0.95, mat_idx=0)

            # Vertical dark steel mullions/fins along the glass ribbon
            num_fins = max(1, int(elen // 3.4))
            for k in range(1, num_fins):
                u = k / num_fins
                fp_pt = p0.lerp(p1, u)
                _add_facade_fin(bm, fp_pt, n_out, t_dir, plinth_top, top_z - 0.4, depth=0.34, thick=0.18, mat_idx=3)

        # 5. Roof parapet + waterproof membrane + HVAC mechanical penthouse
        _create_prism(bm, outer_band_fp, top_z - 0.9, top_z + 0.65, 0, cap_top=True)
        _create_prism(bm, roof_inner_fp, top_z - 0.85, top_z + 0.72, 4, cap_top=True)

        # Mechanical penthouse block
        pent_fp = _inset_polygon(fp, max(3.5, min(7.0, math.sqrt(float(b["area_m2"])) * 0.24)))
        if len(pent_fp) >= 3:
            _create_prism(bm, pent_fp, top_z + 0.6, top_z + 3.1, 5, cap_top=True)
            # Cladding louver accent cap on penthouse
            _create_prism(bm, _inset_polygon(pent_fp, -0.18), top_z + 2.85, top_z + 3.25, 1, cap_top=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UniCal_Cubi_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("UniCal_Cubi", mesh)
    for m in mat_list:
        obj.data.materials.append(m)
    apply_box_uv(obj, scale=0.16)
    collection.objects.link(obj)
    return [obj]
