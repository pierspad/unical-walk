"""Planar overlays clipped against the same triangles used by Blender (Shapely >=2.1)."""
from collections import defaultdict

import numpy as np
import shapely as geo
from shapely.geometry import LineString, Polygon


def terrain_cells(x0, y0, step, heights, centers):
    """Split at grid edges AND diagonals. No centroid fans across holes or alleys."""
    rows, cols = heights.shape
    j, i = np.indices((rows-1, cols-1))
    xy = np.stack((x0+i*step, y0+j*step), axis=-1).reshape(-1, 1, 2)
    offsets = np.array([[[0,0],[1,0],[1,1]], [[0,0],[1,1],[0,1]]])
    refined = np.isfinite(centers).ravel()
    fan = np.array([[[0,0],[1,0],[.5,.5]], [[1,0],[1,1],[.5,.5]],
                    [[1,1],[0,1],[.5,.5]], [[0,1],[0,0],[.5,.5]]])
    cells = np.concatenate([geo.polygons(xy[~refined, None] + offsets * step).ravel(),
                            geo.polygons(xy[refined, None] + fan * step).ravel()])
    return cells


def drape(shape, x0, y0, step, heights, lift, cells, centers):
    rows, cols = heights.shape
    geo.prepare(shape)
    cells = cells[geo.intersects(shape, cells)]
    cuts = geo.intersection(cells, shape)
    triangles = geo.get_parts(geo.constrained_delaunay_triangles(cuts))
    triangles = triangles[geo.area(triangles) > 0.0001]
    points = geo.get_coordinates(triangles).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    u, v = ((points - (x0, y0)) / step).T
    i = u.astype(int).clip(0, cols-2)
    j = v.astype(int).clip(0, rows-2)
    a, b = u-i, v-j
    z = ((1-np.maximum(a,b))*heights[j,i] + np.minimum(a,b)*heights[j+1,i+1]
         + np.maximum(a-b,0)*heights[j,i+1] + np.maximum(b-a,0)*heights[j+1,i])
    delta = 2*centers[j,i] - heights[j,i] - heights[j+1,i+1]
    z += np.nan_to_num(delta) * np.minimum.reduce([a,b,1-a,1-b])
    return np.column_stack((points, z+lift)).round(4).reshape(-1,3,3).tolist()


