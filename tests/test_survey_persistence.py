import unittest

from tools.survey_server import _normalize_annotations


class SurveyPersistence(unittest.TestCase):
    def test_keep_pose_and_suppression_before_any_drawing(self):
        views = {
            "NE": {"photo": "private.png", "pose": {"frame": {"frame_id": "a"}}},
            "NW": {"hiddenRegions": ["roof"]},
            "S": {"unposed": True},
            "E": {"photo": "empty.png"},
        }
        buildings = {"a": {"views": views}, "b": {"revisions": [{"dir": "S"}]}}
        saved = _normalize_annotations({"buildings": buildings})["buildings"]
        self.assertEqual(set(saved["a"]["views"]), {"NE", "NW", "S"})
        self.assertNotIn("photo", saved["a"]["views"]["NE"])
        self.assertEqual(saved["b"]["revisions"], buildings["b"]["revisions"])
