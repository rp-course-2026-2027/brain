"""Spec: with the fixes applied, camera_calibration's SAVE writes the views and ost.yaml on NumPy 2.3."""

import tarfile
from io import BytesIO

import cv2
import pytest

pytest.importorskip("camera_calibration.mono_calibrator", reason="needs ROS camera_calibration")

from camera_calibration.calibrator import ChessboardInfo  # noqa: E402
from camera_calibration.mono_calibrator import MonoCalibrator  # noqa: E402

from perception_calibration import upstream_fixes  # noqa: E402
from perception_calibration.board import BoardRenderer  # noqa: E402

K = [[615.0, 0.0, 320.0], [0.0, 615.0, 240.0], [0.0, 0.0, 1.0]]


def test_save_writes_views_and_result():
    """SAVE writes every view and ost.yaml into the archive."""
    upstream_fixes.apply()
    renderer = BoardRenderer(8, 6, 0.025, K, [0.0] * 5, (640, 480))
    views = [renderer.next_view() for _ in range(8)]
    solver = MonoCalibrator([ChessboardInfo("chessboard", 8, 6, 0.025)], cv2.CALIB_FIX_K3)
    solver.cal(views)
    solver.db = [(None, view) for view in views]

    archive = BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tf:
        solver.do_tarfile_save(tf)
    archive.seek(0)
    with tarfile.open(fileobj=archive, mode="r") as tf:
        names = tf.getnames()
    assert "ost.yaml" in names
    assert sum(name.startswith("left-") for name in names) == len(views)
