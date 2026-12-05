import math
from dataclasses import dataclass

from isolation_testbed.contracts import robot_map_y_offset


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    label: str
    expected_robots: tuple[str, ...]
    reachable_robots: tuple[str, ...]
    expect_peer_isolation: bool
    expect_sensor_containment: bool
    expect_zero_udp_mcast: bool
    max_rx_kib_s: float | None = None
    min_rx_kib_s: float | None = None
    min_hub_restart_cam_delta: int = 0
    require_default_ns_cli: bool = False
    require_loopback_multiproc: bool = False
    require_wan_spoof_defense: bool = False


SCENARIO_SPECS: dict[str, ScenarioSpec] = {
    "dds-baseline": ScenarioSpec(
        scenario_id="dds-baseline",
        label="1. DDS Baseline (Shared LAN, DOMAIN_ID=0)",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=("robot_1", "robot_2"),
        expect_peer_isolation=False,
        expect_sensor_containment=False,
        expect_zero_udp_mcast=False,
        min_rx_kib_s=4000.0,
    ),
    "dds-domain": ScenarioSpec(
        scenario_id="dds-domain",
        label="2. DDS Separate ROS_DOMAIN_ID (1 vs 2)",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=("robot_1",),
        expect_peer_isolation=True,
        expect_sensor_containment=False,
        expect_zero_udp_mcast=False,
        min_rx_kib_s=2000.0,
    ),
    "dds-cyclone-unicast": ScenarioSpec(
        scenario_id="dds-cyclone-unicast",
        label="3a. CycloneDDS Unicast XML (AllowMulticast=false)",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=("robot_1", "robot_2"),
        expect_peer_isolation=False,
        expect_sensor_containment=False,
        expect_zero_udp_mcast=True,
        min_rx_kib_s=4000.0,
    ),
    "dds-static-peers": ScenarioSpec(
        scenario_id="dds-static-peers",
        label="3b. FastDDS Hub-Spoke Static Peers (DISCOVERY_RANGE=LOCALHOST)",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=("robot_1", "robot_2"),
        expect_peer_isolation=True,
        expect_sensor_containment=False,
        expect_zero_udp_mcast=True,
        min_rx_kib_s=4000.0,
    ),
    "dds-discovery-server": ScenarioSpec(
        scenario_id="dds-discovery-server",
        label="3c. FastDDS Discovery Server v2 (SUPER_CLIENT LAN)",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=("robot_1", "robot_2"),
        expect_peer_isolation=False,
        expect_sensor_containment=False,
        expect_zero_udp_mcast=True,
        min_rx_kib_s=4000.0,
    ),
    "dds-nat": ScenarioSpec(
        scenario_id="dds-nat",
        label="4. FastDDS Discovery Server across NAT / WAN",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=(),
        expect_peer_isolation=True,
        expect_sensor_containment=True,
        expect_zero_udp_mcast=True,
        max_rx_kib_s=20.0,
    ),
    "zenoh-lan-wan": ScenarioSpec(
        scenario_id="zenoh-lan-wan",
        label="5a. Zenoh (Local + Hub Routers + ACL across NAT)",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=("robot_1", "robot_2"),
        expect_peer_isolation=True,
        expect_sensor_containment=True,
        expect_zero_udp_mcast=True,
        max_rx_kib_s=60.0,
        require_default_ns_cli=True,
        require_loopback_multiproc=True,
        require_wan_spoof_defense=True,
    ),
    "zenoh-netem": ScenarioSpec(
        scenario_id="zenoh-netem",
        label="5b. Zenoh under Degraded Wi-Fi/WAN (40+-10ms, 5% loss)",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=("robot_1", "robot_2"),
        expect_peer_isolation=True,
        expect_sensor_containment=True,
        expect_zero_udp_mcast=True,
        max_rx_kib_s=60.0,
    ),
    "zenoh-hub-restart": ScenarioSpec(
        scenario_id="zenoh-hub-restart",
        label="5c. Zenoh Hub Restart Resilience",
        expected_robots=("robot_1", "robot_2"),
        reachable_robots=("robot_1", "robot_2"),
        expect_peer_isolation=True,
        expect_sensor_containment=True,
        expect_zero_udp_mcast=True,
        max_rx_kib_s=60.0,
        min_hub_restart_cam_delta=10,
    ),
    "zenoh-scale-tf": ScenarioSpec(
        scenario_id="zenoh-scale-tf",
        label="5d. Zenoh 3-Robot Multi-TF Scaling across NAT (Issue #45)",
        expected_robots=("robot_1", "robot_2", "robot_3"),
        reachable_robots=("robot_1", "robot_2", "robot_3"),
        expect_peer_isolation=True,
        expect_sensor_containment=True,
        expect_zero_udp_mcast=True,
        max_rx_kib_s=90.0,
    ),
}


