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
import rclpy.client
import tf2_ros
from diagnostic_msgs.msg import DiagnosticArray
from isolation_testbed.contracts import (
    find_prefixed_frames,
    validate_robot_id,
)
from isolation_testbed.metrics import (
    atomic_write_json,
    compute_rate_kib_s,
    read_external_net_bytes,
)
from isolation_testbed.tf_helpers import (
    check_robot_tf_tree,
    ingest_tf_message,
    make_tf_static_qos,
)
from rclpy.node import Node
from sensor_msgs.msg import Image, LaserScan
from std_msgs.msg import String
from std_srvs.srv import Trigger
from tf2_msgs.msg import TFMessage


class OperatorProbe(Node):
    def __init__(self, robot_ids: list[str]) -> None:
        super().__init__("operator_probe")
        self._robot_ids = [validate_robot_id(rid) for rid in robot_ids]
        self.counts: dict[str, dict[str, int]] = {}
        self._tf_buffers: dict[str, tf2_ros.Buffer] = {}
        self._rpc_clients: dict[str, rclpy.client.Client] = {}
        self._probe_subs: list[object] = []
        self._seen_frames: set[str] = set()

        for rid in self._robot_ids:
            self._register_robot(rid)

    def _register_robot(self, rid: str) -> None:
        self.counts[rid] = {
            "hb": 0,
            "diag": 0,
            "tf": 0,
            "tf_static": 0,
            "cam": 0,
            "lidar": 0,
        }
        self._tf_buffers[rid] = tf2_ros.Buffer()
        tf_static_qos = make_tf_static_qos()

        self._probe_subs.extend(
            [
                self.create_subscription(
                    String,
                    f"/{rid}/heartbeat",
                    lambda _m: self._inc(rid, "hb"),
                    10,
                ),
                self.create_subscription(
                    DiagnosticArray,
                    f"/{rid}/diagnostics",
                    lambda _m: self._inc(rid, "diag"),
                    10,
                ),
                self.create_subscription(
                    TFMessage,
                    f"/{rid}/tf",
                    lambda msg: self._on_tf(rid, msg, is_static=False),
                    10,
                ),
                self.create_subscription(
                    TFMessage,
                    f"/{rid}/tf_static",
                    lambda msg: self._on_tf(rid, msg, is_static=True),
                    tf_static_qos,
                ),
                self.create_subscription(
                    Image,
                    f"/{rid}/camera1/image_raw",
                    lambda _m: self._inc(rid, "cam"),
                    5,
                ),
                self.create_subscription(
                    LaserScan,
                    f"/{rid}/lidar1/scan",
                    lambda _m: self._inc(rid, "lidar"),
                    10,
                ),
            ]
        )
        self._rpc_clients[rid] = self.create_client(Trigger, f"/{rid}/mission_cmd")

    def _inc(self, rid: str, key: str) -> None:
        self.counts[rid][key] += 1

    def _on_tf(self, rid: str, msg: TFMessage, is_static: bool) -> None:
        self._inc(rid, "tf_static" if is_static else "tf")
        frames = ingest_tf_message(
            self._tf_buffers[rid], msg, authority=rid, is_static=is_static
        )
        self._seen_frames.update(frames)

    def reset_volatile_counts(self) -> None:
        for rid in self._robot_ids:
            for key in ("hb", "diag", "tf", "cam", "lidar"):
                self.counts[rid][key] = 0

    def call_trigger(self, rid: str, count: int, timeout_s: float) -> tuple[int, float]:
        client = self._rpc_clients[rid]
        if not client.wait_for_service(timeout_sec=timeout_s):
            return 0, 0.0
        ok = 0
        rtts_ms: list[float] = []
        for _ in range(count):
            t0 = time.perf_counter()
            fut = client.call_async(Trigger.Request())
            rclpy.spin_until_future_complete(self, fut, timeout_sec=timeout_s)
            if fut.done() and fut.result() is not None and fut.result().success:
                ok += 1
                rtts_ms.append((time.perf_counter() - t0) * 1000.0)
        mean_ms = sum(rtts_ms) / len(rtts_ms) if rtts_ms else 0.0
        return ok, round(mean_ms, 2)

    def build_summary(self, rpc_count: int, rx_kib_s: float, tx_kib_s: float) -> dict:
        topics = sorted(name for name, _ in self.get_topic_names_and_types())
        robots_summary: dict[str, dict] = {}
        for rid in self._robot_ids:
            cmd_ok, rtt_ms = self.call_trigger(rid, rpc_count, timeout_s=2.0)
            tf_ok, map_y = check_robot_tf_tree(self._tf_buffers[rid])
            robots_summary[rid] = {
                **self.counts[rid],
                "cmd_ok": cmd_ok,
                "rtt_ms": rtt_ms,
                "tf_tree_ok": tf_ok,
                "map_y": map_y,
            }
        telemetry_pubs = [
            f"/{rid}/heartbeat"
            for rid in self._robot_ids
            if self.count_publishers(f"/{rid}/heartbeat") > 0
        ]
        cam_pubs = [
            f"/{rid}/camera1/image_raw"
            for rid in self._robot_ids
            if self.count_publishers(f"/{rid}/camera1/image_raw") > 0
        ]
        lidar_pubs = [
            f"/{rid}/lidar1/scan"
            for rid in self._robot_ids
            if self.count_publishers(f"/{rid}/lidar1/scan") > 0
        ]
        return {
            "rpc_count": rpc_count,
            "visible_topics": topics,
            "telemetry_publishers_visible": telemetry_pubs,
            "camera_publishers_visible": cam_pubs,
            "lidar_publishers_visible": lidar_pubs,
            "frame_prefix_violations": find_prefixed_frames(
                self._seen_frames, self._robot_ids
            ),
            "robots": robots_summary,
            "rx_kib_s": rx_kib_s,
            "tx_kib_s": tx_kib_s,
        }


def spin_for(node: Node, seconds: float) -> float:
    t_start = time.monotonic()
    deadline = t_start + seconds
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.05)
    return max(time.monotonic() - t_start, 0.001)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robots", default="robot_1,robot_2")
    parser.add_argument("--warmup", type=float, default=2.5)
    parser.add_argument("--duration", type=float, default=5.0)
    parser.add_argument("--rpc-count", type=int, default=5)
    parser.add_argument("--out", default="")
    args, ros_args = parser.parse_known_args()

    robot_ids = [r.strip() for r in args.robots.split(",") if r.strip()]
    rclpy.init(args=ros_args)
    node = OperatorProbe(robot_ids)

    try:
        spin_for(node, args.warmup)
        node.reset_volatile_counts()

        rx0, tx0 = read_external_net_bytes()
        elapsed = spin_for(node, args.duration)
        rx1, tx1 = read_external_net_bytes()

        summary = node.build_summary(
            rpc_count=args.rpc_count,
            rx_kib_s=compute_rate_kib_s(rx0, rx1, elapsed),
            tx_kib_s=compute_rate_kib_s(tx0, tx1, elapsed),
        )
        print(json.dumps(summary, indent=2))
        if args.out:
            atomic_write_json(Path(args.out), summary)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
