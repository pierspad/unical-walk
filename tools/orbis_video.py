"""Private, read-only OrbisCam frame selection and planar tracking for Studio."""

import base64
import csv
import hashlib
import itertools
import json
import math
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data/captures"
LOCK = threading.Lock()


def sessions():
    found = {}
    if ROOT.is_dir():
        for path in sorted(ROOT.iterdir(), reverse=True):
            if path.name.startswith(".") or path.is_symlink() or not path.is_dir():
                continue
            files = [
                path / f for f in ("video.mp4", "video_pts.csv", "session_meta.json")
            ]
            if not all(f.is_file() and not f.is_symlink() for f in files):
                continue
            # Stable across adb pulls that reset file modification times.
            fingerprint = path.name + str([f.stat().st_size for f in files])
            with files[0].open("rb") as mp4:
                fingerprint += hashlib.sha256(mp4.read(65536)).hexdigest()
            found[hashlib.sha256(fingerprint.encode()).hexdigest()[:24]] = path
    return found


def timeline(path):
    with (path / "video_pts.csv").open() as f:
        pts = sorted(int(r["timestamp_us"]) for r in csv.DictReader(f))
    if not pts or any(b <= a for a, b in itertools.pairwise(pts)):
        raise ValueError("Timeline OrbisCam non valida")
    return pts


def gyro_samples(path):
    # Gyroscope magnitude is independent of the display rotation.
    gyro = path / "gyro.csv"
    if gyro.is_symlink() or not gyro.is_file():
        return {}
    meta = json.loads((path / "session_meta.json").read_text())
    start = meta.get("video_start_elapsed_ns")
    if not start:
        return {}
    rates = {}
    with gyro.open() as f:
        for r in csv.DictReader(f):
            bucket = (int(r["timestamp_ns"]) - start) // 50000000
            speed = math.hypot(
                *(float(r[k]) for k in ("gx_rads", "gy_rads", "gz_rads"))
            )
            rates[bucket] = max(speed, rates.get(bucket, 0))
    return rates


def frames(path, pts, start, end, lens=None, required=()):
    from bisect import bisect_left

    import cv2

    cap = cv2.VideoCapture(str(path / "video.mp4"), cv2.CAP_FFMPEG)
    try:
        if not cap.isOpened() or int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) != len(pts):
            raise ValueError("Video e numero di fotogrammi non corrispondono")
        cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
        if start:
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0, (pts[start] - pts[0]) / 1000 - 200))
        last = None
        # Match decoded PTS, never camera callback indices or nominal fps.
        for _ in range(end - start + 1000):
            if not cap.grab():
                break
            stamp = round(cap.get(cv2.CAP_PROP_POS_MSEC) * 1000) + pts[0]
            i = bisect_left(pts, stamp - 1000)
            if i >= len(pts) or abs(pts[i] - stamp) > 1000:
                raise ValueError("Timestamp MP4 incoerente con video_pts.csv")
            if i < start:
                continue
            if last is None and i != start:
                raise ValueError("Impossibile ritrovare il fotogramma iniziale")
            if i > end:
                break
            if (
                last is not None
                and pts[i] - last < 90000
                and i != end
                and i not in required
            ):
                continue
            ok, image = cap.retrieve()
            if not ok:
                raise ValueError("Fotogramma non decodificabile")
            h, w = image.shape[:2]
            scale = min(1, 1440 / max(w, h))
            image = cv2.resize(
                image,
                (round(w * scale), round(h * scale)),
                interpolation=cv2.INTER_AREA,
            )
            if lens:
                import numpy as np

                if image.shape[:2] != (lens["height"], lens["width"]):
                    raise ValueError("Dimensioni del fotogramma cambiate")
                matrix = np.array(
                    [
                        [lens["fx"], 0, lens["cx"] - 0.5],
                        [0, lens["fy"], lens["cy"] - 0.5],
                        [0, 0, 1.0],
                    ],
                    float,
                )
                image = cv2.undistort(
                    image, matrix, np.array([lens["k"], 0.0, 0.0, 0.0])
                )
            last = pts[i]
            yield i, image, cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            if i == end:
                break
    finally:
        cap.release()


def outlines(gray):
    """Suggest large, distinct closed quadrilaterals without assigning semantics."""
    import cv2
    import numpy as np

    h, w = gray.shape
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 45, 130)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    result = []
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:100]:
        if cv2.contourArea(c) < 0.008 * w * h:
            break
        q = cv2.approxPolyDP(c, 0.025 * cv2.arcLength(c, True), True)
        if len(q) != 4 or not cv2.isContourConvex(q):
            continue
        area = cv2.contourArea(q)
        if area > 0.9 * w * h or any(
            cv2.intersectConvexConvex(p, q)[0] > 0.8 * area for p in result
        ):
            continue
        result.append(q)
        if len(result) == 8:
            break
    return [(q[:, 0] / [w, h]).round(6).tolist() for q in result]


