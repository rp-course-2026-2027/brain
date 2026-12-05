# Multi-Robot DDS vs Zenoh Network Isolation Testbed

Reproducible Docker Compose testbed (`Ubuntu 26.04` + `ROS 2 Lyrical Luth`) for [Issue #42](https://github.com/rp-course-2026-2027/brain/issues/42) and multi-robot `/tf` scaling (Issue #45), evaluating ROS 2 middleware isolation and orchestration across shared Wi-Fi LAN and stateful NAT/WAN topologies.

See [`docs/network-isolation.md`](../../../docs/network-isolation.md) for the full architectural analysis, 10-scenario benchmark table, and integration specification.

## Architecture of the Testbed

- [`isolation_testbed/contracts.py`](isolation_testbed/contracts.py) — public namespace, unprefixed TF frame, and cross-robot isolation contracts (`docs/architecture.md` §6).
- [`isolation_testbed/zenoh_acl.py`](isolation_testbed/zenoh_acl.py) — parameterized Zenoh router configuration generator for arbitrary `robot_1..robot_N` plus a Zenoh key-expression (`@ros2_lv`, `@adv`) ACL evaluator.
- [`isolation_testbed/metrics.py`](isolation_testbed/metrics.py) & [`isolation_testbed/scenarios.py`](isolation_testbed/scenarios.py) — `/proc/net/dev` throughput accounting and programmatic pass/fail contract assertions across all 10 benchmark scenarios.
- [`isolation_testbed/tf_helpers.py`](isolation_testbed/tf_helpers.py) — `tf2_ros.Buffer` tree ingestion and `map -> odom -> base_link -> camera1_link / lidar1_link` verification.
- [`scripts/robot_agent.py`](scripts/robot_agent.py) — simulated robot stack publishing `heartbeat` (5 Hz), `diagnostics` (2 Hz), `tf` (10 Hz), `tf_static` (`TRANSIENT_LOCAL`), `camera1/image_raw` (`640x480 rgb8` at 5 Hz, ~4.5 MiB/s), `lidar1/scan` (10 Hz), and `mission_cmd` (`std_srvs/srv/Trigger`), with onboard loopback perception/TF and cross-robot leakage probes.
- [`scripts/operator_probe.py`](scripts/operator_probe.py) — multi-robot operator node (`--robots robot_1,robot_2[,robot_3...]`) maintaining independent `tf2_ros.Buffer` instances per robot while probing telemetry, unauthorized camera/lidar subscriptions, and service RTTs.
- [`scripts/verify_benchmarks.py`](scripts/verify_benchmarks.py) — strict benchmark verifier that fails with exit code `1` if any scenario violates its isolation, TF, bandwidth, multicast, or resilience contract.

## Profiles

| Profile | Middleware & Topology | Purpose |
|---|---|---|
| `dds-baseline` | FastDDS (`ROS_DOMAIN_ID=0`) on shared `fleet_lan` | Reproduces cross-robot leakage, RTPS multicast, and ~9.4 MiB/s raw sensor flood |
| `dds-domain` | FastDDS (`DOMAIN_ID=1` vs `2`) on shared `fleet_lan` | Isolates robots, but prevents single-domain `operator_pc` from reaching `robot_2` |
| `dds-cyclone-unicast` | CycloneDDS (`AllowMulticast=false` XML) on `fleet_lan` | Eliminates UDP multicast, but still leaks peer traffic and raw sensors |
| `dds-static-peers` | FastDDS (`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` + hub-spoke `ROS_STATIC_PEERS`) | Eliminates multicast and LAN peer cross-talk, but still floods operator with raw sensors |
| `dds-discovery-server` | FastDDS Discovery Server v2 (`SUPER_CLIENT`) on `fleet_lan` | Centralizes LAN discovery without multicast, but provides no topic-level sensor filtering |
| `dds-nat` | FastDDS Discovery Server across stateful `iptables MASQUERADE` NAT | Demonstrates RTPS locator failure when robots sit behind Wi-Fi/LTE NAT |
| `zenoh-lan-wan` | `rmw_zenoh_cpp` + robot-local `rmw_zenohd` (ACL) + WAN `zenohd_hub` across NAT | Full robot isolation, zero camera/lidar leakage, NAT traversal, `tc netem`, and hub-restart resilience |
| `zenoh-scale-tf` | 3-robot Zenoh fleet (`robot_1`, `robot_2`, `robot_3`) across separate NAT subnets | Validates $N$-robot parameterized router ACLs and independent per-robot `tf2_ros.Buffer` resolution (Issue #45) |

## Quick Start

Run the pure-Python contract unit tests (`tests/unit/`):

```bash
uvx pytest -v ../../..
```

Run the full automated 10-scenario Docker Compose benchmark & verification suite:

```bash
bash ./scripts/run_benchmarks.sh
```

Or launch the 3-robot Zenoh NAT topology interactively:

```bash
docker compose --profile zenoh-scale-tf up -d --build
docker compose exec zenoh_op bash -c "source /opt/ros/lyrical/setup.bash && python3 /testbed/scripts/operator_probe.py --robots robot_1,robot_2,robot_3 --ros-args -r __ns:=/operator_pc"
docker compose --profile zenoh-scale-tf down -v --remove-orphans
```
