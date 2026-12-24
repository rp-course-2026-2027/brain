"""Contract checks for the software camera's RGB/ID alignment."""

import unittest

import numpy as np
from isaac_software_camera import render_camera


class SoftwareCameraTests(unittest.TestCase):
    def test_mask_and_rgb_record_the_same_nearest_object(self):
        front = ([0, 0, -2], np.diag([0.3] * 3), [1, 0, 0], 1)
        rear = ([0, 0, -3], np.diag([0.6] * 3), [0, 1, 0], 2)
        rgb, ids = render_camera(41, 27, np.eye(4), (1, 1), [], [rear, front])
        self.assertEqual(ids[13, 20], 1)
        self.assertEqual(ids[0, 0], 0)
        self.assertTrue(np.all(rgb[ids == 1, 0] > rgb[ids == 1, 1]))
        self.assertTrue(np.any(ids == 2))
        self.assertTrue(np.all(rgb[ids == 2, 1] > rgb[ids == 2, 0]))
