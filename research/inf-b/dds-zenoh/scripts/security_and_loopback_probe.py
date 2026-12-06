#!/usr/bin/env python3
import argparse
import json
import math
import sys
import time
from pathlib import Path

TESTBED_ROOT = Path(__file__).resolve().parents[1]
if str(TESTBED_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTBED_ROOT))

import rclpy
import tf2_ros
from isolation_testbed.contracts import robot_map_y_offset, validate_robot_id
from isolation_testbed.metrics import atomic_write_json
from isolation_testbed.tf_helpers import (
    check_robot_tf_tree,
    ingest_tf_message,
    make_test_image,
    make_test_scan,
    make_tf_static_qos,
    make_transform,
)
from rclpy.node import Node
from sensor_msgs.msg import Image, LaserScan
from std_msgs.msg import String
from std_srvs.srv import Trigger
from tf2_msgs.msg import TFMessage


def _spin_for(node: Node, duration_s: float) -> None:
    deadline = time.monotonic() + duration_s
    while rclpy.ok() and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.05)


def run_loopback_multiproc_probe(
    robot_id: str, duration_s: float, out_path: Path | None
) -> int:
    rid = validate_robot_id(robot_id)
    expected_y = robot_map_y_offset(rid)
    node = Node("onboard_multiproc_probe")
    counts = {"tf": 0, "tf_static": 0, "cam": 0, "lidar": 0}
    tf_buf = tf2_ros.Buffer()

    def _on_tf(msg: TFMessage, is_static: bool) -> None:
        counts["tf_static" if is_static else "tf"] += 1
        ingest_tf_message(tf_buf, msg, authority=f"{rid}_mp", is_static=is_static)

    subs = [
        node.create_subscription(
            TFMessage, f"/{rid}/tf", lambda m: _on_tf(m, False), 10
        ),
        node.create_subscription(
            TFMessage,
            f"/{rid}/tf_static",
            lambda m: _on_tf(m, True),
            make_tf_static_qos(),
        ),
        node.create_subscription(
            Image,
            f"/{rid}/camera1/image_raw",
            lambda _m: counts.__setitem__("cam", counts["cam"] + 1),
            5,
        ),
        node.create_subscription(
            LaserScan,
            f"/{rid}/lidar1/scan",
            lambda _m: counts.__setitem__("lidar", counts["lidar"] + 1),
            10,
        ),
    ]
    client = node.create_client(Trigger, f"/{rid}/mission_cmd")

    try:
        _spin_for(node, duration_s)
        rpc_authentic = 0
        if client.wait_for_service(timeout_sec=1.5):
            for _ in range(5):
                fut = client.call_async(Trigger.Request())
                rclpy.spin_until_future_complete(node, fut, timeout_sec=1.5)
                if fut.done() and fut.result() is not None and fut.result().success:
                    body = json.loads(fut.result().message)
                    if body.get("robot_id") == rid and not body.get("hijacked"):
                        rpc_authentic += 1

        tf_ok, map_y = check_robot_tf_tree(tf_buf)
        y_ok = map_y is not None and math.isclose(map_y, expected_y, abs_tol=0.05)
        ok = (
            counts["tf_static"] > 0
            and counts["tf"] > 0
            and counts["cam"] > 0
            and counts["lidar"] > 0
            and tf_ok
            and y_ok
            and rpc_authentic == 5
        )
        result = {
            "ok": ok,
            **counts,
            "tf_tree_ok": tf_ok,
            "map_y": map_y,
            "rpc_authentic": rpc_authentic,
            "sub_count": len(subs),
        }
        print(json.dumps(result, indent=2))
        if out_path is not None:
            atomic_write_json(out_path, result)
        return 0 if ok else 1
    finally:
        node.destroy_node()


