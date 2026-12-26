"""Temporary fixes for camera_calibration 7.1.7, the current Lyrical binary, on Python 3.14 and NumPy 2.3.

The binary calls three APIs that no longer exist, and shuts ROS down twice:
  RcutilsLogger.warn      cameracalibrator crashes at start-up
  ndarray.tostring        SAVE crashes (removed in NumPy 2.3)
  numpy.product           cameracheck crashes (removed in NumPy 2.0)
  rclpy.shutdown twice    cameracalibrator exits with an error after a successful COMMIT
All are fixed on the upstream rolling branch (ros-perception/image_pipeline #1201, #1252), not yet released
for Lyrical. Delete this module, its two entry points and the launch-file references once a newer binary ships.
"""

import tarfile
import time
from io import BytesIO

import cv2
import numpy
import rclpy
from camera_calibration.mono_calibrator import MonoCalibrator
from rclpy.impl.rcutils_logger import RcutilsLogger


def _do_tarfile_save(self, tf):
    """MonoCalibrator.do_tarfile_save as fixed upstream (#1201): tobytes() instead of tostring()."""

    def taradd(name, buf):
        """Add one file, given as text or bytes, to the archive."""
        data = buf.encode("utf-8") if isinstance(buf, str) else buf
        info = tarfile.TarInfo(name)
        info.size = len(data)
        info.uname = "calibrator"
        info.mtime = int(time.time())
        tf.addfile(tarinfo=info, fileobj=BytesIO(data))

    for i, (_, image) in enumerate(self.db):
        taradd(f"left-{i:04d}.png", cv2.imencode(".png", image)[1].tobytes())
    taradd("ost.yaml", self.yaml())
    taradd("ost.txt", self.ost())


_rclpy_shutdown = rclpy.shutdown


def _shutdown_once(**kwargs):
    """rclpy.shutdown that skips a second call; COMMIT shuts down, then main() shuts down again."""
    if rclpy.ok():
        _rclpy_shutdown(**kwargs)


def apply():
    """Patch what camera_calibration 7.1.7 needs; each patch is harmless on a fixed version."""
    rclpy.shutdown = _shutdown_once
    if not hasattr(RcutilsLogger, "warn"):
        RcutilsLogger.warn = RcutilsLogger.warning
    if not hasattr(numpy, "product"):
        numpy.product = numpy.prod
    if not hasattr(numpy.ndarray, "tostring"):
        MonoCalibrator.do_tarfile_save = _do_tarfile_save


def cameracalibrator():
    """camera_calibration's cameracalibrator, with the fixes applied."""
    apply()
    from camera_calibration.nodes.cameracalibrator import main

    main()


def cameracheck():
    """camera_calibration's cameracheck, with the fixes applied."""
    apply()
    from camera_calibration.nodes.cameracheck import main

    main()
