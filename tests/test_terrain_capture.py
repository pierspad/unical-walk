import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np
from shapely.geometry import box

from tools.terrain_mesh import sample
from tools.campus_surfaces import terrain_cells, drape

spec = importlib.util.spec_from_file_location("audit", Path(__file__).parents[1]/"pipeline/01_audit_dataset.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class TerrainCaptureTests(unittest.TestCase):
    def test_refined_surface_matches_mesh_at_clipping_edges(self):
        z = np.array([[1., 2., 4.], [3., 6., 0.]])
        centers = np.array([[2., np.nan]])
        cells = terrain_cells(0, 0, 10, z, centers)
        self.assertEqual(len(cells), 6)
        self.assertEqual(sample(z, [[2, None]], .5, .5), 2)
        self.assertEqual(sample(z, [[2, None]], 1, .5), 4)
        triangles = drape(box(1,2,18,8), 0, 0, 10, z, .1, cells, centers)
        self.assertTrue(triangles)
        for triangle in triangles:
            for x, y, h in triangle:
                self.assertAlmostEqual(sample(z, [[2, None]], x/10, y/10)+.1, h, places=3)

    def test_recent_boot_nanoseconds_and_legacy_pull(self):
        with tempfile.TemporaryDirectory() as temp:
            audit.ROOT = Path(temp)
            cap = audit.ROOT/"data/captures"
            d = cap/"orbiscam_sessions/one"
            d.mkdir(parents=True)
            (cap/".orbiscam_calib").mkdir()
            (d/"frame_timestamps.csv").write_text("timestamp_ns,iso\n1000000000,50\ninvalid,50\n1010000000,50\n")
            result = audit.audit_android_captures()
            self.assertEqual(result["sessions_count"], 1)
            log = result["sessions"][0]["csv_logs"][0]
            self.assertEqual(log["estimated_rate_hz"], 100)
            self.assertEqual(log["invalid_timestamps"], 1)
            self.assertEqual(log["max_gap_ms"], 10)
