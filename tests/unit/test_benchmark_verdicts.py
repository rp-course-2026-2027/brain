import copy
import sys
import unittest
from collections.abc import Callable
from pathlib import Path

TESTBED_DIR = Path(__file__).resolve().parents[2] / "research" / "inf-b" / "dds-zenoh"
if str(TESTBED_DIR) not in sys.path:
    sys.path.insert(0, str(TESTBED_DIR))

from isolation_testbed import (
    evaluate_scenario_result,
    format_markdown_summary,
)


def _make_robot_stat(rid: str, idx: int) -> dict:
    return {
        "robot_id": rid,
        "local_cam_rx": 30,
        "local_lidar_rx": 60,
        "local_tf_ok": True,
        "local_map_y": float(idx),
        "peer_hb_rx": 0,
        "peer_cam_rx": 0,
        "peer_lidar_rx": 0,
        "peer_tf_rx": 0,
        "peer_publishers_visible": [],
        "peer_services_visible": [],
    }


def _make_zenoh_record(robot_ids: tuple[str, ...] = ("robot_1", "robot_2")) -> dict:
    robots_map = {
        rid: {
            "hb": 25,
            "diag": 10,
            "tf": 50,
            "tf_static": 1,
            "cam": 0,
            "lidar": 0,
            "cmd_ok": 5,
            "rtt_ms": 2.1,
            "tf_tree_ok": True,
            "map_y": float(idx),
        }
        for idx, rid in enumerate(robot_ids, start=1)
    }
    robot_stats = {
        rid: _make_robot_stat(rid, idx) for idx, rid in enumerate(robot_ids, start=1)
    }
    return {
        "scenario_id": "zenoh-lan-wan",
        "udp_mcast_pkts": 0,
        "cli_default_ns_rpc_ok": True,
        "loopback_multiproc_ok": True,
        "wan_spoof_defense_ok": True,
        "hub_restart_local_cam_delta": 20,
        "robot_stats": robot_stats,
        "probe": {
            "rpc_count": 5,
            "visible_topics": [f"/{r}/heartbeat" for r in robot_ids],
            "telemetry_publishers_visible": [f"/{r}/heartbeat" for r in robot_ids],
            "camera_publishers_visible": [],
            "lidar_publishers_visible": [],
            "frame_prefix_violations": [],
            "robots": robots_map,
            "rx_kib_s": 8.5,
            "tx_kib_s": 1.2,
        },
    }


