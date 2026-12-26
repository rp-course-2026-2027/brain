"""Synthetic camera: a stand-in camera driver that needs no hardware.

It publishes checkerboard views of a camera with known intrinsics on the same interface as v4l2_camera,
so the calibration procedure can be run and checked end to end:

  image_raw        sensor_msgs/Image, mono8        out
  camera_info      sensor_msgs/CameraInfo          out, the calibration loaded from camera_info_url
  set_camera_info  sensor_msgs/srv/SetCameraInfo   service, saves a new calibration to camera_info_url
"""

from array import array
from pathlib import Path

import rclpy
from ament_index_python.packages import get_package_share_directory
from camera_info_manager import CameraInfoManager
from rclpy.node import Node
from sensor_msgs.msg import CameraInfo, Image

from perception_calibration.board import BoardRenderer
from perception_calibration.compare import load_intrinsics


class SyntheticCamera(Node):
    """Publishes rendered board views at a fixed rate and serves set_camera_info, like a camera driver."""

    def __init__(self):
        """Read parameters, load the true camera model, start the image timer."""
        super().__init__("synthetic_camera")
        share = Path(get_package_share_directory("perception_calibration"))
        truth_file = self.declare_parameter(
            "truth_file", str(share / "config" / "synthetic_truth.yaml")
        ).value
        camera_name = self.declare_parameter("camera_name", "synthetic").value
        camera_info_url = self.declare_parameter("camera_info_url", "").value
        self.frame_id = self.declare_parameter("frame_id", "camera_optical_frame").value
        board_size = self.declare_parameter(
            "board_size", "8x6"
        ).value  # inner corners, as cameracalibrator --size
        square = self.declare_parameter("square", 0.025).value
        rate = self.declare_parameter(
            "rate", 2.0
        ).value  # every view can become a sample: keep CALIBRATE fast
        seed = self.declare_parameter("seed", 0).value

        cols, rows = (int(n) for n in board_size.split("x"))
        truth = load_intrinsics(truth_file)
        k = [[truth["fx"], 0.0, truth["cx"]], [0.0, truth["fy"], truth["cy"]], [0.0, 0.0, 1.0]]
        self.size = (truth["width"], truth["height"])
        self.renderer = BoardRenderer(cols, rows, square, k, truth["dist"], self.size, seed)

        # Same calibration handling as v4l2_camera: load from the URL, save there on set_camera_info.
        self.info_manager = CameraInfoManager(self, camera_name, camera_info_url)
        self.info_manager.loadCameraInfo()

        self.image_pub = self.create_publisher(Image, "image_raw", 10)
        self.info_pub = self.create_publisher(CameraInfo, "camera_info", 10)
        self.create_timer(1.0 / rate, self.publish_view)
        self.get_logger().info(
            f"{self.size[0]}x{self.size[1]} views of a {cols}x{rows} board ({square} m squares) "
            f"at {rate} Hz; true camera: {truth_file}"
        )

    def publish_view(self):
        """Render one view and publish it with the current camera_info under the same stamp."""
        view = self.renderer.next_view()
        image = Image()
        image.header.stamp = self.get_clock().now().to_msg()
        image.header.frame_id = self.frame_id
        image.height, image.width = view.shape
        image.encoding = "mono8"
        image.step = image.width
        image.data = array("B", view.tobytes())  # array skips rclpy's slow per-byte type check

        info = self.info_manager.getCameraInfo()
        info.header = image.header
        if not info.width:  # not calibrated yet: report the size anyway, as real drivers do
            info.width, info.height = self.size

        self.image_pub.publish(image)
        self.info_pub.publish(info)


def main(args=None):
    """Run the node until Ctrl+C."""
    rclpy.init(args=args)
    node = SyntheticCamera()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
