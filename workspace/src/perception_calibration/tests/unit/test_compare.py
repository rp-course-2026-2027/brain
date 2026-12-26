"""Spec: compare_calibration passes equal calibrations and fails ones that differ by more than the tolerance."""

import pytest
import yaml

from perception_calibration.compare import load_intrinsics, main, relative_errors


def write_camera_info(path, fx=600.0, fy=600.0, cx=320.0, cy=240.0, width=640, height=480):
    """Write a minimal camera_info YAML file and return its path as a string."""
    data = {
        "image_width": width,
        "image_height": height,
        "camera_name": "test",
        "camera_matrix": {"rows": 3, "cols": 3, "data": [fx, 0.0, cx, 0.0, fy, cy, 0.0, 0.0, 1.0]},
        "distortion_model": "plumb_bob",
        "distortion_coefficients": {"rows": 1, "cols": 5, "data": [0.0] * 5},
    }
    path.write_text(yaml.safe_dump(data))
    return str(path)


def test_equal_calibrations_pass(tmp_path):
    """A file compared with itself passes."""
    reference = write_camera_info(tmp_path / "a.yaml")
    assert main([reference, reference]) == 0


def test_two_percent_focal_error_fails_at_one_percent(tmp_path):
    """A 2 % fx error fails at 1 % tolerance and passes at 3 %."""
    reference = write_camera_info(tmp_path / "a.yaml")
    candidate = write_camera_info(tmp_path / "b.yaml", fx=612.0)
    errors = relative_errors(load_intrinsics(reference), load_intrinsics(candidate))
    assert errors["fx"] == pytest.approx(0.02)
    assert main([reference, candidate, "--tolerance", "0.01"]) == 1
    assert main([reference, candidate, "--tolerance", "0.03"]) == 0


def test_different_image_sizes_fail(tmp_path):
    """Calibrations of different image sizes are not comparable."""
    reference = write_camera_info(tmp_path / "a.yaml")
    candidate = write_camera_info(tmp_path / "b.yaml", width=1280, height=720)
    assert main([reference, candidate]) == 1