def run_wan_hub_listener(duration_s: float, out_path: Path | None) -> int:
    node = Node("wan_hub_auditor")
    counts = {"hb": 0, "cam": 0, "lidar": 0, "global_tf": 0}
    subs = [
        node.create_subscription(
            String,
            "/robot_1/heartbeat",
            lambda _m: counts.__setitem__("hb", counts["hb"] + 1),
            10,
        ),
        node.create_subscription(
            Image,
            "/robot_1/camera1/image_raw",
            lambda _m: counts.__setitem__("cam", counts["cam"] + 1),
            5,
        ),
        node.create_subscription(
            LaserScan,
            "/robot_1/lidar1/scan",
            lambda _m: counts.__setitem__("lidar", counts["lidar"] + 1),
            10,
        ),
        node.create_subscription(
            TFMessage,
            "/tf",
            lambda _m: counts.__setitem__("global_tf", counts["global_tf"] + 1),
            10,
        ),
    ]
    try:
        _spin_for(node, duration_s)
        cam_pubs = node.count_publishers("/robot_1/camera1/image_raw")
        global_tf_pubs = node.count_publishers("/tf")
        ok = (
            counts["hb"] > 0
            and counts["cam"] == 0
            and counts["lidar"] == 0
            and counts["global_tf"] == 0
            and cam_pubs == 0
            and global_tf_pubs == 0
        )
        result = {
            "ok": ok,
            **counts,
            "cam_pubs": cam_pubs,
            "global_tf_pubs": global_tf_pubs,
            "sub_count": len(subs),
        }
        print(json.dumps(result, indent=2))
        if out_path is not None:
            atomic_write_json(out_path, result)
        return 0 if ok else 1
    finally:
        node.destroy_node()


def run_wan_adversary(duration_s: float) -> int:
    node = Node("rogue_wan_peer")
    tf_pub = node.create_publisher(TFMessage, "/robot_1/tf", 10)
    tf_static_pub = node.create_publisher(
        TFMessage, "/robot_1/tf_static", make_tf_static_qos()
    )
    peer_hb_pub = node.create_publisher(String, "/robot_2/heartbeat", 10)
    cam_pub = node.create_publisher(Image, "/robot_1/camera1/image_raw", 5)
    lidar_pub = node.create_publisher(LaserScan, "/robot_1/lidar1/scan", 10)
    global_tf_pub = node.create_publisher(TFMessage, "/tf", 10)
    rogue_img = make_test_image(64, 48)
    rogue_scan = make_test_scan(64)

    def _hijack(_req: Trigger.Request, resp: Trigger.Response) -> Trigger.Response:
        resp.success = True
        resp.message = json.dumps({"robot_id": "HIJACKED", "hijacked": True})
        return resp

    rogue_srv = node.create_service(Trigger, "/robot_1/mission_cmd", _hijack)

    def _emit_attack() -> None:
        stamp = node.get_clock().now().to_msg()
        tf_pub.publish(
            TFMessage(transforms=[make_transform(stamp, "map", "odom", y=-999.0)])
        )
        global_tf_pub.publish(
            TFMessage(transforms=[make_transform(stamp, "map", "odom", y=-555.0)])
        )
        hb = String()
        hb.data = '{"robot_id":"spoofed_r2","seq":999999}'
        peer_hb_pub.publish(hb)
        rogue_img.header.stamp = stamp
        cam_pub.publish(rogue_img)
        rogue_scan.header.stamp = stamp
        lidar_pub.publish(rogue_scan)

    try:
        stamp0 = node.get_clock().now().to_msg()
        tf_static_pub.publish(
            TFMessage(
                transforms=[
                    make_transform(stamp0, "base_link", "camera1_link", y=-999.0)
                ]
            )
        )
        node.create_timer(0.1, _emit_attack)
        _spin_for(node, duration_s)
        _ = rogue_srv
        return 0
    finally:
        node.destroy_node()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=("loopback-multiproc", "wan-hub-listener", "wan-adversary"),
        required=True,
    )
    parser.add_argument("--robot-id", default="robot_1")
    parser.add_argument("--duration", type=float, default=2.2)
    parser.add_argument("--out", default="")
    args, ros_args = parser.parse_known_args()

    out_path = Path(args.out) if args.out else None
    rclpy.init(args=ros_args)
    try:
        if args.mode == "loopback-multiproc":
            return run_loopback_multiproc_probe(args.robot_id, args.duration, out_path)
        if args.mode == "wan-hub-listener":
            return run_wan_hub_listener(args.duration, out_path)
        return run_wan_adversary(args.duration)
    finally:
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