def follow(previous, current, polygon):
    """Track texture inside one plane. Reject drift, thin support and folds."""
    import cv2
    import numpy as np

    mask = np.zeros_like(previous)
    cv2.fillPoly(mask, [np.int32(polygon)], 255)
    pts = cv2.goodFeaturesToTrack(previous, 250, 0.01, 6, mask=mask, blockSize=5)
    if pts is None or len(pts) < 12:
        return None
    opts = {"winSize": (21, 21), "maxLevel": 3}
    new, ok, err = cv2.calcOpticalFlowPyrLK(previous, current, pts, None, **opts)
    back, valid, _ = cv2.calcOpticalFlowPyrLK(current, previous, new, None, **opts)
    keep = (
        (ok[:, 0] > 0)
        & (valid[:, 0] > 0)
        & (err[:, 0] < 24)
        & (np.linalg.norm(back - pts, axis=2)[:, 0] < 1.2)
    )
    a, b = pts[keep], new[keep]
    if len(a) < 12 or len(a) < len(pts) * 0.45:
        return None
    matrix, good = cv2.findHomography(a, b, cv2.RANSAC, 2.0)
    if matrix is None or good.sum() < 10 or good.mean() < 0.7:
        return None
    support = a[good[:, 0] > 0]
    area = cv2.contourArea(polygon, oriented=True)
    if cv2.contourArea(cv2.convexHull(support)) < 0.18 * abs(area):
        return None
    moved = cv2.perspectiveTransform(polygon[:, None], matrix)[:, 0]
    h, w = current.shape
    ratio = cv2.contourArea(moved, oriented=True) / area
    if not 0.65 < ratio < 1.55 or not np.all((moved >= 0) & (moved < [w, h])):
        return None
    if cv2.isContourConvex(polygon) and not cv2.isContourConvex(moved):
        return None
    return moved, int(good.sum())


def analyze(path, pts, body, registered=None):
    from bisect import bisect_right

    import cv2
    import numpy as np

    track = body.get("polygon") is not None
    if not track and "seconds" in body:
        stamp = pts[0] + round(float(body["seconds"]) * 1e6)
        start = bisect_right(pts, stamp) - 1
        if stamp > pts[-1]:
            raise ValueError("Tempo fuori dal video")
    else:
        start = int(body.get("index", 0))
    if not 0 <= start < len(pts) or (track and pts[start] != body.get("pts_us")):
        raise ValueError("Fotogramma iniziale non valido")
    stop = pts[start] + (6000000 if track else 1200000)
    end = bisect_right(pts, stop) - 1
    gyro = gyro_samples(path)
    best = previous = None
    support = None
    for i, image, gray in frames(
        path, pts, start, end, body.get("lens"), registered or ()
    ):
        h, w = gray.shape
        if track:
            if previous is None:
                seed = np.asarray(body["polygon"], dtype=np.float32)
                if (
                    seed.ndim != 2
                    or seed.shape[1] != 2
                    or not 3 <= len(seed) <= 128
                    or not np.all((seed >= 0) & (seed <= 1))
                ):
                    raise ValueError("Contorno non valido")
                seed *= [w, h]
                if cv2.contourArea(seed) < 400:
                    raise ValueError("Seleziona un’area più grande")
                initial = previous = gray
                polygon = seed
                continue
            step = follow(previous, gray, polygon)
            if step is None:
                break
            polygon, support = step
            previous = gray
            distance = np.median(np.linalg.norm(polygon - seed, axis=1)) / max(w, h)
            if distance < 0.025 or (registered is not None and i not in registered):
                continue
            # Verify against the original texture to prevent incremental drift.
            direct = follow(initial, gray, seed)
            if (
                direct is None
                or np.max(np.linalg.norm(direct[0] - polygon, axis=1)) > 5
            ):
                continue
            polygon, support = direct
        else:
            distance = 1
        sharp = cv2.Laplacian(gray, cv2.CV_32F).var()
        rate = gyro.get((pts[i] - pts[0]) // 50000)
        score = math.log1p(sharp) * min(distance, 0.18) / (1 + (rate or 0) ** 2)
        if best is None or score > best[0]:
            best = (
                score,
                i,
                image,
                gray,
                rate,
                polygon.copy() if track else None,
                support,
            )
    if best is None:
        raise ValueError(
            "Nessuna nuova vista affidabile. Prova un muro con più dettagli o un altro istante."
        )
    _, i, image, gray, rate, poly, support = best
    ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 94])
    if not ok:
        raise ValueError("Errore di codifica")
    return {
        "index": i,
        "pts_us": pts[i],
        "gyro": rate,
        "support": support,
        "polygons": [(poly / [w, h]).round(6).tolist()] if track else outlines(gray),
        "image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode(),
    }


def request(body):
    paths = sessions()
    if body.get("action") == "list":
        return {
            "sessions": [{"id": key, "name": path.name} for key, path in paths.items()]
        }
    path = paths.get(body.get("session"))
    if not path:
        raise ValueError("Sessione assente o modificata")
    if body.get("action") in (
        "trajectory",
        "trajectory-status",
        "posed",
        "track-posed",
    ):
        if __package__:
            from . import orbis_trajectory
        else:
            import orbis_trajectory
        return orbis_trajectory.request(path, body)
    pts = timeline(path)
    if body.get("action") == "info":
        return {"count": len(pts), "duration": (pts[-1] - pts[0]) / 1e6}
    with LOCK:
        return analyze(path, pts, body)