def _check_single_robot_isolation(
    spec: ScenarioSpec, rid: str, rstats: dict
) -> list[str]:
    errs: list[str] = []
    if rstats.get("local_cam_rx", 0) <= 0 or rstats.get("local_lidar_rx", 0) <= 0:
        errs.append(
            f"{rid} onboard local camera/lidar perception loop did not receive data"
        )
    if not rstats.get("local_tf_ok", False):
        errs.append(
            f"{rid} onboard local tf2_ros.Buffer failed to resolve REQUIRED_TF_LINKS"
        )
    local_y = rstats.get("local_map_y")
    expected_y = robot_map_y_offset(rid)
    if local_y is None or not math.isclose(local_y, expected_y, abs_tol=0.05):
        errs.append(f"{rid} onboard local_map_y={local_y}, expected {expected_y}")

    peer_msgs = (
        rstats.get("peer_hb_rx", 0)
        + rstats.get("peer_cam_rx", 0)
        + rstats.get("peer_lidar_rx", 0)
        + rstats.get("peer_tf_rx", 0)
    )
    peer_pubs = rstats.get("peer_publishers_visible", [])
    peer_srvs = rstats.get("peer_services_visible", [])
    if spec.expect_peer_isolation:
        if peer_msgs != 0:
            errs.append(f"expected 0 cross-robot messages on {rid}, got {peer_msgs}")
        if peer_pubs:
            errs.append(f"expected 0 peer publishers visible on {rid}, got {peer_pubs}")
        if peer_srvs:
            errs.append(f"expected 0 peer services visible on {rid}, got {peer_srvs}")
    elif peer_msgs == 0:
        errs.append(
            f"expected cross-robot leakage on {rid} in unisolated DDS scenario, got 0"
        )
    return errs


def _check_fleet_peer_isolation(spec: ScenarioSpec, robot_stats: dict) -> list[str]:
    errs: list[str] = []
    for rid in spec.expected_robots:
        rstats = robot_stats.get(rid)
        if not isinstance(rstats, dict):
            errs.append(f"missing onboard robot_stats entry for {rid}")
            continue
        errs.extend(_check_single_robot_isolation(spec, rid, rstats))
    return errs


def _check_operator_reachability(spec: ScenarioSpec, probe: dict) -> list[str]:
    errs: list[str] = []
    robots_data = probe.get("robots", {})
    rpc_target = probe.get("rpc_count", 5)

    if probe.get("frame_prefix_violations"):
        errs.append(f"TF frame prefix violations: {probe['frame_prefix_violations']}")

    for rid in spec.expected_robots:
        rmetrics = robots_data.get(rid)
        if rmetrics is None:
            errs.append(f"missing operator probe entry for {rid}")
            continue
        if rid in spec.reachable_robots:
            for key in ("hb", "diag", "tf", "tf_static"):
                if rmetrics.get(key, 0) <= 0:
                    errs.append(
                        f"{rid} missing {key} on operator ({rmetrics.get(key, 0)})"
                    )
            if rmetrics.get("cmd_ok", 0) != rpc_target:
                errs.append(
                    f"{rid} RPC cmd_ok={rmetrics.get('cmd_ok', 0)}, expected {rpc_target}"
                )
            if not rmetrics.get("tf_tree_ok", False):
                errs.append(f"{rid} operator tf2_ros.Buffer failed REQUIRED_TF_LINKS")
            map_y = rmetrics.get("map_y")
            expected_y = robot_map_y_offset(rid)
            if map_y is None or not math.isclose(map_y, expected_y, abs_tol=0.05):
                errs.append(f"{rid} map_y={map_y}, expected {expected_y}")
        else:
            leaked_keys = [
                k
                for k in ("hb", "diag", "tf", "tf_static", "cam", "lidar", "cmd_ok")
                if rmetrics.get(k, 0) != 0
            ]
            if leaked_keys or rmetrics.get("tf_tree_ok", False):
                errs.append(
                    f"{rid} unexpectedly reachable on operator (leaked={leaked_keys})"
                )
    return errs


