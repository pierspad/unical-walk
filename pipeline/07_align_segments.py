#!/usr/bin/env python3
"""07 — Progressive multi-segment alignment (Umeyama similarity + optional Open3D ICP).

Aligns reconstructed local segment coordinates (estimated) to observed campus ENU anchors
(GPS probes, AprilTag shared IDs, or manual metric correspondences), keeping observed
anchors strictly distinct from estimated transforms and reporting per-anchor RMSE in metres.

Usage:
  .venv/bin/python3 pipeline/07_align_segments.py \
      --correspondences data/pipeline_runs/demacs_pilot/anchors.json \
      --out data/pipeline_runs/demacs_pilot/alignment.json
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


def umeyama_similarity(src: np.ndarray, dst: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Compute s, R, t minimizing || s * (R @ src_i) + t - dst_i ||^2."""
    assert src.shape == dst.shape and src.shape[1] == 3 and src.shape[0] >= 3
    mu_s = src.mean(axis=0)
    mu_d = dst.mean(axis=0)
    sc = src - mu_s
    dc = dst - mu_d
    cov = (dc.T @ sc) / src.shape[0]
    U, D, Vt = np.linalg.svd(cov)
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[2, 2] = -1.0
    R = U @ S @ Vt
    var_s = float(np.mean(np.sum(sc * sc, axis=1)))
    scale = float(np.trace(np.diag(D) @ S) / var_s) if var_s > 1e-12 else 1.0
    t = mu_d - scale * (R @ mu_s)
    return scale, R, t


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--correspondences", type=Path, required=True, help="JSON with list of {id, observed_enu_m:[x,y,z], estimated_local:[x,y,z]}")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    if not args.correspondences.is_file():
        print(f"ERROR: correspondences file not found: {args.correspondences}")
        return 1

    data = json.loads(args.correspondences.read_text(encoding="utf-8"))
    pairs = data.get("anchors", [])
    if len(pairs) < 3:
        print("ERROR: need at least 3 non-collinear anchor correspondences for 3D similarity alignment.")
        return 1

    src = np.array([p["estimated_local"] for p in pairs], dtype=np.float64)
    dst = np.array([p["observed_enu_m"] for p in pairs], dtype=np.float64)
    scale, R, t = umeyama_similarity(src, dst)
    aligned = (scale * (R @ src.T)).T + t
    errs = np.linalg.norm(aligned - dst, axis=1)
    rmse = float(np.sqrt(np.mean(errs * errs)))

    mat = np.eye(4)
    mat[:3, :3] = scale * R
    mat[:3, 3] = t

    report = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "classification": {
            "observed_anchors": "anchors[].observed_enu_m (misurazioni/GPS/AprilTag)",
            "estimated_transform": "transform_4x4, scale, rotation_matrix, translation_m",
        },
        "anchors_count": len(pairs),
        "scale": round(scale, 6),
        "rotation_matrix": [[round(float(v), 7) for v in row] for row in R],
        "translation_m": [round(float(v), 5) for v in t],
        "transform_4x4": [[round(float(v), 7) for v in row] for row in mat],
        "rmse_m": round(rmse, 4),
        "max_error_m": round(float(errs.max()), 4),
        "per_anchor": [
            {
                "id": p.get("id", f"anchor_{i}"),
                "observed_enu_m": p["observed_enu_m"],
                "estimated_local": p["estimated_local"],
                "error_m": round(float(errs[i]), 4),
            }
            for i, p in enumerate(pairs)
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[07] Aligned {len(pairs)} anchors: scale={scale:.5f}, RMSE={rmse:.3f} m -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
