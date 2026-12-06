import sys
import tempfile
import unittest
from pathlib import Path

TESTBED_DIR = Path(__file__).resolve().parents[2] / "research" / "inf-b" / "dds-zenoh"
if str(TESTBED_DIR) not in sys.path:
    sys.path.insert(0, str(TESTBED_DIR))

from isolation_testbed import (
    MAX_ROS_DOMAIN_ID,
    atomic_write_json,
    compute_rate_kib_s,
    find_cross_robot_topics,
    find_prefixed_frames,
    parse_proc_net_dev,
    robot_map_y_offset,
    validate_domain_id,
    validate_robot_id,
)
from isolation_testbed.contracts import MAX_ROS_DOMAIN_ID as _DOMAIN_MAX


class RobotNamespaceAndTfContractTests(unittest.TestCase):
    def test_valid_robot_ids_accepted(self) -> None:
        for valid_id in ("robot_1", "robot_2", "robot_12", "youbot_alpha", "r1"):
            self.assertEqual(validate_robot_id(valid_id), valid_id)

    def test_invalid_robot_ids_rejected(self) -> None:
        invalid_ids = [
            "",
            "/robot_1",
            "robot_1/",
            "Robot_1",
            "robot-1",
            "1_robot",
            "robot%1",
            "robot_*",
            "robot 1",
            "robot/1",
        ]
        for bad_id in invalid_ids:
            with self.subTest(bad_id=bad_id), self.assertRaises(ValueError):
                validate_robot_id(bad_id)
        for non_str in (None, 123, True):  # type: ignore[list-item]
            with self.subTest(non_str=non_str), self.assertRaises(TypeError):
                validate_robot_id(non_str)  # type: ignore[arg-type]

    def test_domain_id_boundaries_and_type_safety(self) -> None:
        self.assertEqual(_DOMAIN_MAX, 232)
        self.assertEqual(validate_domain_id(0), 0)
        self.assertEqual(validate_domain_id(MAX_ROS_DOMAIN_ID), 232)
        for out_of_range in (-1, 233, 999):
            with self.subTest(domain=out_of_range), self.assertRaises(ValueError):
                validate_domain_id(out_of_range)
        for bad_type in (True, False, "0", 1.5, None):  # type: ignore[list-item]
            with self.subTest(bad_type=bad_type), self.assertRaises(TypeError):
                validate_domain_id(bad_type)  # type: ignore[arg-type]

    def test_tf_frames_must_carry_no_robot_prefix(self) -> None:
        canonical_frames = [
            "map",
            "odom",
            "base_link",
            "camera1_link",
            "camera2_link",
            "lidar1_link",
            "lidar2_link",
            "arm1_link_0",
        ]
        robots = ["robot_1", "robot_2", "robot_3"]
        self.assertEqual(find_prefixed_frames(canonical_frames, robots), [])

        bad_frames = [
            "map",
            "robot_1_odom",
            "robot_2_base_link",
            "robot_3/camera1_link",
            "",
        ]
        self.assertEqual(
            find_prefixed_frames(bad_frames, robots),
            ["", "robot_1_odom", "robot_2_base_link", "robot_3/camera1_link"],
        )

    def test_robot_map_y_offsets_are_distinct_across_fleet(self) -> None:
        robots = [f"robot_{idx}" for idx in range(1, 9)]
        offsets = [robot_map_y_offset(rid) for rid in robots]
        self.assertEqual(offsets, [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0])
        self.assertEqual(len(set(offsets)), len(robots))

    def test_cross_robot_topic_detection_respects_namespace_boundaries(self) -> None:
        visible = [
            "/parameter_events",
            "/rosout",
            "/robot_1/heartbeat",
            "/robot_1/tf",
            "/robot_10/heartbeat",
            "/robot_2/camera1/image_raw",
        ]
        self.assertEqual(
            find_cross_robot_topics(visible, "robot_1", ["robot_2", "robot_3"]),
            ["/robot_2/camera1/image_raw"],
        )
        self.assertEqual(
            find_cross_robot_topics(visible, "robot_2", ["robot_1"]),
            ["/robot_1/heartbeat", "/robot_1/tf"],
        )


class NetworkMetricsContractTests(unittest.TestCase):
    def test_parse_proc_net_dev_excludes_loopback_and_handles_tight_colons(
        self,
    ) -> None:
        sample = (
            "Inter-|   Receive                                                |  Transmit\n"
            " face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed\n"
            "    lo: 999999999  5000    0    0    0     0          0         0 999999999  5000    0    0    0     0       0          0\n"
            "  eth0:1048576     1024    0    0    0     0          0         3   524288     512    0    0    0     0       0          0\n"
            " wlan0:   2048       16    0    0    0     0          0         0     1024       8    0    0    0     0       0          0\n"
        )
        rx, tx = parse_proc_net_dev(sample)
        self.assertEqual(rx, 1048576 + 2048)
        self.assertEqual(tx, 524288 + 1024)

    def test_parse_proc_net_dev_rejects_corrupt_row(self) -> None:
        corrupt = "h1\nh2\neth0: 100 200 300\n"
        with self.assertRaises(ValueError):
            parse_proc_net_dev(corrupt)

    def test_compute_rate_kib_s_validates_elapsed_and_clamps_reset(self) -> None:
        self.assertEqual(compute_rate_kib_s(1024, 1024 + 51200, 5.0), 10.0)
        self.assertEqual(compute_rate_kib_s(5000, 1000, 2.0), 0.0)
        for bad_elapsed in (0.0, -1.0):
            with self.assertRaises(ValueError):
                compute_rate_kib_s(0, 1024, bad_elapsed)

    def test_atomic_write_json_persists_cleanly_without_leftover_tmp(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "nested" / "stats.json"
            atomic_write_json(target, {"robot_id": "robot_1", "seq": 7})
            self.assertTrue(target.is_file())
            siblings = list(target.parent.iterdir())
            self.assertEqual(siblings, [target])

    def test_run_benchmarks_creates_per_run_subdir_without_deleting_base_dir(
        self,
    ) -> None:
        script_text = (TESTBED_DIR / "scripts" / "run_benchmarks.sh").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("rm -rf", script_text)
        self.assertIn("mktemp -d", script_text)
        self.assertIn("RUN_RESULTS_DIR=", script_text)


if __name__ == "__main__":
    unittest.main()
