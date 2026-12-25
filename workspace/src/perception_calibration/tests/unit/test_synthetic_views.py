"""Spec: views from the synthetic camera let camera_calibration recover the true camera within 1 %."""

from pathlib import Path

import cv2
import pytest

from perception_calibration.board import BoardRenderer
from perception_calibration.compare import INTRINSICS, load_intrinsics

mono_calibrator = pytest.importorskip(
    "camera_calibration.mono_calibrator", reason="needs ROS camera_calibration"
)
calibrator = pytest.importorskip("camera_calibration.calibrator", reason="needs ROS camera_calibration")

TRUTH = Path(__file__).resolve().parents[2] / "config" / "synthetic_truth.yaml"


@pytest.mark.parametrize("seed", [0, 7])
def test_calibration_recovers_true_camera(seed):
    """20 synthetic views give fx, fy, cx, cy within 1 % of the truth."""
    truth = load_intrinsics(TRUTH)
    k = [[truth["fx"], 0.0, truth["cx"]], [0.0, truth["fy"], truth["cy"]], [0.0, 0.0, 1.0]]
    renderer = BoardRenderer(8, 6, 0.025, k, truth["dist"], (truth["width"], truth["height"]), seed=seed)
    views = [renderer.next_view() for _ in range(20)]

    # The same solver and flags as the cameracalibrator window with its default -k 2.
    board = calibrator.ChessboardInfo("chessboard", 8, 6, 0.025)
    solver = mono_calibrator.MonoCalibrator([board], cv2.CALIB_FIX_K3)
    solver.cal(views)

    found = solver.intrinsics
    found = {"fx": found[0, 0], "fy": found[1, 1], "cx": found[0, 2], "cy": found[1, 2]}
    for name in INTRINSICS:
        error = abs(found[name] - truth[name]) / truth[name]
        assert error < 0.01, f"{name}: found {found[name]:.2f}, true {truth[name]:.2f}"
