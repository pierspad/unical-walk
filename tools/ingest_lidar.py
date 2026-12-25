#!/usr/bin/env python3
"""Extract per-building roof/ground elevations from MASE PST LiDAR GeoTIFFs.

Place downloaded ZIP archives or GeoTIFF/ASC files inside `data/raw/lidar_mase/`
(already gitignored via `data/raw/`). Run:

  .venv/bin/python3 tools/ingest_lidar.py

Outputs a lightweight, committable JSON summary (CC BY 4.0):
  data/ground_truth/lidar_heights.json

Recommended layers on https://sim.mase.gov.it/portalediaccesso/mappe/#/viewer/new :
  - LiDAR DTM Mosaic (Grid 1x1)
  - LiDAR DSM First Mosaic (Grid 1x1)
  (fallback if 1x1 is missing: the matching Grid 2x2 mosaics)
  Ignore Bathymetric, Terramare, and all INSAR layers.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
import math
import pathlib
import zipfile
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "data" / "raw" / "lidar_mase"
DEFAULT_OUTPUT = ROOT / "data" / "ground_truth" / "lidar_heights.json"
DEFAULT_GRID_OUTPUT = ROOT / "data" / "ground_truth" / "lidar_dtm_grid.json.gz"
CAMPUS_MAP_PATH = ROOT / "web" / "public" / "survey" / "campus_map.json"
CONFIG_PATH = ROOT / "config" / "project.json"
EARTH_R = 6378137.0


def _extract_zips(input_dir: pathlib.Path) -> None:
    for zpath in sorted(input_dir.glob("*.zip")):
        target = input_dir / zpath.stem
        if target.exists() and any(target.rglob("*")):
            continue
        target.mkdir(parents=True, exist_ok=True)
        print(f"[lidar] Extracting {zpath.name} -> {target.relative_to(ROOT)}")
        with zipfile.ZipFile(zpath, "r") as zf:
            zf.extractall(target)


def _classify_raster(path: pathlib.Path) -> tuple[str | None, int]:
    """Return (kind, priority_rank) where lower rank is preferred (1x1 before 2x2)."""
    name = path.as_posix().lower()
    if any(skip in name for skip in ("bathymetr", "terramare", "insar", "envisat", "ers_", "csk_")):
        return None, 99
    rank = 0 if ("1x1" in name or "_1m" in name or "1m_" in name) else 1 if ("2x2" in name or "_2m" in name or "2m_" in name) else 2
    if "dtm" in name:
        return "dtm", rank
    if "dsm" in name:
        if "first" in name:
            return "dsm_first", rank
        if "last" in name:
            return "dsm_last", rank + 5
        return "dsm_first", rank + 3
    return None, 99


def _collect_samples_for_ring(
    datasets: list,
    ring_ll: list[list[float]],
    origin_lat: float,
    origin_lon: float,
    transform_geom,
    rasterio_mask,
    np_mod,
    Polygon,
    mapping,
) -> list[float]:
    cos_l = math.cos(math.radians(origin_lat))
    unit = math.pi * EARTH_R / 180.0
    local_pts = [((lo - origin_lon) * unit * cos_l, (la - origin_lat) * unit) for lo, la in ring_ll]
    if len(local_pts) < 3:
        return []
    poly = Polygon(local_pts).buffer(0)
    if poly.is_empty or poly.area < 4.0:
        return []

    # Erode inward so facade walls/eaves and adjacent trees don't skew medians
    target_poly = None
    for inset in (1.2, 0.4, 0.0):
        cand = poly.buffer(-inset) if inset > 0 else poly
        if not cand.is_empty and cand.area >= 4.0:
            target_poly = cand
            break
    if target_poly is None:
        return []

    # Convert back to EPSG:4326 GeoJSON geometry
    def _to_ll(geom):
        if geom.geom_type == "Polygon":
            ext = [(origin_lon + x / (unit * cos_l), origin_lat + y / unit) for x, y in geom.exterior.coords]
            return Polygon(ext)
        if geom.geom_type == "MultiPolygon":
            biggest = max(geom.geoms, key=lambda g: g.area)
            ext = [(origin_lon + x / (unit * cos_l), origin_lat + y / unit) for x, y in biggest.exterior.coords]
            return Polygon(ext)
        return None

    ll_poly = _to_ll(target_poly)
    if ll_poly is None:
        return []
    ll_geom = mapping(ll_poly)

    values: list[float] = []
    for ds in datasets:
        try:
            geom_crs = transform_geom("EPSG:4326", ds.crs, ll_geom) if ds.crs and str(ds.crs) != "EPSG:4326" else ll_geom
            arr, _ = rasterio_mask(ds, [geom_crs], crop=True, filled=False)
        except ValueError:
            continue
        except Exception:
            continue
        if arr.size == 0:
            continue
        band = arr[0]
        if hasattr(band, "compressed"):
            data = band.compressed()
        else:
            data = band.ravel()
        if data.size == 0:
            continue
        data = data.astype(np_mod.float64)
        valid = np_mod.isfinite(data) & (data > -50.0) & (data < 3000.0)
        nodata = ds.nodata
        if nodata is not None and math.isfinite(float(nodata)):
            valid &= np_mod.abs(data - float(nodata)) > 1e-4
        kept = data[valid]
        if kept.size:
            values.extend(kept.tolist())
    return values


def _sample_grid_from_datasets(
    datasets: list,
    xs_local,
    ys_local,
    origin_lat: float,
    origin_lon: float,
    np_mod,
    warp_transform,
    window_radius: int = 0,
):
    """Vectorized raster sampling onto a regular local ENU grid (ny x nx)."""
    cos_l = math.cos(math.radians(origin_lat))
    unit = math.pi * EARTH_R / 180.0
    ny, nx = len(ys_local), len(xs_local)
    xx, yy = np_mod.meshgrid(xs_local, ys_local)
    lons_flat = (origin_lon + xx / (unit * cos_l)).ravel()
    lats_flat = (origin_lat + yy / unit).ravel()

    out_flat = np_mod.full(lons_flat.shape, np_mod.nan, dtype=np_mod.float64)
    filled_flat = np_mod.zeros(lons_flat.shape, dtype=bool)
    crs_cache: dict[str, tuple] = {}
    rng = range(-window_radius, window_radius + 1)

    for ds in datasets:
        if np_mod.all(filled_flat):
            break
        crs_key = str(ds.crs) if ds.crs else "EPSG:4326"
        if crs_key not in crs_cache:
            if crs_key != "EPSG:4326":
                tx, ty = warp_transform("EPSG:4326", ds.crs, lons_flat.tolist(), lats_flat.tolist())
                crs_cache[crs_key] = (np_mod.asarray(tx, dtype=np_mod.float64), np_mod.asarray(ty, dtype=np_mod.float64))
            else:
                crs_cache[crs_key] = (lons_flat, lats_flat)
        x_crs, y_crs = crs_cache[crs_key]
        b = ds.bounds
        in_b = (~filled_flat) & (x_crs >= b.left) & (x_crs <= b.right) & (y_crs >= b.bottom) & (y_crs <= b.top)
        if not np_mod.any(in_b):
            continue
        idxs = np_mod.flatnonzero(in_b)
        cols_f, rows_f = (~ds.transform) * (x_crs[idxs], y_crs[idxs])
        cols = np_mod.clip(np_mod.floor(np_mod.asarray(cols_f, dtype=np_mod.float64)).astype(np_mod.int64), 0, ds.width - 1)
        rows = np_mod.clip(np_mod.floor(np_mod.asarray(rows_f, dtype=np_mod.float64)).astype(np_mod.int64), 0, ds.height - 1)

        band = ds.read(1, masked=True).astype(np_mod.float64).filled(np_mod.nan)
        valid_band = np_mod.isfinite(band) & (band > -50.0) & (band < 3000.0)
        nodata = ds.nodata
        if nodata is not None and math.isfinite(float(nodata)):
            valid_band &= np_mod.abs(band - float(nodata)) > 1e-4

        if window_radius > 0:
            band_clean = np_mod.where(valid_band, band, np_mod.nan)
            stack = np_mod.stack(
                [
                    band_clean[np_mod.clip(rows + dr, 0, ds.height - 1), np_mod.clip(cols + dc, 0, ds.width - 1)]
                    for dr in rng
                    for dc in rng
                ],
                axis=0,
            )
            any_v = np_mod.any(np_mod.isfinite(stack), axis=0)
            if np_mod.any(any_v):
                vals = np_mod.nanmedian(stack[:, any_v], axis=0)
                sel = idxs[any_v]
                out_flat[sel] = vals
                filled_flat[sel] = True
        else:
            ok = valid_band[rows, cols]
            if np_mod.any(ok):
                sel = idxs[ok]
                out_flat[sel] = band[rows[ok], cols[ok]]
                filled_flat[sel] = True

    return out_flat.reshape((ny, nx))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=pathlib.Path, default=DEFAULT_INPUT, help="Folder containing downloaded MASE ZIP/GeoTIFF files")
    ap.add_argument("--output", type=pathlib.Path, default=DEFAULT_OUTPUT, help="Output JSON path")
    ap.add_argument("--grid-output", type=pathlib.Path, default=DEFAULT_GRID_OUTPUT, help="Output gzipped DTM+CHM grid JSON path")
    ap.add_argument("--skip-grid", action="store_true", help="Skip generating lidar_dtm_grid.json.gz")
    args = ap.parse_args()

    try:
        import numpy as np
        import rasterio
        from rasterio.mask import mask as rasterio_mask
        from rasterio.warp import transform as warp_transform, transform_geom
        from shapely.geometry import Polygon, mapping
    except ImportError:
        print("ERRORE: rasterio/numpy/shapely mancanti nel .venv.")
        print("Installa con: .venv/bin/python3 -m pip install rasterio")
        return 2

    input_dir = args.input
    if not input_dir.exists():
        input_dir.mkdir(parents=True, exist_ok=True)
        print(f"[lidar] Cartella creata: {input_dir.relative_to(ROOT)}")
        print("[lidar] Scarica 'LiDAR DTM Mosaic (Grid 1x1)' e 'LiDAR DSM First Mosaic (Grid 1x1)' da:")
        print("        https://sim.mase.gov.it/portalediaccesso/mappe/#/viewer/new")
        print(f"[lidar] Copia lo ZIP o i file .tif dentro {input_dir.relative_to(ROOT)}/ e rilancia questo script.")
        return 1

    _extract_zips(input_dir)

    exts = {".tif", ".tiff", ".asc", ".img"}
    rasters = [p for p in sorted(input_dir.rglob("*")) if p.is_file() and p.suffix.lower() in exts]
    if not rasters:
        print(f"[lidar] Nessun file raster trovato in {input_dir.relative_to(ROOT)}/.")
        return 1

    dtm_candidates: list[tuple[int, pathlib.Path]] = []
    dsm_first_candidates: list[tuple[int, pathlib.Path]] = []
    dsm_last_candidates: list[tuple[int, pathlib.Path]] = []
    for p in rasters:
        kind, rank = _classify_raster(p)
        if kind == "dtm":
            dtm_candidates.append((rank, p))
        elif kind == "dsm_first":
            dsm_first_candidates.append((rank, p))
        elif kind == "dsm_last":
            dsm_last_candidates.append((rank, p))

    if dtm_candidates:
        best_dtm_rank = min(r for r, _ in dtm_candidates)
        dtm_paths = [p for r, p in dtm_candidates if r == best_dtm_rank]
    else:
        dtm_paths = []

    dsm_source = dsm_first_candidates or dsm_last_candidates
    if dsm_source:
        best_dsm_rank = min(r for r, _ in dsm_source)
        dsm_paths = [p for r, p in dsm_source if r == best_dsm_rank]
    else:
        dsm_paths = []

    if not dtm_paths or not dsm_paths:
        print(f"[lidar] Trovati DTM={len(dtm_paths)}, DSM={len(dsm_paths)}. Servono entrambi (DTM + DSM First).")
        return 1

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    campus = json.loads(CAMPUS_MAP_PATH.read_text(encoding="utf-8"))
    origin_lat = float(cfg["origin"]["lat"])
    origin_lon = float(cfg["origin"]["lon"])
    buildings = campus.get("buildings") or []

    dtm_ds = [rasterio.open(p) for p in dtm_paths]
    dsm_ds = [rasterio.open(p) for p in dsm_paths]
    try:
        if any(ds.crs is None for ds in (*dtm_ds, *dsm_ds)):
            raise ValueError("Missing raster CRS. Supply georeferenced tiles.")
        out_bldgs: dict[str, dict] = {}
        high_quality = 0
        stepped_quality = 0
        low_quality = 0
        for b in buildings:
            ring = b.get("ring") or []
            if len(ring) < 3:
                continue
            dtm_vals = _collect_samples_for_ring(dtm_ds, ring, origin_lat, origin_lon, transform_geom, rasterio_mask, np, Polygon, mapping)
            dsm_vals = _collect_samples_for_ring(dsm_ds, ring, origin_lat, origin_lon, transform_geom, rasterio_mask, np, Polygon, mapping)
            if len(dtm_vals) < 4 or len(dsm_vals) < 4:
                continue
            dtm_arr = np.asarray(dtm_vals, dtype=np.float64)
            dsm_arr = np.asarray(dsm_vals, dtype=np.float64)
            dtm_med = float(np.median(dtm_arr))
            dtm_min = float(np.percentile(dtm_arr, 10))
            dtm_max = float(np.percentile(dtm_arr, 90))
            dsm_med = float(np.median(dsm_arr))
            dsm_p75 = float(np.percentile(dsm_arr, 75))
            dsm_p90 = float(np.percentile(dsm_arr, 90))
            dsm_iqr = float(np.percentile(dsm_arr, 75) - np.percentile(dsm_arr, 25))
            h_m = round(dsm_med - dtm_med, 2)
            h_p75 = round(dsm_p75 - dtm_med, 2)
            is_high = len(dsm_vals) >= 12 and len(dtm_vals) >= 8 and dsm_iqr <= 3.5 and 2.5 <= h_m <= 45.0
            is_stepped = (not is_high) and len(dsm_vals) >= 40 and len(dtm_vals) >= 20 and dsm_iqr <= 8.5 and 3.0 <= h_m <= 45.0
            if is_high:
                quality = "high"
                high_quality += 1
            elif is_stepped:
                quality = "stepped"
                stepped_quality += 1
            else:
                quality = "low"
                low_quality += 1

            if quality == "high" and len(dsm_vals) >= 35 and dsm_iqr <= 0.75:
                roof_hint = "flat"
            elif quality == "stepped":
                roof_hint = "stepped"
            elif quality == "high" and dsm_iqr > 0.75:
                roof_hint = "pitched"
            else:
                roof_hint = "unknown"

            out_bldgs[b["id"]] = {
                "name": b.get("name", b["id"]),
                "dtm_median_m": round(dtm_med, 2),
                "dtm_min_m": round(dtm_min, 2),
                "dtm_max_m": round(dtm_max, 2),
                "dtm_pixels": len(dtm_vals),
                "dsm_median_m": round(dsm_med, 2),
                "dsm_p75_m": round(dsm_p75, 2),
                "dsm_p90_m": round(dsm_p90, 2),
                "dsm_iqr_m": round(dsm_iqr, 2),
                "dsm_pixels": len(dsm_vals),
                "height_m": h_m,
                "height_p75_m": h_p75,
                "quality": quality,
                "roof_hint": roof_hint,
            }

        grid_summary = None
        if not args.skip_grid:
            bbox = cfg["bbox"]
            cos_l = math.cos(math.radians(origin_lat))
            x_min = math.radians(float(bbox["west"]) - origin_lon) * EARTH_R * cos_l
            y_min = math.radians(float(bbox["south"]) - origin_lat) * EARTH_R
            x_max = math.radians(float(bbox["east"]) - origin_lon) * EARTH_R * cos_l
            y_max = math.radians(float(bbox["north"]) - origin_lat) * EARTH_R
            step = float(cfg["elevation"]["grid_step_m"])
            gx0 = math.floor(x_min / step) * step
            gy0 = math.floor(y_min / step) * step
            gx1 = math.ceil(x_max / step) * step
            gy1 = math.ceil(y_max / step) * step
            xs = np.arange(gx0, gx1 + 0.01, step)
            ys = np.arange(gy0, gy1 + 0.01, step)

            dtm_grid = _sample_grid_from_datasets(dtm_ds, xs, ys, origin_lat, origin_lon, np, warp_transform, window_radius=1)
            centers = _sample_grid_from_datasets(
                dtm_ds, xs[:-1] + step/2, ys[:-1] + step/2,
                origin_lat, origin_lon, np, warp_transform, window_radius=1,
            )
            dtm_valid = np.isfinite(dtm_grid)
            dtm_cov_pct = round(100.0 * float(np.sum(dtm_valid)) / max(1, dtm_grid.size), 2)
            values_cm = [
                [int(round(float(v) * 100.0)) if math.isfinite(float(v)) else None for v in row]
                for row in dtm_grid
            ]

            chm_step = 5.0
            chm_xs = np.arange(gx0, gx1 + 0.01, chm_step)
            chm_ys = np.arange(gy0, gy1 + 0.01, chm_step)
            dtm_5m = _sample_grid_from_datasets(dtm_ds, chm_xs, chm_ys, origin_lat, origin_lon, np, warp_transform, window_radius=0)
            dsm_5m = _sample_grid_from_datasets(dsm_ds, chm_xs, chm_ys, origin_lat, origin_lon, np, warp_transform, window_radius=0)
            chm_valid = np.isfinite(dtm_5m) & np.isfinite(dsm_5m)
            chm_cov_pct = round(100.0 * float(np.sum(chm_valid)) / max(1, chm_valid.size), 2)
            chm_m = np.where(chm_valid, np.clip(dsm_5m - dtm_5m, 0.0, 63.75), 0.0)
            chm_u8 = np.clip(np.rint(chm_m * 4.0), 0, 255).astype(np.uint8)
            chm_b64 = base64.b64encode(chm_u8.tobytes()).decode("ascii")

            grid_payload = {
                "schema_version": "1.0.0",
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "source": "MASE Geoportale Nazionale PST LiDAR",
                "license": "CC BY 4.0",
                "classification": "derived_lidar_mase",
                "origin": cfg["origin"],
                "bbox": bbox,
                "dtm": {
                    "x_min": round(gx0, 2),
                    "y_min": round(gy0, 2),
                    "step_m": step,
                    "nx": len(xs),
                    "ny": len(ys),
                    "coverage_pct": dtm_cov_pct,
                    "values_cm": values_cm,
                    "centers_cm": [
                        [round(float(v)*100) if np.isfinite(v) else None for v in row]
                        for row in centers
                    ],
                },
                "chm": {
                    "x_min": round(gx0, 2),
                    "y_min": round(gy0, 2),
                    "step_m": chm_step,
                    "nx": len(chm_xs),
                    "ny": len(chm_ys),
                    "scale_m": 0.25,
                    "coverage_pct": chm_cov_pct,
                    "data_b64": chm_b64,
                },
            }
            args.grid_output.parent.mkdir(parents=True, exist_ok=True)
            args.grid_output.write_bytes(gzip.compress(json.dumps(grid_payload, separators=(",", ":")).encode("utf-8"), compresslevel=9))
            grid_kb = args.grid_output.stat().st_size / 1024.0
            grid_summary = (dtm_cov_pct, chm_cov_pct, grid_kb)
    finally:
        for ds in (*dtm_ds, *dsm_ds):
            ds.close()

    report = {
        "schema_version": "1.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "MASE Geoportale Nazionale PST LiDAR",
        "license": "CC BY 4.0",
        "classification": "derived_lidar_mase",
        "rasters_used": {
            "dtm": [str(p.relative_to(ROOT)).replace("\\", "/") for p in dtm_paths],
            "dsm": [str(p.relative_to(ROOT)).replace("\\", "/") for p in dsm_paths],
        },
        "totals": {
            "buildings_total": len(buildings),
            "covered": len(out_bldgs),
            "high_quality": high_quality,
            "stepped_quality": stepped_quality,
            "low_quality": low_quality,
        },
        "buildings": out_bldgs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[lidar] Copertura: {len(out_bldgs)}/{len(buildings)} edifici ({high_quality} high, {stepped_quality} stepped, {low_quality} low) -> {args.output.relative_to(ROOT)}")
    if grid_summary is not None:
        print(f"[lidar] Griglia DTM {grid_summary[0]:.1f}% · CHM 5m {grid_summary[1]:.1f}% ({grid_summary[2]:.1f} KB) -> {args.grid_output.relative_to(ROOT)}")
    if not out_bldgs:
        print("[lidar] Nessun pixel valido sugli edifici UniCal: verifica che la strisciata PST copra Arcavacata.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
