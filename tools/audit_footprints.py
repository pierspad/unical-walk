"""Compare the active OSM campus with Microsoft Global ML Building Footprints (Italy)."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
from urllib.parse import urlparse

import requests
from shapely.geometry import Polygon
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/raw/ms"
SURVEY = ROOT / "web/public/survey"
INDEX = "https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv"


def download(url, path, refresh):
    if path.exists() and not refresh:
        return
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"minedbuildings.z5.web.core.windows.net", "bfppub.blob.core.windows.net"}:
        raise ValueError("Unexpected source")
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        tmp = path.with_suffix(".part")
        with tmp.open("wb") as file:
            for chunk in response.iter_content(65536):
                file.write(chunk)
        tmp.replace(path)


def tiles(bounds):
    def xy(lon, lat):
        return int((lon+180)/360*512), int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)*256)
    x0,y0 = xy(bounds["west"],bounds["north"])
    x1,y1 = xy(bounds["east"],bounds["south"])
    for x in range(x0,x1+1):
        for y in range(y0,y1+1):
            yield "".join(str(((x >> i) & 1)+2*((y >> i) & 1)) for i in range(8,-1,-1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--min-confidence", type=float, default=.7)
    args = parser.parse_args()
    cfg = json.loads((ROOT / "config/project.json").read_text())
    bounds = cfg["bbox"]
    campus = json.loads((SURVEY / "campus_map.json").read_text())
    lat,lon = (campus["origin"][k] for k in ("lat","lon"))
    unit = math.pi*6378137/180
    def polygon(ring):
        return Polygon([((x-lon)*unit*math.cos(math.radians(lat)),(y-lat)*unit) for x,y in ring])
    osm = [polygon(b["ring"]).buffer(0) for b in campus["buildings"]]
    bbox_poly = polygon([
        [bounds["west"], bounds["south"]],
        [bounds["east"], bounds["south"]],
        [bounds["east"], bounds["north"]],
        [bounds["west"], bounds["north"]],
    ])
    tree = STRtree(osm)
    CACHE.mkdir(parents=True,exist_ok=True)
    index = CACHE / "dataset-links.csv"
    download(INDEX,index,args.refresh)
    with index.open() as file:
        links = {r["QuadKey"]:r for r in csv.DictReader(file) if r["Location"]=="Italy"}
    result = {"source":"Microsoft Global ML Building Footprints", "license":"CDLA-Permissive-2.0",
              "tiles":{}, "observations":0, "with_height":0, "candidates":[]}
    for key in tiles(bounds):
        entry = links[key]
        path = CACHE / (key+".gz")
        download(entry["Url"],path,args.refresh)
        result["tiles"][key] = entry["UploadDate"]
        with gzip.open(path,"rt") as file:
            for line in file:
                record = json.loads(line)
                if record["geometry"]["type"] != "Polygon":
                    continue
                ring = record["geometry"]["coordinates"][0]
                xs = [p[0] for p in ring]
                ys = [p[1] for p in ring]
                if max(xs) < bounds["west"] or min(xs) > bounds["east"] or max(ys) < bounds["south"] or min(ys) > bounds["north"]:
                    continue
                poly = polygon(ring)
                if not poly.intersects(bbox_poly):
                    continue
                result["observations"] += 1
                props = record["properties"]
                height = props.get("height") or -1
                result["with_height"] += int(height>0)
                score = props.get("confidence") or 0
                if score<args.min_confidence or not poly.is_valid or poly.area<20:
                    continue
                # Conservative candidates only. A roof extension or a small
                # registration error must never become a second building.
                if len(tree.query(poly.buffer(2),predicate="intersects")):
                    continue
                result["candidates"].append({"ring":[[round(a,7),round(b,7)] for a,b in ring[:-1]],
                    "score":round(score,3),"height_m":round(height,1) if height>0 else None,
                    "area_m2":round(poly.area,1)})
    output = ROOT / "exports/footprint_candidates.json"
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps(result,ensure_ascii=False))
    print({**result,"candidates":len(result["candidates"])})


if __name__=="__main__":
    main()
