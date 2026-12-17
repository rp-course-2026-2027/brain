#!/usr/bin/env python3
import argparse
import copy
import signal
import sys
from pathlib import Path

TESTBED_ROOT = Path(__file__).resolve().parents[1]
if str(TESTBED_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTBED_ROOT))

import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from tf2_msgs.msg import TFMessage
from tf_testbed.contracts import validate_robot_id
from tf_testbed.relay import rewrite_transform_frames


def _static_qos() -> QoSProfile:
    return QoSProfile(
        depth=50,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
        reliability=ReliabilityPolicy.RELIABLE,
    )


class FleetTfRelay(Node):
    def __init__(self, robot_ids: list[str]) -> None:
        super().__init__("fleet_tf_relay")
        self._robot_ids = [validate_robot_id(rid) for rid in robot_ids]
        self._fleet_tf_pub = self.create_publisher(TFMessage, "/fleet/tf", 50)
        self._fleet_static_pub = self.create_publisher(
            TFMessage, "/fleet/tf_static", _static_qos()
        )
        self._static_cache: dict[tuple[str, str], object] = {}
        self._subs: list[object] = []

        for rid in self._robot_ids:
            self._subscribe_robot(rid)

    def _subscribe_robot(self, rid: str) -> None:
        self._subs.append(
            self.create_subscription(
                TFMessage,
                f"/{rid}/tf",
                lambda msg: self._relay(rid, msg, is_static=False),
                20,
            )
        )
        self._subs.append(
            self.create_subscription(
                TFMessage,
                f"/{rid}/tf_static",
                lambda msg: self._relay(rid, msg, is_static=True),
                _static_qos(),
            )
        )

    def _relay(self, rid: str, msg: TFMessage, is_static: bool) -> None:
        rewritten = []
        for tf_item in msg.transforms:
            cloned = copy.deepcopy(tf_item)
            parent, child = rewrite_transform_frames(
                rid, cloned.header.frame_id, cloned.child_frame_id
            )
            cloned.header.frame_id = parent
            cloned.child_frame_id = child
            rewritten.append(cloned)
            if is_static:
                self._static_cache[(parent, child)] = cloned

        if is_static:
            self._fleet_static_pub.publish(
                TFMessage(transforms=list(self._static_cache.values()))
            )
        elif rewritten:
            self._fleet_tf_pub.publish(TFMessage(transforms=rewritten))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robots", default="robot_1,robot_2,robot_3")
    args, ros_args = parser.parse_known_args()
    robot_ids = [r.strip() for r in args.robots.split(",") if r.strip()]

    rclpy.init(args=ros_args)
    node = FleetTfRelay(robot_ids)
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
