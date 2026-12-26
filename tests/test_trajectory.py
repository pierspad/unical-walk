"""OrbisCam alignment tests, including an optional full CPU COLMAP run."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from tools import orbis_fusion as fusion
from tools import orbis_trajectory as trajectory
from tools import orbis_video as video


class Trajectory(unittest.TestCase):
    def test_scale_from_acceleration(self):
        t = np.arange(0, 20, 0.25)
        stamps = np.arange(0, 20, 0.005)
        q = np.column_stack([stamps, np.tile([0, 0, 0, 1], (len(stamps), 1))])
        attitude = Slerp(stamps, Rotation.from_quat(q[:, 1:]))
        acc = np.column_stack(
            [-np.sin(stamps), -0.32 * np.cos(0.8 * stamps), np.full(len(stamps), 9.8)]
        )
        visual = (
            np.column_stack([np.sin(t) + t, 0.5 * np.cos(0.8 * t), np.zeros_like(t)])
            / 3
        )
        self.assertAlmostEqual(
            fusion.inertial_scale(
                t, visual, np.column_stack([stamps, acc]), attitude, q
            ),
            3,
            delta=0.05,
        )
        self.assertIsNone(
            fusion.inertial_scale(
                t, visual, np.column_stack([stamps, acc * 0]), attitude, q
            )
        )

    def test_offset(self):
        t = np.arange(0, 15, 0.25)
        gt = np.arange(-0.5, 16, 0.005)
        gyro = np.column_stack(
            [
                gt,
                np.zeros_like(gt),
                np.zeros_like(gt),
                1 + 0.6 * np.cos(3 * (gt - 0.135)),
            ]
        )
        cameras = Rotation.from_euler("z", (t + 0.2 * np.sin(3 * t))[:, None])
        self.assertAlmostEqual(fusion.synchronize(t, cameras, gyro), 0.135, delta=0.006)

    def test_gps_outlier_and_short_baseline(self):
        t = np.arange(21.0)
        points = np.column_stack((t, 0 * t, 0 * t))
        gps = np.column_stack((t, t * 2 / 111319.49, t * 0, t * 0 + 1))
        gps[8, 1] += 0.0009
        origin = {"lat": 0, "lon": 0}
        scale, yaw, _, rms, n = fusion.gps_fit(t, points, gps, origin)
        self.assertAlmostEqual(scale, 2, places=4)
        self.assertAlmostEqual(yaw.magnitude(), np.pi / 2, places=4)
        self.assertLess(rms, 0.01)
        self.assertEqual(n, 20)
        self.assertIsNone(fusion.gps_fit(t, points, gps[:5], origin))

    def test_pressure_requires_a_return(self):
        dz = np.r_[np.linspace(0, 7, 30), np.linspace(7, 0, 30)]
        self.assertAlmostEqual(fusion.barometric_scale(dz / 4, dz), 4)
        self.assertIsNone(fusion.barometric_scale(dz, dz / 10))
        self.assertIsNone(fusion.barometric_scale(np.arange(60), np.arange(60)))

    def test_raw_bias_and_magnetic_disturbance(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "gyro_raw.csv").write_text(
                "timestamp_ns,gx_rads,gy_rads,gz_rads,bx,by,bz\n"
                + "".join(f"{i * 10000000},1,2,3,.1,.2,.3\n" for i in range(10))
            )
            data = fusion.sensors(d, {"video_start_elapsed_ns": 0})
            np.testing.assert_allclose(data["gyro"][0, 1:], [0.9, 1.8, 2.7])
            data["mag"] = np.array([[0, 100, 100, 100]])
            t = np.arange(12.0)
            data["rotation"] = np.column_stack((t, np.tile([0, 0, 0, 1], (len(t), 1))))
            with self.assertRaises(ValueError):
                fusion.orientation(data, t, Rotation.identity(12), 90, {})

    @unittest.skipUnless(
        os.getenv("UNICAL_COLMAP_TEST"), "opt-in full CPU reconstruction"
    )
    def test_motion(self):
        import cv2

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(video, "ROOT", Path(tmp)),
        ):
            d = Path(tmp) / "walk"
            d.mkdir()
            rng = np.random.default_rng(42)
            out = cv2.VideoWriter(
                str(d / "video.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10, (800, 450)
            )
            self.assertTrue(out.isOpened())
            layers = []
            for z, y, h in [(25, 0, 180), (17, 180, 140), (11, 320, 130)]:
                tex = np.zeros((h, 4000, 3), np.uint8)
                for _ in range(5000):
                    c = rng.integers([0, 0], [4000, h])
                    cv2.circle(
                        tex,
                        tuple(c),
                        int(rng.integers(2, 10)),
                        rng.integers(0, 255, 3).tolist(),
                        -1,
                    )
                layers.append((z, y, h, tex))
            for i in range(141):
                im = np.zeros((450, 800, 3), np.uint8)
                for z, y, h, tex in layers:
                    x = round(640 * 0.17 * i / z)
                    im[y : y + h] = tex[:, x : x + 800]
                out.write(im)
            out.release()
            (d / "session_meta.json").write_text(
                json.dumps(
                    {
                        "pre_correction_array": [0, 0, 800, 450],
                        "factory_intrinsics_sensor_px": [640, 640, 400, 225, 0],
                        "video_start_elapsed_ns": 1000000000,
                        "sensor_orientation_deg": 0,
                    }
                )
            )
            (d / "video_pts.csv").write_text(
                "timestamp_us\n" + "".join(f"{i * 100000}\n" for i in range(141))
            )
            (d / "game_rotation.csv").write_text(
                "timestamp_ns,qx,qy,qz,qw\n"
                + "".join(
                    f"{1000000000 + i * 10000000},0.70710678,0,0,0.70710678\n"
                    for i in range(1401)
                )
            )
            (d / "gps.csv").write_text(
                "timestamp_ns,lat,lon,accuracy_m\n"
                + "".join(
                    f"{1000000000 + i * 1000000000},39.3622,{16.226 + 1.7 * i / (111319.49 * 0.773)},1.0\n"
                    for i in range(15)
                )
            )
            result = trajectory.reconstruct(d)
            self.assertEqual(result["reference"], "campus_xy")
            self.assertGreater(len(result["frames"]), 32)
            errors = [
                np.linalg.norm(np.array(r["center"]) - [r["index"] * 0.17, 0, 0])
                for r in result["frames"]
            ]
            print(
                "Synthetic registered frames",
                len(errors),
                "max position error (m)",
                max(errors),
            )
            self.assertLess(max(errors), 0.15)
            key = next(iter(video.sessions()))
            pose = video.request(
                {"session": key, "action": "posed", "height": 1.6, "seconds": 7}
            )
            self.assertEqual(pose["pts_us"], pose["pose"]["pts_us"])
            self.assertGreater(pose["pose"]["center"][2], 100)
            self.assertTrue(pose["image"].startswith("data:image/jpeg;"))
            tracked = video.request(
                {
                    "session": key,
                    "action": "track-posed",
                    "height": 1.6,
                    "index": pose["index"],
                    "pts_us": pose["pts_us"],
                    "lens": pose["lens"],
                    "polygon": [[0.4, 0.05], [0.88, 0.05], [0.88, 0.35], [0.4, 0.35]],
                }
            )
            self.assertGreater(tracked["index"], pose["index"])
            self.assertEqual(tracked["pose"]["pts_us"], tracked["pts_us"])
            self.assertGreater(tracked["pose"]["center"][0], pose["pose"]["center"][0])
            self.assertTrue(tracked["polygons"])
