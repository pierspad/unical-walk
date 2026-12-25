"""Planar overlays clipped against the same triangles used by Blender (Shapely >=2.1)."""
from collections import defaultdict

import numpy as np
import shapely as geo
from shapely.geometry import LineString, Polygon


def drape(shape, x0, y0, step, heights, lift):
    """Split at grid edges AND diagonals. No centroid fans across holes or alleys."""
    rows, cols = heights.shape
    j, i = np.indices((rows-1, cols-1))
    xy = np.stack((x0+i*step, y0+j*step), axis=-1).reshape(-1, 1, 2)
    offsets = np.array([[[0,0],[1,0],[1,1]], [[0,0],[1,1],[0,1]]])
    cells = geo.polygons(xy[:, None] + offsets * step).ravel()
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
    return np.column_stack((points, z+lift)).round(4).reshape(-1,3,3).tolist()


def build_surfaces(roads, areas, buildings, origin, axis, right, x0, y0, step, heights):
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
        layers[road["kind"]].append(line.buffer(road["width"]/2, quad_segs=3))
    for area in areas:
        if area["id"] not in {"w1182515501", "w440912259"}:
            layers[area["kind"]].append(Polygon(area["polygon"]).buffer(0))

    # Order resolves crossings and avoids coplanar faces. Mask solid buildings,
    # leaving the area beneath elevated wings available to traffic.
    occupied = geo.union_all(solids, grid_size=.01)
    output = {}
    for kind, lift in (("foot",.115), ("road",.075), ("parking",.065), ("court",.105),
                       ("plaza",.09), ("water",.06), ("green",.035)):
        shape = geo.union_all(layers[kind], grid_size=.01)
        visible = geo.difference(shape, occupied, grid_size=.01)
        output[kind] = drape(visible, x0, y0, step, heights, lift)
        if kind != "green":
            occupied = geo.union(occupied, shape, grid_size=.01)
    # Indicative bays on the mapped DeMaCS parking surface, excluding aisles.
    markings = [strip([(u,s),(u,s+4.8)], .11)
                for s in (776, 790, 798, 812, 821, 834)
                for u in np.arange(69, 97, 2.55)]
    stalls = geo.union_all(markings).intersection(geo.union_all(layers["parking"]))
    output["lines"] = drape(stalls, x0, y0, step, heights, .105)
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
        b["soffit"] = min(b["top_z"]-1.5, b["ground_max"]+4.0)
