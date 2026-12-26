"""Private trajectory cache and asynchronous Studio worker. Never publish raw tracks."""

import argparse
import hashlib
import json
import tempfile
import threading
from pathlib import Path

if __package__:
    from . import orbis_fusion as fusion
    from . import orbis_sfm as sfm
    from . import orbis_video as video
else:
    import orbis_fusion as fusion
    import orbis_sfm as sfm
    import orbis_video as video

JOBS = {}
MUTEX = threading.Lock()


def cache(path):
    stamp = hashlib.sha256(b"orbis-track-v1")
    for p in sorted(path.iterdir()):
        if not p.is_symlink() and (
            p.suffix == ".csv" or p.name in ("session_meta.json", "video.mp4")
        ):
            stat = p.stat()
            stamp.update(f"{p.name}:{stat.st_size}:{stat.st_mtime_ns}".encode())
    return path / (".trajectory-" + stamp.hexdigest()[:16] + ".json")


def reconstruct(path, progress=print):
    import cv2
    import numpy as np

    target = cache(path)
    if target.is_file() and not target.is_symlink():
        return json.loads(target.read_text())
    meta = json.loads((path / "session_meta.json").read_text())
    if meta.get("lens_facing", 1) != 1:
        raise ValueError("Usa la fotocamera posteriore per la traiettoria")
    pts = video.timeline(path)
    progress("Controllo sensori e dettaglio visivo")
    data = fusion.sensors(path, meta)
    if len(data["game_rotation"]) < 8 and len(data["rotation"]) < 8:
        raise ValueError("Manca un flusso di orientamento utilizzabile")
    with tempfile.TemporaryDirectory(dir=path, prefix=".sfm-") as tmp:
        work = Path(tmp).resolve()
        images = work / "images"
        images.mkdir()
        chosen, angle, shape, focal = sfm.select(path, pts, meta, images, progress)
        detector = cv2.ORB_create(nfeatures=300)
        sample = np.linspace(0, len(chosen) - 1, min(len(chosen), 15), dtype=int)
        counts = [
            len(
                detector.detect(
                    cv2.imread(str(images / f"{chosen[i]:09}.jpg"), 0), None
                )
            )
            for i in sample
        ]
        if max(counts) < 35:
            raise ValueError(
                "Troppi pochi dettagli visivi. Riprendi superfici illuminate e riconoscibili."
            )
        poses, lens = sfm.run_mapper(work, shape, focal, progress)
        progress("Allineamento GPS e inerziale")
        result = fusion.fuse(poses, pts, data, angle)
        result.update(
            schema="orbis-trajectory-v1",
            lens=lens,
            selected=len(chosen),
            camera_orientation_deg=data["sensor_orientation"],
            display_rotation_deg=angle,
        )
        if target != cache(path):
            raise ValueError("La sessione è cambiata durante il calcolo")
        out = work / "result.json"
        out.write_text(json.dumps(result, allow_nan=False))
        out.replace(target)
        return result


def summary(result):
    rows = result["frames"]
    start = rows[0]["center"]
    xy = [
        [round(r["center"][0] - start[0], 3), round(r["center"][1] - start[1], 3)]
        for r in rows
    ]
    return {
        "preview": xy[:: max(1, len(xy) // 400)] + [xy[-1]],
        "state": "done",
        "reference": result["reference"],
        "source": result["source"],
        "count": len(rows),
        "selected": result["selected"],
        "start": rows[0]["pts_us"],
        "end": rows[-1]["pts_us"],
        "diagnostics": result["diagnostics"],
    }


def worker(path, key):
    def progress(label):
        JOBS[key] = {"state": "busy", "message": label}

    try:
        JOBS[key] = summary(reconstruct(path, progress))
    except ValueError as exc:
        JOBS[key] = {"state": "failed", "message": str(exc)}
    except Exception:  # noqa: BLE001 - always release the single background job slot
        import traceback

        traceback.print_exc()
        JOBS[key] = {
            "state": "failed",
            "message": "Errore di ricostruzione. Controlla COLMAP e i dati della sessione.",
        }


def posed(path, result, body):
    import base64
    import gzip

    import cv2

    if result["reference"] != "campus_xy":
        raise ValueError("Traiettoria relativa senza posizione GPS affidabile")
    # DTM is valid only when explicitly tied to a ground-level camera height.
    height = float(body["height"])
    absolute = body.get("absolute") is True
    if absolute:
        if not 100 <= height <= 450:
            raise ValueError("Controlla la quota assoluta della camera sul campus")
        ground = 0.0
    else:
        if not 0.2 <= height <= 3:
            raise ValueError("Controlla l’altezza iniziale della fotocamera")
        with gzip.open(fusion.GROUND) as f:
            ground = fusion.terrain(
                json.load(f)["dtm"], result["frames"][0]["center"][:2]
            )
        if ground is None:
            raise ValueError("Primo punto fuori dalla copertura del DTM del campus")
    pts = video.timeline(path)
    lens = result["lens"]
    if body["action"] == "track-posed":
        registered = {r["index"]: r for r in result["frames"]}
        if body.get("lens") != lens or body["index"] not in registered:
            raise ValueError(
                "Calibrazione diversa. Riapri la vista con la posa aggiornata."
            )
        with video.LOCK:
            still = video.analyze(path, pts, body, registered)
        frame = registered[still["index"]]
    else:
        stamp = pts[0] + float(body["seconds"]) * 1e6
        frame = min(result["frames"], key=lambda r: abs(r["pts_us"] - stamp))
        if abs(frame["pts_us"] - stamp) > 1000000:
            raise ValueError(
                "Nessuna posa entro un secondo. Scegli un istante del tratto ricostruito."
            )
        i = frame["index"]
        _, image, gray = next(video.frames(path, pts, i, i, lens))
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 94])
        if not ok:
            raise ValueError("Errore di codifica")
        still = {
            "polygons": video.outlines(gray),
            "image": "data:image/jpeg;base64," + base64.b64encode(encoded).decode(),
        }
    index = frame["index"]
    if pts[index] != frame["pts_us"]:
        raise ValueError("Timeline modificata")
    x, y, z = frame["center"]
    pose = {
        **lens,
        **frame,
        "schema": "unical-frame-v1",
        "frame_id": f"orb_{body['session']}_{index}",
        "center": [x, y, z + ground + height],
    }
    return {
        "index": index,
        "pts_us": pts[index],
        "pose": pose,
        "lens": lens,
        "height": height,
        "absolute": absolute,
        **still,
    }


def request(path, body):
    key = cache(path)
    action = body["action"]
    if key.is_file() and not key.is_symlink():
        result = json.loads(key.read_text())
        if action in ("posed", "track-posed"):
            return posed(path, result, body)
        return summary(result)
    if action in ("posed", "track-posed"):
        raise ValueError("Calcola prima la traiettoria")
    with MUTEX:
        if action == "trajectory" and JOBS.get(key, {}).get("state") != "busy":
            if any(j["state"] == "busy" for j in JOBS.values()):
                raise ValueError("Un’altra sessione è già in elaborazione")
            JOBS[key] = {"state": "busy", "message": "Avvio ricostruzione"}
            threading.Thread(target=worker, args=(path, key), daemon=True).start()
        return JOBS.get(key, {"state": "idle"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    folder = parser.parse_args().session.resolve()
    try:
        print(json.dumps(summary(reconstruct(folder)), indent=2))
        print(cache(folder))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
