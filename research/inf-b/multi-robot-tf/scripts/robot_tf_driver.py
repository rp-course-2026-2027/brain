#!/usr/bin/env python3
import argparse
import math
import signal

import rclpy
from geometry_msgs.msg import TransformStamped
from rclpy.node import Node
from sensor_msgs.msg import JointState
from tf2_msgs.msg import TFMessage


class RobotTfDriver(Node):
    def __init__(self, robot_id: str) -> None:
        super().__init__("robot_tf_driver")
        self._robot_id = robot_id
        self._step = 0
        self._tf_pub = self.create_publisher(TFMessage, "/tf", 10)
        self._js_pub = self.create_publisher(JointState, "joint_states", 10)
        self.create_timer(0.05, self._publish_step)

    def _publish_step(self) -> None:
        self._step += 1
        stamp = self.get_clock().now().to_msg()

        tf_msg = TransformStamped()
        tf_msg.header.stamp = stamp
        tf_msg.header.frame_id = "odom"
        tf_msg.child_frame_id = "base_link"
        tf_msg.transform.translation.x = 0.5 + 0.05 * math.sin(self._step * 0.1)
        tf_msg.transform.rotation.w = 1.0
        self._tf_pub.publish(TFMessage(transforms=[tf_msg]))

        js = JointState()
        js.header.stamp = stamp
        js.name = ["arm1_joint_1", "arm2_joint_1"]
        angle = 0.4 * math.sin(self._step * 0.1)
        js.position = [angle, -angle]
        self._js_pub.publish(js)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robot-id", required=True)
    args, ros_args = parser.parse_known_args()

    rclpy.init(args=ros_args)
    node = RobotTfDriver(args.robot_id)

    stop = False

    def _stop(_sig: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    try:
        while rclpy.ok() and not stop:
            rclpy.spin_once(node, timeout_sec=0.05)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
