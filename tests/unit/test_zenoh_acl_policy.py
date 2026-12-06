import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

TESTBED_DIR = Path(__file__).resolve().parents[2] / "research" / "inf-b" / "dds-zenoh"
CONFIGS_DIR = TESTBED_DIR / "configs"
if str(TESTBED_DIR) not in sys.path:
    sys.path.insert(0, str(TESTBED_DIR))

from isolation_testbed import (
    LOCAL_ONLY_SENSOR_TOPICS,
    PUBLIC_RPC_SERVICES,
    PUBLIC_TELEMETRY_TOPICS,
    build_hub_router_config,
    build_robot_router_config,
    evaluate_acl,
    mangle_ros_name,
    zenoh_key_matches,
)


class ZenohKeyExpressionMatcherTests(unittest.TestCase):
    def test_wildcards_do_not_match_verbatim_at_prefixed_chunks(self) -> None:
        self.assertTrue(zenoh_key_matches("**", "0/robot_1/heartbeat/Type/RIHS01_abc"))
        self.assertFalse(
            zenoh_key_matches("**", "@ros2_lv/0/zid/1/2/NN/%/%robot_1/agent")
        )
        self.assertFalse(
            zenoh_key_matches(
                "0/robot_1/tf_static/**",
                "0/robot_1/tf_static/Type/Hash/@adv/pub/0",
            )
        )
        self.assertTrue(
            zenoh_key_matches("@ros2_lv/0/**", "@ros2_lv/0/zid/1/2/NN/%/%robot_1/agent")
        )
        self.assertTrue(
            zenoh_key_matches("**/@adv/**", "0/robot_1/tf_static/Type/Hash/@adv/pub/0")
        )
        self.assertTrue(
            zenoh_key_matches(
                "@ros2_lv/0/*/*/*/MP/*/*/*/%$*%heartbeat/**",
                "@ros2_lv/0/zid/1/2/MP/%/%robot_3/agent/%robot_3%heartbeat/String/H/Q",
            )
        )
        with self.assertRaises(ValueError):
            zenoh_key_matches("%*%heartbeat", "%robot_1%heartbeat")


class ZenohHubRouterAclTests(unittest.TestCase):
    def setUp(self) -> None:
        self.hub_cfg = build_hub_router_config()

    def test_hub_blocks_sensors_and_global_tf_while_permitting_fleet_contracts(
        self,
    ) -> None:
        for sensor in LOCAL_ONLY_SENSOR_TOPICS:
            s_key = f"0/robot_1/{sensor}/Msg/RIHS01_x"
            s_lv = f"@ros2_lv/0/zid/1/2/MP/%/%robot_1/drv/{mangle_ros_name(f'/robot_1/{sensor}')}/Msg/H/Q"
            self.assertEqual(
                evaluate_acl(self.hub_cfg, "eth0", "ingress", "put", s_key), "deny"
            )
            self.assertEqual(
                evaluate_acl(self.hub_cfg, "eth0", "ingress", "liveliness_token", s_lv),
                "deny",
            )

        self.assertEqual(
            evaluate_acl(self.hub_cfg, "eth0", "ingress", "put", "0/tf/TFMessage/H"),
            "deny",
        )
        self.assertEqual(
            evaluate_acl(
                self.hub_cfg,
                "eth0",
                "ingress",
                "liveliness_token",
                "@ros2_lv/0/zid/1/2/MP/%/%/rogue/%tf/TFMessage/H/Q",
            ),
            "deny",
        )

        for rid in ("robot_1", "robot_2", "robot_3"):
            hb_key = f"0/{rid}/heartbeat/String/RIHS01_s"
            hb_lv = f"@ros2_lv/0/zid/1/2/MP/%/%{rid}/agent/%{rid}%heartbeat/String/H/Q"
            rpc_key = f"0/{rid}/mission_cmd/Trigger/RIHS01_t"
            self.assertEqual(
                evaluate_acl(self.hub_cfg, "eth0", "ingress", "put", hb_key), "allow"
            )
            self.assertEqual(
                evaluate_acl(self.hub_cfg, "eth0", "egress", "liveliness_token", hb_lv),
                "allow",
            )
            self.assertEqual(
                evaluate_acl(self.hub_cfg, "eth0", "ingress", "query", rpc_key),
                "allow",
            )


