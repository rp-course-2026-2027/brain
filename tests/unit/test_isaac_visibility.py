"""Contract checks for the Isaac dataset's vertical exposure labels."""

import unittest

import numpy as np
from isaac_visibility import camera_occlusion, vertical_occlusion


class TopLayerTests(unittest.TestCase):
    def test_lower_object_hidden_by_identical_object_above(self):
        axes = np.diag([0.04, 0.04, 0.03])
        result = vertical_occlusion(
            [(1, [0, 0, 0.04], axes), (2, [0, 0, 0.11], axes)],
            (0.25, 0.25),
        )
        self.assertEqual(result[1]["hidden_by_objects_frac"], 1)
        self.assertEqual(result[1]["visible_area_px"], 0)
        self.assertEqual(result[2]["hidden_by_objects_frac"], 0)

        self.assertGreater(result[2]["visible_area_px"], 0)

    def test_different_heights_alone_do_not_change_labels(self):
        axes = np.diag([0.04, 0.025, 0.03])
        result = vertical_occlusion(
            [(1, [0.09, 0, 0.04], axes), (2, [-0.09, 0, 0.11], axes)],
            (0.25, 0.25),
        )
        self.assertEqual(result[1]["hidden_by_objects_frac"], 0)
        self.assertEqual(result[2]["hidden_by_objects_frac"], 0)

    def test_partial_overlap_keeps_some_pixels_visible(self):
        axes = np.diag([0.04, 0.04, 0.03])
        result = vertical_occlusion(
            [(1, [0, 0, 0.04], axes), (2, [0.03, 0, 0.11], axes)],
            (0.25, 0.25),
        )
        self.assertGreater(result[1]["hidden_by_objects_frac"], 0)
        self.assertLess(result[1]["hidden_by_objects_frac"], 1)
        self.assertEqual(result[2]["hidden_by_objects_frac"], 0)


class CameraOcclusionTests(unittest.TestCase):
    def test_projected_silhouette_counts_crate_and_produce_separately(self):
        ids = np.ones((20, 20), dtype=np.uint16)
        ids[10, 10] = 1000
        ids[11, 10] = 2
        ids[0, 0] = 1000
        points = np.array(
            [[-0.4, -0.4, 0], [-0.4, 0.4, 0], [0.4, 0.4, 0], [0.4, -0.4, 0]]
        )
        result = camera_occlusion(points, np.eye(4), ids, object_id=1, crate_id=1000)
        self.assertAlmostEqual(result["hidden_by_crate_frac"], 1 / 81)
        self.assertAlmostEqual(result["hidden_by_tomatoes_frac"], 1 / 81)
