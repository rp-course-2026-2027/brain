from pathlib import Path

import numpy as np
import pytest

from perception_detection.detector import Detection, create_detector

ultralytics = pytest.importorskip("ultralytics")
BUS_IMAGE = Path(ultralytics.__file__).parent / "assets" / "bus.jpg"


@pytest.fixture(scope="module")
def bus():
    cv2 = pytest.importorskip("cv2")
    return cv2.imread(str(BUS_IMAGE))


@pytest.fixture(scope="module")
def yolo():
    return create_detector("yolo", "yolo11n.pt", confidence=0.5)


def test_unknown_backend_raises():
    with pytest.raises(ValueError):
        create_detector("unknown", "model.pt")


def test_open_vocabulary_backend_requires_prompts():
    with pytest.raises(ValueError):
        create_detector("yolo_world", "yolov8s-worldv2.pt", classes=[])


def test_confidence_out_of_range_raises():
    with pytest.raises(ValueError):
        create_detector("yolo", "yolo11n.pt", confidence=1.5)


def test_non_color_image_raises(yolo):
    with pytest.raises(ValueError):
        yolo.detect(np.zeros((10, 10), dtype=np.uint8))


def test_detections_respect_threshold_and_image_bounds(yolo, bus):
    detections = yolo.detect(bus)
    height, width = bus.shape[:2]
    assert {"bus", "person"} <= {d.label for d in detections}
    for d in detections:
        assert isinstance(d, Detection)
        assert 0.5 <= d.score <= 1.0
        assert 0 <= d.x_min < d.x_max <= width
        assert 0 <= d.y_min < d.y_max <= height


def test_class_filter_limits_output(bus):
    detector = create_detector("yolo", "yolo11n.pt", classes=["bus"], confidence=0.5)
    labels = {d.label for d in detector.detect(bus)}
    assert labels == {"bus"}


def test_empty_scene_has_no_detections(yolo):
    assert yolo.detect(np.full((480, 640, 3), 127, dtype=np.uint8)) == []
