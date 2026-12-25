"""Compare the exported mesh surface against off-grid DTM samples (same survey)."""
import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform

from ingest_lidar import ROOT, DEFAULT_INPUT, _sample_grid_from_datasets, _classify_raster
from terrain_mesh import sample


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terrain", type=Path, nargs="*", default=[ROOT/"data/processed/terrain.json"])
    args = parser.parse_args()
    cfg = json.loads((ROOT/"config/project.json").read_text())
    # Quarter points are neither grid vertices nor refinement samples.
    first = json.loads(args.terrain[0].read_text())
    step = first["step_m"]
    x = np.arange(first["x_min"]+step/4, first["x_max"], step/2)
    y = np.arange(first["y_min"]+step/4, first["y_max"], step/2)
    paths = sorted(p for p in DEFAULT_INPUT.rglob("*") if p.suffix.lower() in {".tif",".tiff"}
                   and _classify_raster(p) == ("dtm", 0))
    if not paths:
        parser.error("Extract the 1 m MASE DTM first")
    from contextlib import ExitStack
    with ExitStack() as stack:
        datasets = [stack.enter_context(rasterio.open(p)) for p in paths]
        reference = _sample_grid_from_datasets(datasets, x, y, cfg["origin"]["lat"],
                                               cfg["origin"]["lon"], np, transform)
    for path in args.terrain:
        t = json.loads(path.read_text())
        if any(first[k] != t[k] for k in ("x_min", "y_min", "x_max", "y_max")):
            parser.error("Terrain extents differ")
        z = np.array([[sample(t["heights"], t.get("centers"), (a-t["x_min"])/t["step_m"],
                              (b-t["y_min"])/t["step_m"]) for a in x] for b in y]) + t["ref_elevation_m"]
        err = z-reference
        slopes = np.concatenate([np.diff(err, axis=ax).ravel() for ax in (0,1)]) * 200/step
        print(path, "samples", np.isfinite(err).sum(), "MAE/P95 m", np.nanmean(abs(err)),
              np.nanpercentile(abs(err),95), "grade MAE percentage points", np.nanmean(abs(slopes)))


if __name__ == "__main__":
    main()
