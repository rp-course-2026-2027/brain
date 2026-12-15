import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from vision_msgs.msg import Detection2D, Detection2DArray, ObjectHypothesisWithPose

from perception_detection.detector import create_detector
from perception_detection.image_conversion import image_msg_to_bgr


class DetectionNode(Node):
    """Subscribes to ~/image, publishes vision_msgs/Detection2DArray on ~/detections."""

    def __init__(self) -> None:
        super().__init__("perception_detection")
        backend = self.declare_parameter("backend", "yolo").value
        model = self.declare_parameter("model", "yolo11n.pt").value
        classes = list(self.declare_parameter("classes", [""]).value)
        classes = [c for c in classes if c]
        confidence = self.declare_parameter("confidence", 0.25).value
        device = self.declare_parameter("device", "cpu").value
        image_size = self.declare_parameter("image_size", 640).value

        self._detector = create_detector(backend, model, classes, confidence, device, image_size)
        self._publisher = self.create_publisher(Detection2DArray, "~/detections", 10)
        self.create_subscription(Image, "~/image", self._on_image, qos_profile_sensor_data)
        self.get_logger().info(f"Detector ready: backend={backend} model={model} classes={classes}")

    def _on_image(self, msg: Image) -> None:
        try:
            image = image_msg_to_bgr(msg.encoding, msg.height, msg.width, msg.step, bytes(msg.data))
        except ValueError as error:
            self.get_logger().error(str(error), throttle_duration_sec=5.0)
            return
        started = time.perf_counter()
        detections = self._detector.detect(image)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        self.get_logger().debug(f"{len(detections)} detections in {elapsed_ms:.1f} ms")

        out = Detection2DArray()
        out.header = msg.header
        for detection in detections:
            item = Detection2D()
            item.header = msg.header
            hypothesis = ObjectHypothesisWithPose()
            hypothesis.hypothesis.class_id = detection.label
            hypothesis.hypothesis.score = detection.score
            item.results.append(hypothesis)
            item.bbox.center.position.x, item.bbox.center.position.y = detection.center
            item.bbox.size_x, item.bbox.size_y = detection.size
            out.detections.append(item)
        self._publisher.publish(out)


def main(args=None) -> None:
    rclpy.init(args=args)
    node = DetectionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