def _check_sensor_and_network_bounds(
    spec: ScenarioSpec, record: dict, probe: dict
) -> list[str]:
    errs: list[str] = []
    robots_data = probe.get("robots", {})
    total_cam = sum(r.get("cam", 0) for r in robots_data.values())
    total_lidar = sum(r.get("lidar", 0) for r in robots_data.values())

    if spec.expect_sensor_containment:
        if total_cam != 0 or total_lidar != 0:
            errs.append(
                f"raw sensor leaked to operator: cam={total_cam}, lidar={total_lidar}"
            )
        if probe.get("camera_publishers_visible") or probe.get(
            "lidar_publishers_visible"
        ):
            errs.append("sensor publishers leaked to operator graph")
    else:
        if total_cam <= 0:
            errs.append("expected camera flood on operator in unfiltered DDS scenario")
        if total_lidar <= 0:
            errs.append("expected lidar flood on operator in unfiltered DDS scenario")

    rx_kib_s = probe.get("rx_kib_s", 0.0)
    if spec.max_rx_kib_s is not None and rx_kib_s > spec.max_rx_kib_s:
        errs.append(f"rx_kib_s={rx_kib_s} exceeded max {spec.max_rx_kib_s}")
    if spec.min_rx_kib_s is not None and rx_kib_s < spec.min_rx_kib_s:
        errs.append(f"rx_kib_s={rx_kib_s} below expected flood min {spec.min_rx_kib_s}")

    udp_mcast = record.get("udp_mcast_pkts")
    if (
        udp_mcast is None
        or isinstance(udp_mcast, bool)
        or not isinstance(udp_mcast, int)
    ):
        errs.append(f"missing or invalid udp_mcast_pkts measurement: {udp_mcast!r}")
    elif spec.expect_zero_udp_mcast and udp_mcast != 0:
        errs.append(f"expected 0 UDP multicast packets, got {udp_mcast}")
    elif not spec.expect_zero_udp_mcast and udp_mcast <= 0:
        errs.append(
            "expected >0 UDP multicast packets in multicast DDS scenario, got 0"
        )

    errs.extend(_check_resilience_and_security_flags(spec, record))
    return errs


def _check_resilience_and_security_flags(spec: ScenarioSpec, record: dict) -> list[str]:
    errs: list[str] = []
    if spec.min_hub_restart_cam_delta > 0:
        delta = record.get("hub_restart_local_cam_delta", 0)
        if delta < spec.min_hub_restart_cam_delta:
            errs.append(
                f"hub restart local_cam_delta={delta} < {spec.min_hub_restart_cam_delta}"
            )
    if spec.require_default_ns_cli and record.get("cli_default_ns_rpc_ok") is not True:
        errs.append("default-namespace ROS 2 CLI service call failed on zenoh_op")
    if (
        spec.require_loopback_multiproc
        and record.get("loopback_multiproc_ok") is not True
    ):
        errs.append(
            "multi-process intra-robot loopback tf_static/sensor/RPC check failed"
        )
    if (
        spec.require_wan_spoof_defense
        and record.get("wan_spoof_defense_ok") is not True
    ):
        errs.append(
            "live WAN spoofing/service-hijacking/hub-filter defense check failed"
        )
    return errs


def evaluate_scenario_result(scenario_id: str, record: dict) -> list[str]:
    if scenario_id not in SCENARIO_SPECS:
        raise KeyError(f"Unknown scenario_id {scenario_id!r}")
    spec = SCENARIO_SPECS[scenario_id]
    probe = record.get("probe")
    robot_stats = record.get("robot_stats")
    if not isinstance(probe, dict) or not isinstance(robot_stats, dict):
        return ["record must contain 'probe' and 'robot_stats' dicts"]

    errors: list[str] = []
    errors.extend(_check_fleet_peer_isolation(spec, robot_stats))
    errors.extend(_check_operator_reachability(spec, probe))
    errors.extend(_check_sensor_and_network_bounds(spec, record, probe))
    return errors


def format_markdown_summary(records: list[dict]) -> str:
    header = (
        "| Scenario | Max Peer Leakage (`hb`/`cam`) | Operator Sensor Frames (`cam`/`lidar`) | "
        "Operator RX (`KiB/s`) | UDP Mcast Pkts | TF Trees OK | RPCs OK | Mean RTT (ms) |\n"
        "|---|---|---|---|---|---|---|---|"
    )
    rows: list[str] = [header]
    for rec in records:
        sid = rec["scenario_id"]
        label = SCENARIO_SPECS[sid].label if sid in SCENARIO_SPECS else sid
        probe = rec["probe"]
        rstats_map = rec["robot_stats"]
        robots = probe["robots"]
        rids = list(robots.keys())
        max_peer_hb = max(
            (rstats_map[r].get("peer_hb_rx", 0) for r in rstats_map), default=0
        )
        max_peer_cam = max(
            (rstats_map[r].get("peer_cam_rx", 0) for r in rstats_map), default=0
        )
        cam_sum = sum(robots[r]["cam"] for r in rids)
        lidar_sum = sum(robots[r]["lidar"] for r in rids)
        tf_ok = "/".join("Y" if robots[r]["tf_tree_ok"] else "N" for r in rids)
        rpc_ok = ", ".join(f"{robots[r]['cmd_ok']}/{probe['rpc_count']}" for r in rids)
        rtts = " / ".join(
            f"{robots[r]['rtt_ms']:.2f}" if robots[r]["cmd_ok"] > 0 else "timeout"
            for r in rids
        )
        mcast = str(rec.get("udp_mcast_pkts", "-"))
        rows.append(
            f"| {label} | {max_peer_hb}/{max_peer_cam} | "
            f"{cam_sum}/{lidar_sum} | {probe['rx_kib_s']:.2f} | {mcast} | "
            f"{tf_ok} | {rpc_ok} | {rtts} |"
        )
    return "\n".join(rows)