def build_surfaces(roads, areas, buildings, origin, axis, right, x0, y0, step, heights, centers):
    cells = terrain_cells(x0, y0, step, heights, centers)
    def xy(u, s):
        return origin + right*u + axis*s

    def strip(points, width):
        return LineString([xy(*p) for p in points]).buffer(width/2, quad_segs=3)

    layers = defaultdict(list)
    solids = []
    for building in buildings:
        footprint = Polygon(building["footprint"]).buffer(0)
        if building["cubo_role"] == "bridge_wing":
            # Pave the full portal and connect both mouths to the side courts.
            layers["court"].append(footprint.buffer(3, join_style="mitre"))
            continue
        if "supports" in building:
            solids.extend(Polygon(ring) for ring in building["supports"])
        else:
            solids.append(footprint)
        if building["category"] == "cubo":
            layers["court"].append(footprint.buffer(2.15, join_style="mitre"))

    # Supplemental paving inferred from the entrance and DeMaCS views.
    # Coordinates are (east offset, station) in metres, not surveyed centrelines.
    layers["court"] += [
        strip([(u, 14.5), (u, 85)], 4.5) for u in (-6.85, 6.85)
    ] + [
        strip([(-7,54),(7,54)], 15),
        strip([(-34,15),(-7,15)], 3), strip([(6,15),(30,15),(32,25)], 3),
        strip([(30,26),(30,74)], 3), strip([(-34,15),(-34,83)], 3),
        strip([(31,71),(31,88)], 6), strip([(31,72),(54,72)], 3),
        strip([(-34,84),(55,84)], 8),
        strip([(32,725),(32,850)], 6), strip([(-33,730),(-33,850)], 4),
        strip([(59,726),(59,850)], 3),
    ]
    layers["parking"] += [
        strip([(-33,84),(30,84)], 12),
        strip([(0,766),(59,766)], 15), strip([(0,842),(60,842)], 15),
        strip([(63,704),(63,840)], 6),
    ]
    for road in roads:
        if road["id"].split("_")[0] in {"w217911670", "w1171539694", "w1171539695"}:
            continue  # separate sloped and stepped meshes at the bus terminal
        line = LineString([p[:2] for p in road["points"]])
        kind = road["kind"]
        surface = road.get("surface")
        if surface == "asphalt":
            kind = "road"
        elif surface in {"paving_stones", "concrete", "unhewn_cobblestone"}:
            kind = "plaza"
        elif surface in {"ground", "unpaved", "gravel", "grass", "dirt"}:
            kind = "green"
        layers[kind].append(line.buffer(road["width"]/2, quad_segs=3))
        # Only add adjacent walks explicitly tagged on the carriageway.
        for side, sign in (("left", 1), ("right", -1)):
            if road.get("sidewalk") in (side, "both") and road["kind"] == "road":
                walk = line.offset_curve(sign * (road["width"]/2 + .8))
                layers["foot"].append(walk.buffer(.8, quad_segs=3))
    for area in areas:
        if area["id"] not in {"w1182515501", "w440912259"}:
            layers[area["kind"]].append(Polygon(area["polygon"]).buffer(0))

    # Order resolves crossings and avoids coplanar faces. Mask solid buildings,
    # leaving the area beneath elevated wings available to traffic.
    occupied = geo.union_all(solids, grid_size=.01)
    output = {}
    visible_parking = None
    for kind, lift in (("foot",.13), ("road",.070), ("parking",.060), ("court",.115),
                       ("plaza",.095), ("water",.06), ("green",.035)):
        shape = geo.union_all(layers[kind], grid_size=.01)
        visible = geo.difference(shape, occupied, grid_size=.01)
        if kind == "parking":
            visible_parking = visible
        output[kind] = drape(visible, x0, y0, step, heights, lift, cells, centers)
        if kind != "green":
            occupied = geo.union(occupied, shape, grid_size=.01)

    # Generalized automatic parking bay striping across ALL OSM parking polygons (>= 80 m2)
    markings = []
    if visible_parking is not None and not visible_parking.is_empty:
        for poly in geo.get_parts(visible_parking):
            if poly.geom_type != "Polygon" or poly.area < 80.0:
                continue
            mrr = poly.minimum_rotated_rectangle
            if mrr.geom_type != "Polygon":
                continue
            coords = list(mrr.exterior.coords)
            if len(coords) < 4:
                continue
            p0 = np.array(coords[0], dtype=float)
            e1 = np.array(coords[1], dtype=float) - p0
            e2 = np.array(coords[2], dtype=float) - np.array(coords[1], dtype=float)
            l1 = float(np.linalg.norm(e1))
            l2 = float(np.linalg.norm(e2))
            if min(l1, l2) < 6.0 or max(l1, l2) < 10.0:
                continue
            if l1 >= l2:
                u_vec, v_vec = e1 / l1, e2 / l2
                L, W = l1, l2
            else:
                u_vec, v_vec = e2 / l2, e1 / l1
                L, W = l2, l1
            # Inset 1.2 m from bounding box perimeter; bays 4.8 m deep, 2.55 m wide, 11.5 m row pitch
            bay_len = 4.8
            bay_w = 2.55
            row_pitch = 11.5
            u_start = 1.2
            u_end = L - 1.2
            v_cursor = 1.2
            row_idx = 0
            while v_cursor + bay_len <= W - 1.2 and row_idx < 16:
                v0 = v_cursor
                v1 = v_cursor + bay_len
                u_pos = u_start
                stall_idx = 0
                while u_pos <= u_end and stall_idx < 60:
                    a = p0 + u_vec * u_pos + v_vec * v0
                    b = p0 + u_vec * u_pos + v_vec * v1
                    markings.append(LineString([a, b]).buffer(0.055, cap_style="flat"))
                    u_pos += bay_w
                    stall_idx += 1
                # Next opposing row shares aisle spacing
                v_cursor += bay_len + 1.9 if row_idx % 2 == 0 else (row_pitch - bay_len - 1.9)
                row_idx += 1
            # Also cap at reasonable global count so triangle budget stays fast
            if len(markings) > 900:
                break

    if markings and visible_parking is not None:
        stalls = geo.union_all(markings).intersection(visible_parking.buffer(-0.45))
        output["lines"] = drape(stalls, x0, y0, step, heights, .090, cells, centers) if not stalls.is_empty else []
    else:
        output["lines"] = []
    guard = occupied.buffer(1)
    geo.prepare(guard)
    return output, guard

def open_passages(buildings, roads):
    """Use mapped tunnels to cut ground-floor openings in otherwise solid blocks."""
    paths = [LineString([p[:2] for p in r["points"]]) for r in roads]
    index = geo.STRtree(paths)
    for b in buildings:
        footprint = Polygon(b["footprint"]).buffer(0)
        passages = []
        for i in sorted(index.query(footprint, predicate="intersects")):
            road = roads[i]
            if paths[i].intersection(footprint).length < 1:
                continue
            # The two sections of the southern arcade meet at shared OSM
            # nodes. Only its curved section carries an explicit layer tag.
            arcade = b["id"] == "w440912260" and road["id"] == "w1159179710_0"
            if road["tunnel"] or road["layer"] < b["layer"] or arcade:
                passages.append(paths[i].buffer(3.2 if arcade else road["width"]/2+.85,
                                               quad_segs=4))
                if arcade:
                    b["arcade"] = list(paths[i].coords)
                    b["arcade_roofs"] = {}
                    start, end = np.array(b["arcade"])[[0,-1]]
                    along = (end-start)/np.linalg.norm(end-start)
                    normal = np.array([-along[1], along[0]])
                    for sign in (-1, 1):
                        mask = Polygon([start+along*x+normal*y*sign
                                        for x,y in [(-20,3.2),(80,3.2),(80,90),(-20,90)]])
                        b["arcade_roofs"][str(sign)] = [
                            list(part.exterior.coords)[:-1]
                            for part in geo.get_parts(footprint.intersection(mask)) if part.area > 1]
        if not passages:
            continue
        if b["category"] == "cubo":
            if b["name"] in {"5B", "5C", "40C", "43C"}:
                b["cubo_role"] = "bridge_wing"
            continue
        if b["category"] != "context":
            continue
        parts = geo.get_parts(footprint.difference(geo.union_all(passages)))
        if any(part.interiors for part in parts):
            continue
        b["supports"] = [list(part.exterior.coords)[:-1] for part in parts if part.area > 1]
        b["top_z"] = max(float(b["top_z"]), float(b["ground_max"]) + 5.5)
        b["soffit"] = min(b["top_z"]-1.5, b["ground_max"]+4.0)
