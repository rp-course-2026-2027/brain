import math

import rclpy.time
import tf2_ros
from builtin_interfaces.msg import Time as RosTimeMsg
from geometry_msgs.msg import TransformStamped
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image, LaserScan
from tf2_msgs.msg import TFMessage

from isolation_testbed.contracts import REQUIRED_TF_LINKS


def make_tf_static_qos() -> QoSProfile:
    return QoSProfile(
        depth=1,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
        reliability=ReliabilityPolicy.RELIABLE,
    )


def make_transform(
    stamp: RosTimeMsg,
    parent_frame: str,
    child_frame: str,
    x: float = 0.0,
    y: float = 0.0,
    z: float = 0.0,
) -> TransformStamped:
    tf_msg = TransformStamped()
    tf_msg.header.stamp = stamp
    tf_msg.header.frame_id = parent_frame
    tf_msg.child_frame_id = child_frame
    tf_msg.transform.translation.x = float(x)
    tf_msg.transform.translation.y = float(y)
    tf_msg.transform.translation.z = float(z)
    tf_msg.transform.rotation.w = 1.0
    return tf_msg


def make_test_image(width: int, height: int) -> Image:
    img = Image()
    img.width = width
    img.height = height
    img.encoding = "rgb8"
    img.step = width * 3
    img.data = bytes([42]) * (width * height * 3)
    return img


def make_test_scan(num_readings: int = 512) -> LaserScan:
    scan = LaserScan()
    scan.header.frame_id = "lidar1_link"
    scan.angle_min = -math.pi * 0.75
    scan.angle_max = math.pi * 0.75
    scan.angle_increment = (scan.angle_max - scan.angle_min) / max(1, num_readings - 1)
    scan.range_min = 0.02
    scan.range_max = 5.6
    scan.ranges = [1.5] * num_readings
    return scan


def ingest_tf_message(
    buffer: tf2_ros.Buffer,
    msg: TFMessage,
    authority: str,
    is_static: bool,
) -> set[str]:
    seen_frames: set[str] = set()
    setter = buffer.set_transform_static if is_static else buffer.set_transform
    for transform in msg.transforms:
        seen_frames.add(transform.header.frame_id)
        seen_frames.add(transform.child_frame_id)
        setter(transform, authority)
    return seen_frames


def check_robot_tf_tree(buffer: tf2_ros.Buffer) -> tuple[bool, float | None]:
    latest = rclpy.time.Time()
    try:
        for parent_frame, child_frame in REQUIRED_TF_LINKS:
            if not buffer.can_transform(parent_frame, child_frame, latest):
                return False, None
        cam_ok = buffer.can_transform("map", "camera1_link", latest)
        lidar_ok = buffer.can_transform("map", "lidar1_link", latest)
        if not (cam_ok and lidar_ok):
            return False, None
        tf_cam = buffer.lookup_transform("map", "camera1_link", latest)
    except tf2_ros.TransformException:
        return False, None
    return True, round(float(tf_cam.transform.translation.y), 4)
