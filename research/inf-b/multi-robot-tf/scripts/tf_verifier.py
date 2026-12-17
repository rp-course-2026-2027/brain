#!/usr/bin/env python3
import argparse
import json
import sys
import time
from pathlib import Path

TESTBED_ROOT = Path(__file__).resolve().parents[1]
if str(TESTBED_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTBED_ROOT))

import rclpy
import rclpy.time
import tf2_ros
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from tf2_msgs.msg import TFMessage
from tf_testbed.contracts import (
    EXPECTED_YOUBOT_KINEMATIC_TARGETS,
    evaluate_tf_scenario,
    find_frame_prefix_violations,
)


def _static_qos() -> QoSProfile:
    return QoSProfile(
        depth=50,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
        reliability=ReliabilityPolicy.RELIABLE,
    )


def _ingest(
    buf: tf2_ros.Buffer, msg: TFMessage, authority: str, is_static: bool
) -> set[str]:
    seen: set[str] = set()
    setter = buf.set_transform_static if is_static else buf.set_transform
    for tf_item in msg.transforms:
        seen.add(tf_item.header.frame_id)
        seen.add(tf_item.child_frame_id)
        setter(tf_item, authority)
    return seen


def _spin(node: Node, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while rclpy.ok() and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.05)


def verify_global_collision(node: Node, duration_s: float) -> dict:
    y_buckets: set[int] = set()
    buf = tf2_ros.Buffer()

    def _on_global_tf(msg: TFMessage, is_static: bool) -> None:
        _ingest(buf, msg, "global", is_static)
        for t in msg.transforms:
            if t.header.frame_id == "map" and t.child_frame_id == "odom":
                y_buckets.add(round(float(t.transform.translation.y)))

    s1 = node.create_subscription(
        TFMessage, "/tf", lambda m: _on_global_tf(m, False), 50
    )
    s2 = node.create_subscription(
        TFMessage, "/tf_static", lambda m: _on_global_tf(m, True), _static_qos()
    )
    _spin(node, duration_s)
    _ = (s1, s2)
    return {
        "scenario": "global-tf-collision",
        "global_tf_publishers": node.count_publishers("/tf"),
        "global_tf_static_publishers": node.count_publishers("/tf_static"),
        "distinct_base_link_y_buckets": len(y_buckets),
        "observed_map_odom_y_buckets": sorted(y_buckets),
    }


def verify_namespaced_tf(node: Node, robot_ids: list[str], duration_s: float) -> dict:
    buffers = {rid: tf2_ros.Buffer() for rid in robot_ids}
    fleet_buf = tf2_ros.Buffer()
    seen_robot_frames: set[str] = set()
    subs: list[object] = []

    for rid in robot_ids:
        subs.append(
            node.create_subscription(
                TFMessage,
                f"/{rid}/tf",
                lambda m, r=rid: seen_robot_frames.update(
                    _ingest(buffers[r], m, r, False)
                ),
                20,
            )
        )
        subs.append(
            node.create_subscription(
                TFMessage,
                f"/{rid}/tf_static",
                lambda m, r=rid: seen_robot_frames.update(
                    _ingest(buffers[r], m, r, True)
                ),
                _static_qos(),
            )
        )

    subs.append(
        node.create_subscription(
            TFMessage, "/fleet/tf", lambda m: _ingest(fleet_buf, m, "fleet", False), 50
        )
    )
    subs.append(
        node.create_subscription(
            TFMessage,
            "/fleet/tf_static",
            lambda m: _ingest(fleet_buf, m, "fleet", True),
            _static_qos(),
        )
    )

    _spin(node, duration_s)
    latest = rclpy.time.Time()
    robots_out: dict[str, dict] = {}
    for rid in robot_ids:
        buf = buffers[rid]
        resolved = [
            target
            for target in EXPECTED_YOUBOT_KINEMATIC_TARGETS
            if buf.can_transform("map", target, latest)
        ]
        base_y = None
        if buf.can_transform("map", "base_link", latest):
            tf_base = buf.lookup_transform("map", "base_link", latest)
            base_y = round(float(tf_base.transform.translation.y), 4)
        robots_out[rid] = {
            "resolved_targets": resolved,
            "all_targets_resolved": len(resolved)
            == len(EXPECTED_YOUBOT_KINEMATIC_TARGETS),
            "base_link_map_y": base_y,
        }

    viz_arm_y: dict[str, float | None] = {}
    for rid in robot_ids:
        target = f"{rid}/arm1_ee_link"
        if fleet_buf.can_transform("map", target, latest):
            tf_ee = fleet_buf.lookup_transform("map", target, latest)
            viz_arm_y[rid] = round(float(tf_ee.transform.translation.y), 4)
        else:
            viz_arm_y[rid] = None

    _ = subs
    return {
        "scenario": "namespaced-tf-zenoh",
        "global_tf_publishers": node.count_publishers("/tf"),
        "global_tf_static_publishers": node.count_publishers("/tf_static"),
        "frame_prefix_violations": find_frame_prefix_violations(
            seen_robot_frames, robot_ids
        ),
        "robots": robots_out,
        "fleet_viz": {
            "all_robots_resolved": all(v is not None for v in viz_arm_y.values()),
            "robot_arm1_ee_y": viz_arm_y,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scenario",
        choices=("global-tf-collision", "namespaced-tf-zenoh"),
        required=True,
    )
    parser.add_argument("--robots", default="robot_1,robot_2,robot_3")
    parser.add_argument("--duration", type=float, default=5.0)
    parser.add_argument("--out", default="")
    args, ros_args = parser.parse_known_args()

    robot_ids = [r.strip() for r in args.robots.split(",") if r.strip()]
    rclpy.init(args=ros_args)
    node = Node("tf_verifier")

    try:
        if args.scenario == "global-tf-collision":
            result = verify_global_collision(node, args.duration)
        else:
            result = verify_namespaced_tf(node, robot_ids, args.duration)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

    violations = evaluate_tf_scenario(args.scenario, result)
    result["violations"] = violations
    payload = json.dumps(result, indent=2)
    print(payload)
    if args.out:
        Path(args.out).write_text(payload + "\n", encoding="utf-8")
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
