import copy
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

TESTBED_DIR = (
    Path(__file__).resolve().parents[2] / "research" / "inf-b" / "multi-robot-tf"
)
if str(TESTBED_DIR) not in sys.path:
    sys.path.insert(0, str(TESTBED_DIR))

from tf_testbed.contracts import (
    EXPECTED_YOUBOT_KINEMATIC_TARGETS,
    evaluate_tf_scenario,
    find_frame_prefix_violations,
    prefix_frame_for_viz,
    robot_map_y,
)
from tf_testbed.relay import rewrite_transform_frames


def _valid_namespaced_result() -> dict:
    return {
        "scenario": "namespaced-tf-zenoh",
        "global_tf_publishers": 0,
        "global_tf_static_publishers": 0,
        "frame_prefix_violations": [],
        "robots": {
            "robot_1": {
                "resolved_targets": list(EXPECTED_YOUBOT_KINEMATIC_TARGETS),
                "all_targets_resolved": True,
                "base_link_map_y": 1.0,
            },
            "robot_2": {
                "resolved_targets": list(EXPECTED_YOUBOT_KINEMATIC_TARGETS),
                "all_targets_resolved": True,
                "base_link_map_y": 2.0,
            },
            "robot_3": {
                "resolved_targets": list(EXPECTED_YOUBOT_KINEMATIC_TARGETS),
                "all_targets_resolved": True,
                "base_link_map_y": 3.0,
            },
        },
        "fleet_viz": {
            "all_robots_resolved": True,
            "robot_arm1_ee_y": {
                "robot_1": 1.08,
                "robot_2": 2.08,
                "robot_3": 3.08,
            },
        },
    }


class MultiRobotTfContractTests(unittest.TestCase):
    def test_youbot_urdf_contains_no_robot_prefixes_and_all_hardware_links(
        self,
    ) -> None:
        root = ET.fromstring(
            (TESTBED_DIR / "urdf" / "youbot_minimal.urdf").read_text(encoding="utf-8")
        )
        links = [el.attrib["name"] for el in root.findall("link")]
        self.assertEqual(
            find_frame_prefix_violations(links, ("robot_1", "robot_2", "robot_3")), []
        )
        for required in (
            "base_link",
            "arm1_ee_link",
            "arm2_ee_link",
            "camera1_link",
            "camera2_link",
            "lidar1_link",
            "lidar2_link",
        ):
            self.assertIn(required, links)

    def test_launch_file_applies_namespace_and_tf_remappings(self) -> None:
        launch_txt = (TESTBED_DIR / "launch" / "robot_tf_bringup.launch.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("PushRosNamespace(robot_id)", launch_txt)
        self.assertIn('SetRemap(src="/tf", dst="tf")', launch_txt)
        self.assertIn('SetRemap(src="/tf_static", dst="tf_static")', launch_txt)
        self.assertIn('package="robot_state_publisher"', launch_txt)

    def test_benchmark_script_uses_non_destructive_per_run_directory(self) -> None:
        script_txt = (TESTBED_DIR / "scripts" / "run_tf_benchmarks.sh").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("rm -rf", script_txt)
        self.assertIn("mktemp -d", script_txt)

    def test_viz_relay_keeps_shared_map_root_and_prefixes_robot_frames(self) -> None:
        self.assertEqual(prefix_frame_for_viz("robot_1", "map"), "map")
        self.assertEqual(prefix_frame_for_viz("robot_1", "odom"), "robot_1/odom")
        self.assertEqual(
            prefix_frame_for_viz("robot_2", "robot_2/base_link"), "robot_2/base_link"
        )
        self.assertEqual(
            rewrite_transform_frames("robot_1", "map", "odom"),
            ("map", "robot_1/odom"),
        )
        self.assertEqual(
            rewrite_transform_frames("robot_2", "odom", "base_link"),
            ("robot_2/odom", "robot_2/base_link"),
        )

    def test_scenario_evaluator_passes_valid_and_catches_regressions(self) -> None:
        self.assertEqual(robot_map_y("robot_3"), 3.0)
        collision = {
            "global_tf_publishers": 4,
            "distinct_base_link_y_buckets": 2,
        }
        self.assertEqual(evaluate_tf_scenario("global-tf-collision", collision), [])

        valid = _valid_namespaced_result()
        self.assertEqual(evaluate_tf_scenario("namespaced-tf-zenoh", valid), [])

        leaked_global = copy.deepcopy(valid)
        leaked_global["global_tf_publishers"] = 1
        self.assertGreater(
            len(evaluate_tf_scenario("namespaced-tf-zenoh", leaked_global)), 0
        )

        wrong_viz = copy.deepcopy(valid)
        wrong_viz["fleet_viz"]["robot_arm1_ee_y"]["robot_2"] = 1.08
        self.assertGreater(
            len(evaluate_tf_scenario("namespaced-tf-zenoh", wrong_viz)), 0
        )


if __name__ == "__main__":
    unittest.main()
