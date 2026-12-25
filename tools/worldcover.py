"""Read satellite land cover for a WGS84 zone, requesting only relevant COG blocks."""
import argparse
import gzip
import json
import math
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window, from_bounds

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"


def extract(bbox):
    points, tiles = [], []
    w,s,e,n = (bbox[k] for k in ("west","south","east","north"))
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90 and max(e-w,n-s) <= .15):
        raise ValueError("Invalid zone or span over 0.15 degrees")
    for x in range(math.floor(w/3)*3,math.ceil(e/3)*3,3):
        for y in range(math.floor(s/3)*3,math.ceil(n/3)*3,3):
            key = f"{'N' if y>=0 else 'S'}{abs(y):02d}{'E' if x>=0 else 'W'}{abs(x):03d}"
            url = BASE + f"ESA_WorldCover_10m_2021_v200_{key}_Map.tif"
            tiles.append(url)
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_MAX_RETRY=2), rasterio.open(url) as ds:
                win = from_bounds(max(w,x),max(s,y),min(e,x+3),min(n,y+3),ds.transform)
                win = Window(math.floor(win.col_off),math.floor(win.row_off),math.ceil(win.width)+1,math.ceil(win.height)+1)
                grid = ds.read(1,window=win)
                # Retain cells in contiguous patches, not isolated single-pixel detections.
                mask = np.pad((grid==10).astype(np.uint8),1)
                cover = sum(mask[i:i+grid.shape[0],j:j+grid.shape[1]] for i in range(3) for j in range(3))
                rows,cols = np.where((grid==10)&(cover>=5))
                for row,col in zip(rows,cols):
                    lon,lat = ds.window_transform(win)*(col+.5,row+.5)
                    if w<=lon<e and s<=lat<n:
                        points.append([round(lon,7),round(lat,7)])
    return {"source":"ESA WorldCover 2021 v200", "doi":"10.5281/zenodo.7254221",
            "license":"CC BY 4.0", "tiles":tiles,"bbox":bbox,"tree_cover_cells":points}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox",nargs=4,type=float,metavar=("W","S","E","N"))
    parser.add_argument("--output",type=Path,default=ROOT/"data/raw/worldcover.json")
    args=parser.parse_args()
    bbox=dict(zip(("west","south","east","north"),args.bbox)) if args.bbox else json.loads((ROOT/"config/project.json").read_text())["bbox"]
    result=extract(bbox)
    args.output.parent.mkdir(exist_ok=True,parents=True)
    payload=json.dumps(result).encode()
    args.output.write_bytes(gzip.compress(payload,mtime=0) if args.output.suffix==".gz" else payload)
    print(len(result["tree_cover_cells"]), "tree-cover cells", args.output)