class CheckedInConfigsContractTests(unittest.TestCase):
    def test_zenoh_router_configs_on_disk_match_contract_builder(self) -> None:
        hub_disk = json.loads(
            (CONFIGS_DIR / "zenoh_hub_router.json5").read_text(encoding="utf-8")
        )
        r1_disk = json.loads(
            (CONFIGS_DIR / "zenoh_robot1_router.json5").read_text(encoding="utf-8")
        )
        self.assertEqual(hub_disk, build_hub_router_config())
        self.assertEqual(
            r1_disk,
            build_robot_router_config("robot_1", "tcp/10.242.30.10:7447"),
        )
        self.assertFalse(hub_disk["scouting"]["multicast"]["enabled"])
        self.assertFalse(r1_disk["scouting"]["multicast"]["enabled"])
        self.assertEqual(hub_disk["listen"]["endpoints"], ["tcp/0.0.0.0:7447"])
        self.assertEqual(r1_disk["listen"]["endpoints"], ["tcp/127.0.0.1:7447"])
        self.assertEqual(r1_disk["access_control"]["default_permission"], "deny")

    def test_dds_xml_profiles_disable_multicast_and_set_super_client(self) -> None:
        cyc_root = ET.fromstring(
            (CONFIGS_DIR / "cyclonedds_unicast.xml").read_text(encoding="utf-8")
        )
        ns = {"c": "https://cdds.io/config"}
        allow_mcast = cyc_root.find(".//c:AllowMulticast", ns)
        self.assertIsNotNone(allow_mcast)
        assert allow_mcast is not None
        self.assertEqual(allow_mcast.text, "false")

        for fname, expected_ip in (
            ("fastdds_super_client.xml", "10.242.0.5"),
            ("fastdds_wan_super_client.xml", "10.242.30.5"),
        ):
            root = ET.fromstring((CONFIGS_DIR / fname).read_text(encoding="utf-8"))
            f_ns = {"f": "http://www.eprosima.com"}
            proto = root.find(".//f:discoveryProtocol", f_ns)
            addr = root.find(".//f:udpv4/f:address", f_ns)
            self.assertIsNotNone(proto)
            self.assertIsNotNone(addr)
            assert proto is not None and addr is not None
            self.assertEqual(proto.text, "SUPER_CLIENT")
            self.assertEqual(addr.text, expected_ip)

    def test_compose_invokes_shell_entrypoints_via_bash(self) -> None:
        compose_text = (TESTBED_DIR / "compose.yaml").read_text(encoding="utf-8")
        self.assertNotIn(
            'command: ["/testbed/scripts/start_zenoh_robot.sh"]', compose_text
        )
        self.assertEqual(
            compose_text.count(
                'command: ["bash", "/testbed/scripts/start_zenoh_robot.sh"]'
            ),
            3,
        )


class ZenohAclSecurityPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.r1_cfg = build_robot_router_config(
            "robot_1", "tcp/10.242.30.10:7447", domain_id=0, wan_iface="eth0"
        )

    def test_loopback_allows_all_local_sensors_tf_static_cache_and_liveliness(
        self,
    ) -> None:
        local_keys = [
            "0/robot_1/camera1/image_raw/Image/RIHS01_img",
            "0/robot_1/lidar1/scan/LaserScan/RIHS01_scan",
            "0/robot_1/tf_static/TFMessage/RIHS01_tf/@adv/pub/001",
            "@ros2_lv/0/zid/1/2/MP/%/%robot_1/cam_drv/%robot_1%camera1%image_raw/Image/Hash/QoS",
        ]
        for key in local_keys:
            for flow in ("ingress", "egress"):
                for msg in ("put", "declare_subscriber", "query", "liveliness_token"):
                    if key.startswith("@ros2_lv") and msg != "liveliness_token":
                        continue
                    self.assertEqual(
                        evaluate_acl(self.r1_cfg, "lo", flow, msg, key),
                        "allow",
                        msg=f"lo blocked {flow} {msg} on {key}",
                    )

    def test_wan_blocks_all_high_bandwidth_sensor_data_and_liveliness(self) -> None:
        for sensor in LOCAL_ONLY_SENSOR_TOPICS:
            data_key = f"0/robot_1/{sensor}/SensorMsg/RIHS01_hash"
            mangled = mangle_ros_name(f"/robot_1/{sensor}")
            mp_key = (
                f"@ros2_lv/0/zid/1/2/MP/%/%robot_1/drv/{mangled}/SensorMsg/Hash/QoS"
            )
            ms_key = f"@ros2_lv/0/zid/9/8/MS/%/%operator_pc/probe/{mangled}/SensorMsg/Hash/QoS"

            self.assertEqual(
                evaluate_acl(self.r1_cfg, "eth0", "egress", "put", data_key),
                "deny",
            )
            self.assertEqual(
                evaluate_acl(
                    self.r1_cfg, "eth0", "ingress", "declare_subscriber", data_key
                ),
                "deny",
            )
            self.assertEqual(
                evaluate_acl(self.r1_cfg, "eth0", "egress", "liveliness_token", mp_key),
                "deny",
            )
            self.assertEqual(
                evaluate_acl(
                    self.r1_cfg, "eth0", "ingress", "liveliness_token", ms_key
                ),
                "deny",
            )

    def test_wan_allows_telemetry_egress_and_blocks_external_telemetry_spoofing(
        self,
    ) -> None:
        for topic in PUBLIC_TELEMETRY_TOPICS:
            data_key = f"0/robot_1/{topic}/MsgType/RIHS01_hash"
            self.assertEqual(
                evaluate_acl(self.r1_cfg, "eth0", "egress", "put", data_key),
                "allow",
            )
            self.assertEqual(
                evaluate_acl(
                    self.r1_cfg, "eth0", "ingress", "declare_subscriber", data_key
                ),
                "allow",
            )
            self.assertEqual(
                evaluate_acl(self.r1_cfg, "eth0", "ingress", "put", data_key),
                "deny",
                msg=f"WAN ingress put must be denied on {topic} to prevent spoofing",
            )

        tf_static_key = "0/robot_1/tf_static/TFMessage/RIHS01_tf"
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "egress", "reply", tf_static_key),
            "allow",
        )
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "ingress", "reply", tf_static_key),
            "deny",
        )

        adv_key = "0/robot_1/tf_static/TFMessage/RIHS01_tf/@adv/pub/zid_1/_"
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "ingress", "query", adv_key),
            "allow",
        )
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "ingress", "liveliness_query", adv_key),
            "allow",
        )
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "egress", "declare_queryable", adv_key),
            "allow",
        )
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "egress", "liveliness_token", adv_key),
            "allow",
        )
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "ingress", "put", adv_key),
            "deny",
        )

    def test_wan_allows_rpc_calls_and_blocks_service_hijacking(self) -> None:
        for srv in PUBLIC_RPC_SERVICES:
            srv_key = f"0/robot_1/{srv}/Trigger/RIHS01_srv"
            self.assertEqual(
                evaluate_acl(self.r1_cfg, "eth0", "ingress", "query", srv_key),
                "allow",
            )
            self.assertEqual(
                evaluate_acl(
                    self.r1_cfg, "eth0", "egress", "declare_queryable", srv_key
                ),
                "allow",
            )
            self.assertEqual(
                evaluate_acl(self.r1_cfg, "eth0", "egress", "reply", srv_key),
                "allow",
            )
            self.assertEqual(
                evaluate_acl(
                    self.r1_cfg, "eth0", "ingress", "declare_queryable", srv_key
                ),
                "deny",
            )

    def test_wan_blocks_peer_robot_and_global_tf_while_allowing_any_operator_ns(
        self,
    ) -> None:
        peer_data = "0/robot_2/heartbeat/String/RIHS01_str"
        peer_lv = "@ros2_lv/0/zid/1/2/MP/%/%robot_2/agent/%robot_2%heartbeat/String/H/Q"
        op_peer_sub_lv = (
            "@ros2_lv/0/zid/5/6/MS/%/%operator_pc/probe/%robot_2%heartbeat/String/H/Q"
        )
        global_tf_data = "0/tf/TFMessage/RIHS01_tf"
        global_tf_lv = "@ros2_lv/0/zid/1/2/MP/%/%/bad_node/%tf/TFMessage/H/Q"

        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "ingress", "put", peer_data),
            "deny",
        )
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "ingress", "liveliness_token", peer_lv),
            "deny",
        )
        self.assertEqual(
            evaluate_acl(
                self.r1_cfg, "eth0", "ingress", "liveliness_token", op_peer_sub_lv
            ),
            "deny",
        )
        self.assertEqual(
            evaluate_acl(self.r1_cfg, "eth0", "egress", "put", global_tf_data),
            "deny",
        )
        self.assertEqual(
            evaluate_acl(
                self.r1_cfg, "eth0", "egress", "liveliness_token", global_tf_lv
            ),
            "deny",
        )

        root_ns_cli = (
            "@ros2_lv/0/zid/9/1/SC/%/%/_ros2cli_123/%robot_1%mission_cmd/Trigger/H/Q"
        )
        named_ns_cli = "@ros2_lv/0/zid/9/1/SC/%/%operator_pc/probe/%robot_1%mission_cmd/Trigger/H/Q"
        self.assertEqual(
            evaluate_acl(
                self.r1_cfg, "eth0", "ingress", "liveliness_token", root_ns_cli
            ),
            "allow",
        )
        self.assertEqual(
            evaluate_acl(
                self.r1_cfg, "eth0", "ingress", "liveliness_token", named_ns_cli
            ),
            "allow",
        )


if __name__ == "__main__":
    unittest.main()
