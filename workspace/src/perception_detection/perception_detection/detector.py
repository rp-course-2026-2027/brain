from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np

BACKENDS = ("yolo", "yolo_world")


@dataclass(frozen=True)
class Detection:
    label: str
    score: float
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def center(self) -> tuple[float, float]:
        return (self.x_min + self.x_max) / 2.0, (self.y_min + self.y_max) / 2.0

    @property
    def size(self) -> tuple[float, float]:
        return self.x_max - self.x_min, self.y_max - self.y_min


class Detector(Protocol):
    def detect(self, image: np.ndarray) -> list[Detection]: ...


class UltralyticsDetector:
    """Wraps a loaded Ultralytics model. Input images are HxWx3 uint8 in BGR order."""

    def __init__(
        self,
        model,
        confidence: float = 0.25,
        classes: Sequence[str] | None = None,
        device: str = "cpu",
        image_size: int = 640,
    ) -> None:
        if not 0.0 <= confidence <= 1.0:
            raise ValueError(f"confidence must be in [0, 1], got {confidence}")
        self._model = model
        self._confidence = confidence
        self._classes = set(classes) if classes else None
        self._device = device
        self._image_size = image_size

    def detect(self, image: np.ndarray) -> list[Detection]:
        if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
            raise ValueError(f"expected HxWx3 uint8 image, got shape {image.shape} dtype {image.dtype}")
        result = self._model.predict(
            image,
            conf=self._confidence,
            device=self._device,
            imgsz=self._image_size,
            verbose=False,
        )[0]
        names = result.names
        height, width = image.shape[:2]
        detections = []
        for xyxy, score, cls in zip(
            result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), result.boxes.cls.tolist()
        ):
            label = names[int(cls)]
            if self._classes is not None and label not in self._classes:
                continue
            x_min, y_min, x_max, y_max = xyxy
            detections.append(
                Detection(
                    label=label,
                    score=float(score),
                    x_min=min(max(x_min, 0.0), width),
                    y_min=min(max(y_min, 0.0), height),
                    x_max=min(max(x_max, 0.0), width),
                    y_max=min(max(y_max, 0.0), height),
                )
            )
        return detections


def create_detector(
    backend: str,
    model: str,
    classes: Sequence[str] | None = None,
    confidence: float = 0.25,
    device: str = "cpu",
    image_size: int = 640,
) -> Detector:
    """Build a detector.

    backend "yolo": closed-set model (COCO weights or a fine-tuned cube model);
    `classes` only filters the output.
    backend "yolo_world": open-vocabulary model; `classes` are text prompts and are required.
    """
    if backend == "yolo":
        from ultralytics import YOLO

        loaded = YOLO(model)
    elif backend == "yolo_world":
        if not classes:
            raise ValueError("backend 'yolo_world' needs at least one class prompt")
        from ultralytics import YOLOWorld

        loaded = YOLOWorld(model)
        loaded.set_classes(list(classes))
    else:
        raise ValueError(f"unknown backend '{backend}', expected one of {BACKENDS}")
    return UltralyticsDetector(loaded, confidence, classes, device, image_size)
