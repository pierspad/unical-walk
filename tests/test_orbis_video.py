import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import orbis_video as video

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None


@unittest.skipUnless(cv2, "OpenCV required for video tracking")
class OrbisVideo(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        scope = patch.object(video, "ROOT", root)
        scope.start()
        self.addCleanup(scope.stop)
        self.folder = root / "walk"
        self.folder.mkdir()
        (self.folder / "session_meta.json").write_text(
            '{"video_start_elapsed_ns":1000000000}'
        )
        (self.folder / "video_pts.csv").write_text(
            "timestamp_us\n" + "".join(f"{i * 100000}\n" for i in range(21))
        )
        self.wall = np.float32([[100, 65], [410, 65], [410, 295], [100, 295]])
        self.size = np.array([640, 360])
        self.base = np.zeros((360, 640, 3), np.uint8)
        self.base[65:296, 100:411] = 255
        texture = np.random.default_rng(42).integers(
            0, 255, (205, 285, 3), dtype=np.uint8
        )
        self.base[78:283, 113:398] = cv2.GaussianBlur(texture, (5, 5), 0)

    def write(self, moving):
        out = cv2.VideoWriter(
            str(self.folder / "video.mp4"),
            cv2.VideoWriter_fourcc(*"mp4v"),
            10,
            (640, 360),
        )
        self.assertTrue(out.isOpened())
        for i in range(21):
            matrix = cv2.getPerspectiveTransform(
                self.wall, self.expected(i if moving else 0)
            )
            out.write(cv2.warpPerspective(self.base, matrix, (640, 360)))
        out.release()
        self.session = next(iter(video.sessions()))

    def expected(self, i):
        return self.wall + i * np.float32([[4, 1], [5, 0], [4, -1], [3, 0]])

    def track(self):
        return video.request(
            {
                "session": self.session,
                "index": 0,
                "pts_us": 0,
                "polygon": (self.wall / self.size).tolist(),
            }
        )

    def test_perspective_and_timeline(self):
        self.write(True)
        frame = video.request({"session": self.session, "index": 4})
        self.assertTrue(frame["polygons"])
        self.assertTrue(4 <= frame["index"] <= 16)
        answer = self.track()
        self.assertGreater(answer["index"], 8)
        self.assertEqual(answer["pts_us"], answer["index"] * 100000)
        error = np.linalg.norm(
            np.array(answer["polygons"][0]) * self.size
            - self.expected(answer["index"]),
            axis=1,
        )
        self.assertLess(error.max(), 2)

    def test_still_and_bad_pts(self):
        self.write(False)
        with self.assertRaisesRegex(ValueError, "Nessuna nuova"):
            self.track()
        with self.assertRaises(ValueError):
            video.request(
                {"session": self.session, "index": 0, "pts_us": 50, "polygon": []}
            )
        with self.assertRaises(ValueError):
            video.request({"session": "../walk"})
        gray = cv2.cvtColor(self.base, cv2.COLOR_BGR2GRAY)
        self.assertIsNone(video.follow(gray, np.zeros_like(gray), self.wall))
