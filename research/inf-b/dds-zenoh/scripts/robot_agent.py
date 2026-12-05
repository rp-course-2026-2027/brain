#!/usr/bin/env python3
import argparse
import json
import signal
import sys
import time
from pathlib import Path

TESTBED_ROOT = Path(__file__).resolve().parents[1]
if str(TESTBED_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTBED_ROOT))

import rclpy
import tf2_ros
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from isolation_testbed.contracts import (
    LOCAL_ONLY_SENSOR_TOPICS,
    PUBLIC_TELEMETRY_TOPICS,
    find_cross_robot_topics,
    robot_map_y_offset,
    validate_robot_id,
)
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


class RobotAgent(Node):
    def __init__(
        self,
        robot_id: str,
        peer_ids: list[str],
        camera_width: int,
        camera_height: int,
        stats_path: Path,
    ) -> None:
        super().__init__("robot_agent")
        self._robot_id = validate_robot_id(robot_id)
        self._peer_ids = [validate_robot_id(pid) for pid in peer_ids]
        self._map_y = robot_map_y_offset(self._robot_id)
        self._stats_path = stats_path
        self._seq = 0
        self._cmd_count = 0
        self._counters = {
            "local_cam_rx": 0,
            "local_lidar_rx": 0,
            "peer_hb_rx": 0,
            "peer_cam_rx": 0,
            "peer_lidar_rx": 0,
            "peer_tf_rx": 0,
        }
        self._local_tf_buffer = tf2_ros.Buffer()
        self._cam_msg = make_test_image(camera_width, camera_height)
        self._scan_msg = make_test_scan()
        self._peer_subs: list[object] = []

        self._setup_publishers()
        self._setup_local_probes()
        self._setup_peer_probes()
        self._publish_static_tf()
        self._setup_timers()

    def _setup_publishers(self) -> None:
        tf_static_qos = make_tf_static_qos()
        self._hb_pub = self.create_publisher(String, "heartbeat", 10)
        self._diag_pub = self.create_publisher(DiagnosticArray, "diagnostics", 10)
        self._tf_pub = self.create_publisher(TFMessage, "tf", 10)
        self._tf_static_pub = self.create_publisher(
            TFMessage, "tf_static", tf_static_qos
        )
        self._cam_pub = self.create_publisher(Image, "camera1/image_raw", 5)
        self._lidar_pub = self.create_publisher(LaserScan, "lidar1/scan", 10)
        self._cmd_srv = self.create_service(
            Trigger, "mission_cmd", self._on_mission_cmd
        )

    def _setup_local_probes(self) -> None:
        tf_static_qos = make_tf_static_qos()
        self._local_cam_sub = self.create_subscription(
            Image, "camera1/image_raw", lambda _: self._inc("local_cam_rx"), 5
        )
        self._local_lidar_sub = self.create_subscription(
            LaserScan, "lidar1/scan", lambda _: self._inc("local_lidar_rx"), 10
        )
        self._local_tf_sub = self.create_subscription(
            TFMessage,
            "tf",
            lambda msg: ingest_tf_message(
                self._local_tf_buffer, msg, self._robot_id, is_static=False
            ),
            10,
        )
        self._local_tf_static_sub = self.create_subscription(
            TFMessage,
            "tf_static",
            lambda msg: ingest_tf_message(
                self._local_tf_buffer, msg, self._robot_id, is_static=True
            ),
            tf_static_qos,
        )

    def _setup_peer_probes(self) -> None:
        for pid in self._peer_ids:
            self._peer_subs.extend(
                [
                    self.create_subscription(
                        String,
                        f"/{pid}/heartbeat",
                        lambda _: self._inc("peer_hb_rx"),
                        10,
                    ),
                    self.create_subscription(
                        Image,
                        f"/{pid}/camera1/image_raw",
                        lambda _: self._inc("peer_cam_rx"),
                        5,
                    ),
                    self.create_subscription(
                        LaserScan,
                        f"/{pid}/lidar1/scan",
                        lambda _: self._inc("peer_lidar_rx"),
                        10,
                    ),
                    self.create_subscription(
                        TFMessage,
                        f"/{pid}/tf",
                        lambda _: self._inc("peer_tf_rx"),
                        10,
                    ),
                ]
            )

    def _setup_timers(self) -> None:
        self.create_timer(0.2, self._publish_heartbeat)
        self.create_timer(0.5, self._publish_diagnostics)
        self.create_timer(0.1, self._publish_dynamic_tf)
        self.create_timer(0.2, self._publish_camera)
        self.create_timer(0.1, self._publish_lidar)
        self.create_timer(0.4, self._dump_stats)

    def _inc(self, key: str) -> None:
        self._counters[key] += 1

    def _publish_static_tf(self) -> None:
        stamp = self.get_clock().now().to_msg()
        transforms = [
            make_transform(stamp, "base_link", "camera1_link", x=0.25, z=0.35),
            make_transform(stamp, "base_link", "lidar1_link", x=0.30, z=0.10),
        ]
        self._tf_static_pub.publish(TFMessage(transforms=transforms))

    def _publish_dynamic_tf(self) -> None:
        stamp = self.get_clock().now().to_msg()
        transforms = [
            make_transform(stamp, "map", "odom", y=self._map_y),
            make_transform(stamp, "odom", "base_link", x=float(self._seq) * 0.01),
        ]
        self._tf_pub.publish(TFMessage(transforms=transforms))

    def _publish_heartbeat(self) -> None:
        self._seq += 1
        msg = String()
        msg.data = json.dumps(
            {
                "robot_id": self._robot_id,
                "seq": self._seq,
                "ts_ns": time.time_ns(),
            }
        )
        self._hb_pub.publish(msg)

    def _publish_diagnostics(self) -> None:
        status = DiagnosticStatus()
        status.level = DiagnosticStatus.OK
        status.name = f"{self._robot_id}_driver"
        status.message = "ok"
        arr = DiagnosticArray()
        arr.header.stamp = self.get_clock().now().to_msg()
        arr.status = [status]
        self._diag_pub.publish(arr)

    def _publish_camera(self) -> None:
        self._cam_msg.header.stamp = self.get_clock().now().to_msg()
        self._cam_msg.header.frame_id = "camera1_link"
        self._cam_pub.publish(self._cam_msg)

    def _publish_lidar(self) -> None:
        self._scan_msg.header.stamp = self.get_clock().now().to_msg()
        self._lidar_pub.publish(self._scan_msg)

    def _on_mission_cmd(
        self, _req: Trigger.Request, resp: Trigger.Response
    ) -> Trigger.Response:
        self._cmd_count += 1
        resp.success = True
        resp.message = json.dumps(
            {
                "robot_id": self._robot_id,
                "cmd_count": self._cmd_count,
                **self._counters,
            }
        )
        return resp

    def _find_visible_peer_publishers(self, visible_topics: list[str]) -> list[str]:
        probed_suffixes = (*PUBLIC_TELEMETRY_TOPICS, *LOCAL_ONLY_SENSOR_TOPICS)
        candidates = set(
            find_cross_robot_topics(visible_topics, self._robot_id, self._peer_ids)
        )
        for pid in self._peer_ids:
            for suffix in probed_suffixes:
                candidates.add(f"/{pid}/{suffix}")
        return sorted(topic for topic in candidates if self.count_publishers(topic) > 0)

    def _find_visible_peer_services(self) -> list[str]:
        visible_srvs = [name for name, _ in self.get_service_names_and_types()]
        return find_cross_robot_topics(visible_srvs, self._robot_id, self._peer_ids)

    def _dump_stats(self) -> None:
        topics = sorted(name for name, _ in self.get_topic_names_and_types())
        local_tf_ok, local_map_y = check_robot_tf_tree(self._local_tf_buffer)
        payload = {
            "robot_id": self._robot_id,
            "seq": self._seq,
            "cmd_count": self._cmd_count,
            "local_tf_ok": local_tf_ok,
            "local_map_y": local_map_y,
            **self._counters,
            "peer_publishers_visible": self._find_visible_peer_publishers(topics),
            "peer_services_visible": self._find_visible_peer_services(),
            "visible_topics": topics,
        }
        atomic_write_json(self._stats_path, payload)


def parse_peer_ids(single_peer: str, peer_csv: str) -> list[str]:
    merged: list[str] = []
    for raw in [single_peer, *peer_csv.split(",")]:
        item = raw.strip()
        if item and item not in merged:
            merged.append(item)
    return merged


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--robot-id", required=True)
    parser.add_argument("--peer-id", default="")
    parser.add_argument("--peer-ids", default="")
    parser.add_argument("--camera-width", type=int, default=640)
    parser.add_argument("--camera-height", type=int, default=480)
    parser.add_argument("--stats-out", default="/tmp/agent_stats.json")
    args, ros_args = parser.parse_known_args()

    peer_ids = parse_peer_ids(args.peer_id, args.peer_ids)
    rclpy.init(args=ros_args)
    node = RobotAgent(
        robot_id=args.robot_id,
        peer_ids=peer_ids,
        camera_width=args.camera_width,
        camera_height=args.camera_height,
        stats_path=Path(args.stats_out),
    )

    stop = False

    def _handle_sig(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)

    try:
        while rclpy.ok() and not stop:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