class BenchmarkScenarioVerdictTests(unittest.TestCase):
    def test_valid_zenoh_scenarios_pass_strict_contract(self) -> None:
        rec = _make_zenoh_record()
        self.assertEqual(evaluate_scenario_result("zenoh-lan-wan", rec), [])
        self.assertEqual(evaluate_scenario_result("zenoh-netem", rec), [])
        self.assertEqual(evaluate_scenario_result("zenoh-hub-restart", rec), [])

        scale_rec = _make_zenoh_record(("robot_1", "robot_2", "robot_3"))
        self.assertEqual(evaluate_scenario_result("zenoh-scale-tf", scale_rec), [])

    def test_zenoh_verdict_fails_on_any_single_contract_regression(self) -> None:
        mutations: list[tuple[str, Callable[[dict], object]]] = [
            (
                "camera_frame_leak",
                lambda r: r["probe"]["robots"]["robot_1"].update({"cam": 1}),
            ),
            (
                "lidar_scan_leak",
                lambda r: r["probe"]["robots"]["robot_2"].update({"lidar": 1}),
            ),
            (
                "camera_pub_graph_leak",
                lambda r: r["probe"].update(
                    {"camera_publishers_visible": ["/robot_1/camera1/image_raw"]}
                ),
            ),
            (
                "r1_cross_robot_msg_leak",
                lambda r: r["robot_stats"]["robot_1"].update({"peer_hb_rx": 1}),
            ),
            (
                "r2_cross_robot_msg_leak",
                lambda r: r["robot_stats"]["robot_2"].update({"peer_tf_rx": 1}),
            ),
            (
                "r2_cross_robot_service_leak",
                lambda r: r["robot_stats"]["robot_2"].update(
                    {"peer_services_visible": ["/robot_1/mission_cmd"]}
                ),
            ),
            (
                "tf_tree_broken",
                lambda r: r["probe"]["robots"]["robot_2"].update({"tf_tree_ok": False}),
            ),
            (
                "tf_map_y_cross_talk",
                lambda r: r["probe"]["robots"]["robot_2"].update({"map_y": 1.0}),
            ),
            (
                "prefixed_tf_frame",
                lambda r: r["probe"].update(
                    {"frame_prefix_violations": ["robot_1_odom"]}
                ),
            ),
            (
                "bandwidth_spike",
                lambda r: r["probe"].update({"rx_kib_s": 250.0}),
            ),
            (
                "udp_multicast_leak",
                lambda r: r.update({"udp_mcast_pkts": 2}),
            ),
            (
                "default_ns_cli_broken",
                lambda r: r.update({"cli_default_ns_rpc_ok": False}),
            ),
            (
                "loopback_multiproc_broken",
                lambda r: r.update({"loopback_multiproc_ok": False}),
            ),
            (
                "wan_spoof_defense_broken",
                lambda r: r.update({"wan_spoof_defense_ok": False}),
            ),
            (
                "onboard_loopback_dead",
                lambda r: r["robot_stats"]["robot_2"].update({"local_cam_rx": 0}),
            ),
        ]

        for name, mutate in mutations:
            with self.subTest(regression=name):
                broken = copy.deepcopy(_make_zenoh_record())
                mutate(broken)
                violations = evaluate_scenario_result("zenoh-lan-wan", broken)
                self.assertGreater(
                    len(violations),
                    0,
                    msg=f"Regression {name} was not caught by scenario evaluator",
                )

    def test_hub_restart_fails_if_onboard_camera_loop_stalls(self) -> None:
        stalled = _make_zenoh_record()
        stalled["hub_restart_local_cam_delta"] = 2
        violations = evaluate_scenario_result("zenoh-hub-restart", stalled)
        self.assertTrue(any("local_cam_delta" in v for v in violations))

    def test_dds_scenarios_enforce_expected_flood_and_nat_contracts(self) -> None:
        dds_lan = _make_zenoh_record()
        dds_lan["udp_mcast_pkts"] = 9
        dds_lan["probe"]["rx_kib_s"] = 9300.0
        for rid in ("robot_1", "robot_2"):
            dds_lan["probe"]["robots"][rid].update({"cam": 25, "lidar": 50})
            dds_lan["robot_stats"][rid].update({"peer_hb_rx": 25, "peer_cam_rx": 25})
        self.assertEqual(evaluate_scenario_result("dds-baseline", dds_lan), [])

        dds_ucast = copy.deepcopy(dds_lan)
        dds_ucast["udp_mcast_pkts"] = 0
        self.assertEqual(evaluate_scenario_result("dds-cyclone-unicast", dds_ucast), [])
        self.assertEqual(
            evaluate_scenario_result("dds-discovery-server", dds_ucast), []
        )

        dds_sp = copy.deepcopy(dds_ucast)
        for rid in ("robot_1", "robot_2"):
            dds_sp["robot_stats"][rid].update({"peer_hb_rx": 0, "peer_cam_rx": 0})
        self.assertEqual(evaluate_scenario_result("dds-static-peers", dds_sp), [])

        nat_rec = _make_zenoh_record()
        nat_rec["probe"]["telemetry_publishers_visible"] = []
        for rid in ("robot_1", "robot_2"):
            nat_rec["probe"]["robots"][rid] = {
                "hb": 0,
                "diag": 0,
                "tf": 0,
                "tf_static": 0,
                "cam": 0,
                "lidar": 0,
                "cmd_ok": 0,
                "rtt_ms": 0.0,
                "tf_tree_ok": False,
                "map_y": None,
            }
        self.assertEqual(evaluate_scenario_result("dds-nat", nat_rec), [])

        unexpected_delivery = copy.deepcopy(nat_rec)
        unexpected_delivery["probe"]["robots"]["robot_1"]["hb"] = 5
        self.assertGreater(
            len(evaluate_scenario_result("dds-nat", unexpected_delivery)), 0
        )

    def test_markdown_summary_renders_all_columns(self) -> None:
        md = format_markdown_summary([_make_zenoh_record()])
        self.assertIn("5a. Zenoh", md)
        self.assertIn("5/5, 5/5", md)
        self.assertIn("Y/Y", md)


if __name__ == "__main__":
    unittest.main()
