"""Decode OrbisCam keyframes in PTS order and run CPU COLMAP on a fresh workspace."""

import csv
import os
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

if __package__:
    from . import orbis_video
else:
    import orbis_video


def camera_info(path, meta):
    cap = cv2.VideoCapture(str(path / "video.mp4"), cv2.CAP_FFMPEG)
    try:
        rotation = int(cap.get(cv2.CAP_PROP_ORIENTATION_META)) % 360
    finally:
        cap.release()
    crop = meta.get("pre_correction_array")
    intrinsics = meta.get("factory_intrinsics_sensor_px")
    timing = {}
    camera = path / "frame_timestamps.csv"
    if camera.is_file() and not camera.is_symlink():
        with camera.open() as f:
            first = None
            for row in csv.DictReader(f):
                vals = [
                    row.get(k)
                    for k in ("crop_left", "crop_top", "crop_right", "crop_bottom")
                ]
                if all(vals):
                    rect = list(map(int, vals))
                    if first and first != rect:
                        raise ValueError(
                            "Ritaglio variabile. Usa una ripresa a zoom fisso."
                        )
                    first = crop = rect
                if row.get("eis_mode") not in ("0", "", None):
                    raise ValueError(
                        "Stabilizzazione elettronica attiva. Usa il profilo SfM."
                    )
                if meta.get("camera_clock") == "elapsed_realtime":
                    stamp = int(row["timestamp_ns"]) - meta["video_start_elapsed_ns"]
                    smear = int(row.get("exposure_ns") or 0) + int(
                        row.get("rolling_shutter_skew_ns") or 0
                    )
                    timing[stamp // 50000000] = smear * 1e-9
    focal = None
    if crop and intrinsics and min(intrinsics[:2]) > 0:
        focal = np.mean(intrinsics[:2]) / max(crop[2] - crop[0], crop[3] - crop[1])
    return rotation, focal, timing


def select(path, pts, meta, folder, progress):
    rotation, focal, timing = camera_info(path, meta)
    gyro = orbis_video.gyro_samples(path)
    chosen = []

    def write_best(candidate):
        if candidate is None:
            return
        _, index, frame = candidate
        if not cv2.imwrite(
            str(folder / f"{index:09}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 96]
        ):
            raise ValueError("Impossibile scrivere i fotogrammi")
        chosen.append(index)

    best = None
    last_bin = -1
    # Prefer low motion blur and low rolling-shutter displacement in each window.
    for i, img, gray in orbis_video.frames(path, pts, 0, len(pts) - 1):
        window = (pts[i] - pts[0]) // 333333
        if window != last_bin:
            write_best(best)
            best = None
            last_bin = window
        if window % 15 == 0 and best is None:
            progress(f"Scelta fotogrammi · {round(100 * i / len(pts))}%")
        bucket = (pts[i] - pts[0]) // 50000
        rate = gyro.get(bucket, 0)
        sharp = float(cv2.Laplacian(gray, cv2.CV_32F).var())
        score = np.log1p(sharp) / (1 + (rate * (timing.get(bucket, 0.03)) * 30) ** 2)
        if best is None or score > best[0]:
            best = score, i, img
    write_best(best)
    if len(chosen) < 8:
        raise ValueError("Video troppo breve per ricostruire la traiettoria")
    h, w = gray.shape
    if focal is not None:
        focal *= max(h, w)
    return chosen, rotation, (w, h), focal


def run_mapper(work, shape, focal, progress):
    exe = shutil.which("colmap")
    if not exe:
        raise ValueError("Installa COLMAP per ricostruire la traiettoria")
    images, db, sparse = work / "images", work / "db.sqlite", work / "sparse"
    sparse.mkdir()
    threads = str(min(8, os.cpu_count() or 2))

    def run(task, *args):
        with (work / "colmap.log").open("a") as log:
            rc = subprocess.run(
                [exe, task, *map(str, args)],
                cwd=work,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=3600,
                check=False,
            )
        if rc.returncode:
            raise ValueError(
                "COLMAP · "
                + task
                + " non riuscito. Controlla la sovrapposizione e la parallasse."
            )

    help_text = subprocess.check_output(
        [exe, "feature_extractor", "-h"], stderr=subprocess.STDOUT, text=True
    )
    prefix = "Feature" if "FeatureExtraction.use_gpu" in help_text else "Sift"
    w, h = shape
    calibration = (
        ["--ImageReader.camera_params", f"{focal},{w / 2},{h / 2},0"] if focal else []
    )
    progress("COLMAP · dettagli visivi")
    run(
        "feature_extractor",
        "--database_path",
        db,
        "--image_path",
        images,
        "--ImageReader.single_camera",
        1,
        "--ImageReader.camera_model",
        "SIMPLE_RADIAL",
        f"--{prefix}Extraction.use_gpu",
        0,
        f"--{prefix}Extraction.num_threads",
        threads,
        *calibration,
    )
    progress("COLMAP · corrispondenze tra viste")
    run(
        "sequential_matcher",
        "--database_path",
        db,
        f"--{prefix}Matching.use_gpu",
        0,
        f"--{prefix}Matching.num_threads",
        threads,
        "--SequentialMatching.overlap",
        10,
    )
    progress("COLMAP · posizioni e ottimizzazione congiunta")
    run(
        "mapper",
        "--database_path",
        db,
        "--image_path",
        images,
        "--output_path",
        sparse,
        "--Mapper.num_threads",
        threads,
        "--Mapper.ba_refine_focal_length",
        int(not focal),
        "--Mapper.min_model_size",
        8,
        "--Mapper.init_min_tri_angle",
        8,
    )
    models = []
    for folder in sparse.iterdir():
        if not (folder / "images.bin").exists():
            continue
        run(
            "model_converter",
            "--input_path",
            folder,
            "--output_path",
            folder,
            "--output_type",
            "TXT",
        )
        models.append(read_model(folder))
    if not models:
        raise ValueError("Nessuna sequenza con parallasse sufficiente")
    return max(models, key=lambda m: len(m[0]))


def read_model(folder):
    def records(name):
        with (folder / name).open() as f:
            for line in f:
                if not line.startswith("#"):
                    yield line.split()

    _, model, w, h, f, cx, cy, k = next(records("cameras.txt"))
    if model != "SIMPLE_RADIAL":
        raise ValueError("Modello di camera non supportato")
    lens = {
        "width": int(w),
        "height": int(h),
        "fx": float(f),
        "fy": float(f),
        "cx": float(cx),
        "cy": float(cy),
        "k": float(k),
    }
    if not 0.25 < float(f) / max(int(w), int(h)) < 3 or abs(float(k)) > 0.4:
        raise ValueError("Intrinseci instabili. Controlla la calibrazione.")
    errors = {r[0]: float(r[7]) for r in records("points3D.txt")}
    poses = []
    rows = records("images.txt")
    for row in rows:
        obs = next(rows)
        ids = [p for p in obs[2::3] if p in errors]
        if len(ids) < 25:
            continue
        residual = float(np.median([errors[p] for p in ids]))
        if residual > 2:
            continue
        q = np.array(row[1:5], float)
        rotation = Rotation.from_quat(np.roll(q, -1)).as_matrix().T
        center = -rotation @ np.array(row[5:8], float)
        poses.append((int(Path(row[9]).stem), center, rotation, len(ids), residual))
    return sorted(poses), lens
