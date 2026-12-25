#!/usr/bin/env python3
"""Export a GIS review layer and flag ground-level paths crossing solid walls."""
import json
from pathlib import Path

from shapely import STRtree
from shapely.geometry import LineString, Polygon, Point, mapping

from process_data import LocalProjection, OUT_DIR, ROOT


def read(name):
    return json.loads((OUT_DIR / (name + ".json")).read_text())


def main():
    origin = read("summary")["origin"]
    projection = LocalProjection(origin["lat"], origin["lon"])
    bridge = read("bridge")
    spine = LineString([bridge["start"], bridge["end"]])
    features = []

    def export(shape, **properties):
        def lonlat(xy):
            lat, lon = projection.to_latlon(*xy[:2])
            return [round(lon, 8), round(lat, 8)]

        geometry = mapping(shape)
        if shape.geom_type == "Polygon":
            coords = [[lonlat(pt) for pt in ring] for ring in geometry["coordinates"]]
        elif shape.geom_type == "Point":
            coords = lonlat(shape.coords[0])
        else:
            coords = [lonlat(pt) for pt in shape.coords]
        features.append(dict(type="Feature", geometry=dict(type=shape.geom_type, coordinates=coords),
                             properties=properties))

    buildings = read("buildings")
    footprints = [Polygon(b["footprint"]).buffer(0) for b in buildings]
    index = STRtree(footprints)
    for b, fp in zip(buildings, footprints):
        export(fp, kind="building", osm=b["id"], name=b["name"], role=b["cubo_role"],
               area_m2=round(fp.area, 1), setback_m=round(spine.distance(fp), 2))
    flagged = 0
    for road in read("roads"):
        line = LineString([pt[:2] for pt in road["points"]])
        conflicts = []
        for i in index.query(line, predicate="intersects"):
            if buildings[i]["cubo_role"] == "bridge_wing" or road["bridge"]:
                continue
            rings = buildings[i].get("supports", [buildings[i]["footprint"]])
            if any(line.intersection(Polygon(ring)).length > 1 for ring in rings):
                conflicts.append(buildings[i]["id"])
        flagged += bool(conflicts)
        export(line, kind=road["highway"], osm=road["id"], length_m=round(line.length, 2),
               width_model_m=road["width"], review=",".join(sorted(conflicts)))
    for area in read("areas"):
        export(Polygon(area["polygon"]), kind=area["kind"], osm=area["id"])
    for row in bridge["profile"]:
        export(Point(row["x"], row["y"]), kind="profile", station_m=row["s"],
               deck_height_m=round(row["deck_z"]-row["ground_z"], 2))
    for label, lat, lon, asl in [("Pensiline",39.35595278,16.22748611,219),
                                 ("DeMaCS",39.36286111,16.22685833,215)]:
        point = Point(projection.to_xy(lat, lon))
        export(point, kind="reference", name=label, elevation_m=asl,
               station_m=round(spine.project(point), 1), distance_m=round(spine.distance(point), 1))
    output = ROOT / "exports" / "campus-review.geojson"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(dict(type="FeatureCollection", features=features,
                                      attribution="© OpenStreetMap contributors (ODbL), model estimates")))
    print(f"{output}: {len(features)} features, {flagged} paths to review (2D overlaps)")


if __name__ == "__main__":
    main()
