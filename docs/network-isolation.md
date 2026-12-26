# ROS 2 Network Isolation and Multi-Robot Orchestration

> Engineering analysis and target middleware specification for [Issue #42](https://github.com/rp-course-2026-2027/brain/issues/42), with multi-robot `/tf` testbed scaling support for Issue #45. Reproducible Docker Compose testbed preserved in branch [`research/inf-b-dds-zenoh-testbed`](https://github.com/rp-course-2026-2027/brain/tree/research/inf-b-dds-zenoh-testbed/research/inf-b/dds-zenoh) (commit [`36fa4ed`](https://github.com/rp-course-2026-2027/brain/tree/36fa4ed79b0c43460ce27aba32ed9f116ea0d14e/research/inf-b/dds-zenoh)).

## 1. Context and Requirements

Each KUKA youBot unit runs a full onboard ROS 2 stack (`Ubuntu 26.04` + `ROS 2 Lyrical Luth`) on an Intel NUC (`docs/hardware-spec.md`) with local sensors (`2x Intel RealSense D435` RGB-D cameras, `2x Hokuyo URG-04LX-UG01` lidars), `ros2_control`, `Nav2`, `MoveIt`, skills (L2), and orchestration (L3/L4).

When operating multiple robots alongside an operator workstation (or fleet tools) over shared laboratory Wi-Fi or across routed/Internet (WAN/NAT) links, the communication layer must satisfy five constraints:

1. **Zero cross-robot interference:** `robot_1` must never receive topics, TF, service calls, or publisher discovery metadata from `robot_2`..`robot_N`, even when sharing the same Wi-Fi SSID.
2. **Sensor bandwidth containment:** raw camera (`camera1`, `camera2`), raw lidar (`lidar1`, `lidar2`), and high-rate internal control streams must stay strictly inside the robot's onboard loopback/SHM path and never saturate Wi-Fi or WAN links, even if a remote tool subscribes to them.
3. **Centralized operator/fleet reachability:** an operator workstation must monitor lightweight telemetry (`/<robot_id>/heartbeat`, `/<robot_id>/diagnostics`, `/<robot_id>/tf`, `/<robot_id>/tf_static`), maintain independent per-robot `tf2_ros.Buffer` trees with unprefixed frame names (`map -> odom -> base_link`), and invoke authorized endpoints across all active robots without running separate per-robot middleware bridges, complementing the L4 HTTP `Robot API` (`docs/architecture.md`).
4. **Wi-Fi and NAT/WAN compatibility:** discovery and transport must operate without UDP multicast (often dropped or rate-limited to 1-6 Mbps on enterprise Wi-Fi) and traverse outbound NAT (campus subnets, LTE/5G routers, cloud hubs) without manual port forwarding per robot.
5. **Fault and security isolation:** Wi-Fi packet loss or operator/hub restarts must have zero impact on onboard control, perception, and TF loops, and external peers on WAN must not be able to spoof robot telemetry/TF or hijack robot services.

---

## 2. Evaluated Approaches

### 2.1 DDS (`rmw_fastrtps_cpp` / `rmw_cyclonedds_cpp`)

#### A. Shared `ROS_DOMAIN_ID` with Robot Namespaces (`/<robot_id>/`)
- **Mechanism:** default Simple Participant Discovery Protocol (SPDP) over UDP multicast (`239.255.0.1`).
- **Drawbacks:** $O(N^2)$ participant discovery traffic across all nodes on all robots; every robot caches the full fleet graph; any accidental subscription (or un-namespaced third-party node) causes cross-robot interference or pulls multi-megabyte RGB-D + lidar streams onto Wi-Fi. Fails across routed subnets and NAT.

#### B. Separate `ROS_DOMAIN_ID` per Robot (`1`, `2`, ...)
- **Mechanism:** assigns distinct UDP port ranges per robot (`0..232`).
- **Drawbacks:** isolates robots from one another, **but** a single ROS 2 context on `operator_pc` (`Foxglove`, `RViz2`, fleet monitor) can join only one `ROS_DOMAIN_ID` at a time unless a `domain_bridge` process is maintained per robot. Multicast SPDP still runs on Wi-Fi, raw camera streams still flood the active domain, and NAT/WAN traversal remains unsupported.

#### C. CycloneDDS Unicast XML (`<AllowMulticast>false</AllowMulticast>`), REP-2011 `ROS_AUTOMATIC_DISCOVERY_RANGE` + `ROS_STATIC_PEERS`, and FastDDS Discovery Server v2
- **Mechanism:** disables UDP multicast (`239.255.0.1`), routing discovery via explicit unicast peer lists (`CYCLONEDDS_URI`, or `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` + `ROS_STATIC_PEERS`; note that `OFF` disables `ROS_STATIC_PEERS` as well per REP-2011) or `fastdds discovery` (`FASTDDS_DEFAULT_PROFILES_FILE` with `SUPER_CLIENT`).
- **Drawbacks:**
  1. **No router-level topic filtering:** even in an asymmetric hub-and-spoke `ROS_STATIC_PEERS` setup (`r1 -> op`, `r2 -> op`, `op -> r1;r2`, Scenario 3b) where robots cannot see each other on a flat LAN, `operator_pc` still pulls `~9.5 MiB/s` of raw camera and lidar streams whenever a remote tool subscribes unless SROS2 DDS-Security governance XMLs and X.509 enclaves are provisioned per node.
  2. **Fails across NAT without a VPN:** RTPS embeds each participant's private L3 IP locators (`10.242.10.11`) inside SPDP/EDP payloads. Across stateful `iptables MASQUERADE` NAT (Scenario 4), UDP FastDDS Discovery Server cannot complete bidirectional EDP discovery or P2P RTPS data channels (`0` messages and `0/5` RPCs) without either a full mesh VPN (WireGuard/Tailscale) or manual TCP + `WAN` external-locator port forwarding on every robot router.

---

### 2.2 Eclipse Zenoh (`rmw_zenoh_cpp` + `rmw_zenohd`)

`rmw_zenoh_cpp` is a Tier-1 RMW implementation in `ROS 2 Lyrical Luth` (`ros-lyrical-rmw-zenoh-cpp`). Its router architecture directly satisfies all five multi-robot Wi-Fi and WAN constraints:

- **Zero UDP multicast by default:** UDP multicast scouting (`224.0.0.224:7446`) is disabled out of the box, preventing cross-robot discovery chatter on shared Wi-Fi.
- **Fast intra-robot path:** onboard nodes connect over loopback (`tcp/127.0.0.1:7447`) to a robot-local `rmw_zenohd` router and exchange local camera/lidar/TF traffic over loopback (with optional POSIX shared memory via `transport/shared_memory/enabled=true`).
- **NAT-friendly WAN/Wi-Fi routing:** each robot's local `rmw_zenohd` dials a single outbound TCP (or TLS/QUIC) connection to a central hub `rmw_zenohd` on `operator_pc` or a cloud VPS (`connect.endpoints: ["tcp/<hub>:7447"]`), traversing stateful firewalls and `MASQUERADE` NAT out of the box without VPNs or port forwarding on robots.
- **Directional interface-scoped `access_control` (ACL):** Zenoh routers filter ROS 2 key expressions (`<domain_id>/<fq_topic>/<type>/<hash>`) and graph liveliness tokens (`@ros2_lv/<domain_id>/...`) per interface (`lo` vs `eth0`/`wlan0`) and per direction (`ingress` vs `egress`), blocking `camera*` and `lidar*` from WAN while also preventing external peers from spoofing robot telemetry/TF (`put` restricted to `egress`) or hijacking robot services (`declare_queryable` restricted to `egress`).
- **Why native `rmw_zenoh_cpp` over `zenoh-bridge-ros2dds`:** `zenoh-plugin-ros2dds` uses incompatible key expressions and keeps intra-robot DDS discovery overhead plus an extra bridge process. Native `rmw_zenoh_cpp` provides one uniform RMW across `sim` and `real`.

---

## 3. Recommended Target Architecture

We recommend standardizing on **`rmw_zenoh_cpp`** across both single-robot and multi-robot deployments, paired with the L4 HTTP `Robot API` (`docs/architecture.md`). Rather than blanket-blocking off-robot traffic, network boundaries are organized around **three interaction classes** and **five operational scenarios** so debugging, remote recovery, and external GPU offload remain practical without sacrificing isolation:

```mermaid
flowchart LR
    subgraph R1["Robot 1 · net_r1"]
        R1C["D435 cameras + lidars"] -->|"loopback / SHM"| R1N["Nodes in /robot_1"]
        R1N -->|"TTL debug republisher"| R1D["/robot_1/debug/* (compressed)"]
        R1N <-->|"lo (unrestricted)"| Z1["Local rmw_zenohd (ACL + downsampling)"]
        R1API["L4 Robot API (HTTP)"] --> R1N
    end

    subgraph R2["Robot 2..N · net_r2..N"]
        R2N["Nodes in /robot_2..N"] <-->|"lo"| Z2["Local rmw_zenohd (ACL + downsampling)"]
    end

    NAT["Wi-Fi / LTE / NAT"]

    subgraph OP["Operator PC / Cloud Hub · net_wan"]
        ZH["Hub rmw_zenohd (0.0.0.0:7447)"] <--> TOOLS["Foxglove / Teleop / CLI"]
        OPHTTP["Operator UI / Client"]
    end

    EXT["External GPU / Static / Streaming Services"]

    OPHTTP <-->|"HTTP (missions, logs, debug/teleop TTL)"| R1API
    Z1 <-->|"Outbound TCP (LAN) / mTLS (WAN): telemetry, /debug/*, /teleop/*"| NAT
    Z2 <-->|"Outbound TCP (LAN) / mTLS (WAN)"| NAT
    NAT <--> ZH
    R1N <-->|"Dedicated channel (HTTP/gRPC batch · gRPC/WebRTC stream, keyed by robot_id)"| EXT
```

### 3.1 Operational Network Scenarios

#### Class A — Operator <-> Robot

| # | Scenario | Transport & Flow | Security & Bandwidth Guardrails |
|---|---|---|---|
| **1** | **Mission & system control (non-ROS 2)** | `operator <-> Robot API (robot_i) <-> Mission Manager` over HTTP(S) | Submit, pause, resume, restart, or cancel missions; query mission status; toggle on-robot rosbag/log file recording; grant finite-TTL leases (`enable_debug_stream`, `enable_teleop`). |
| **2** | **Telemetry (ROS 2, read-only allowlist)** | `robot_i -> rmw_zenohd -> operator` | Read-only egress allowlist (`diagnostics`, `tf`, `tf_static`, `heartbeat`, mission status, faults). Zenoh router `downsampling` caps egress frequency on `eth0`/`wlan0` (e.g., `tf` <= 10 Hz, `heartbeat`/`diagnostics` <= 2 Hz) so misbehaving nodes cannot saturate Wi-Fi. |
| **3** | **On-demand debug streaming (ROS 2, TTL-gated)** | `operator -> Robot API: enable_debug_stream` -> `camera1/image_raw -> throttle + compress republisher -> /<robot_id>/debug/camera1/compressed -> rmw_zenohd -> operator` | Raw uncompressed `camera*/image_raw` and `lidar*/scan` remain local by default, while `/<robot_id>/debug/**` is allowlisted for egress with router-level `downsampling` / `low_pass_filter` caps. The republisher carries a mandatory TTL (e.g., 60 s default, renewable via HTTP) and shuts down automatically if the operator disconnects or forgets to disable it. |
| **4** | **Remote teleoperation (HTTP + ROS 2, TTL-gated)** | `operator -> Robot API: enable_teleop(ttl)` -> operator publishes `/<robot_id>/teleop/cmd_vel` -> `rmw_zenohd` -> L1B `Safety gate` | `Robot API` authorizes a bounded teleop lease via `Mission Manager` (with both session TTL and dead-man command timeout, e.g. 0.5 s). Zenoh WAN ingress permits `/<robot_id>/teleop/cmd_vel` only while raw `/<robot_id>/cmd_vel` stays local; all teleop commands pass through L1B `Safety gate` (`docs/architecture.md` Rule #5). |

Example Zenoh egress `downsampling` block added to the robot router config on `eth0`/`wlan0`:
```json5
downsampling: [
  {
    id: "wan_telemetry_cap",
    interfaces: ["eth0"],
    flows: ["egress"],
    messages: ["put"],
    rules: [
      { key_expr: "0/robot_1/tf/*/*", freq: 10.0 },
      { key_expr: "0/robot_1/heartbeat/*/*", freq: 2.0 },
      { key_expr: "0/robot_1/diagnostics/*/*", freq: 2.0 },
      { key_expr: "0/robot_1/debug/**", freq: 5.0 },
    ],
  },
]
```

#### Class B — Robot <-> External Service (Scenario 5: GPU / Static / Streaming Services)

External compute and perception services (`robot_i -> external GPU / streaming service`) use a **dedicated channel separated from the operator Zenoh hub** so heavy inference traffic cannot disrupt telemetry/teleop and robots sharing one GPU server never see each other's ROS graphs:

- **Batch and static services (detect, classify, grasp pose, map assets):** **HTTP/2 or gRPC over TLS** (stateless request/response). Each request includes `robot_id` and `request_id` in headers/metadata, allowing standard reverse-proxy load balancing across multiple robots behind NAT with zero ROS 2 discovery coupling.
- **Low-latency streaming services (visual servoing, continuous remote inference):** **gRPC bidirectional streaming or WebRTC over TLS** keyed by `robot_id` session token with per-robot FPS/bitrate quotas and automatic local fallback/safe-stop on link loss. If a team prefers ROS-native transport for a GPU node, it must connect over a **dedicated per-service Zenoh router/endpoint** (never the operator hub) with strict per-`robot_id` ACLs.

#### Class C — Robot <-> Robot (Future Fleet Coordination)

By default, robots remain completely isolated from one another (`0` cross-robot discovery or topics). When multi-robot coordination (#41) is introduced, robots exchange only `map`-frame poses and logistics intents via the central Fleet Manager / operator hub (or an explicit read-only allowlisted `/fleet/*` namespace), never by opening intra-robot topics peer-to-peer.

### Lyrical Luth Implementation Notes (Verified in Testbed)
1. **Explicit IPv4 router bind:** upstream `DEFAULT_RMW_ZENOH_ROUTER_CONFIG.json5` binds only to `tcp/[::]:7447`, which fails with `Address family not supported by protocol` on IPv4-only Docker bridges. Set `listen.endpoints` explicitly (`["tcp/127.0.0.1:7447"]` on robot routers; `["tcp/0.0.0.0:7447"]` on the hub router).
2. **Verbatim `@`-prefixed Zenoh chunks (`@ros2_lv` and `@adv`):** in Zenoh key expressions, `*` and `**` never match chunks starting with `@`.
   - `allow_all_lo` on `lo` must include `["**", "@ros2_lv/**", "**/@adv/**"]` so separate local processes on the robot can exchange `TRANSIENT_LOCAL` `tf_static` caches over `lo`.
   - On the WAN interface (`eth0`/`wlan0`), `TRANSIENT_LOCAL` `/<robot_id>/tf_static` requires `reply` and `declare_queryable` on `egress` for `0/<robot_id>/tf_static/*/*` (because cached `Reply` samples carry the topic key expression) plus `query`/`reply`/`declare_queryable`/`liveliness_*` on `0/<robot_id>/tf_static/*/*/@adv/**`.
   - Ingress `@ros2_lv` rules should match `MS` (subscribers) and `SC` (service clients) by target contract key (`@ros2_lv/0/*/*/*/MS/*/*/*/%<robot_id>%heartbeat/**`, `@ros2_lv/0/*/*/*/SC/*/*/*/%<robot_id>%mission_cmd/**`) rather than pinning caller namespace, so default-namespace CLI tools (`ros2 service call`, `Foxglove`) work while `/robot_2/*` tokens stay blocked from `robot_1`.
3. **Parameterized router configs for $N$ robots:** [`isolation_testbed/zenoh_acl.py`](https://github.com/rp-course-2026-2027/brain/blob/36fa4ed79b0c43460ce27aba32ed9f116ea0d14e/research/inf-b/dds-zenoh/isolation_testbed/zenoh_acl.py) generates robot router ACL configs from `ROBOT_ID` at container startup (with [`configs/zenoh_robot1_router.json5`](https://github.com/rp-course-2026-2027/brain/blob/36fa4ed79b0c43460ce27aba32ed9f116ea0d14e/research/inf-b/dds-zenoh/configs/zenoh_robot1_router.json5) checked in and unit-tested against drift).
4. **Clean context shutdown:** nodes must call `rclpy.shutdown()` / `rclcpp::shutdown()` before process exit to avoid Zenoh's Tokio TLS destruction order panic (`ros2/rmw_zenoh#170`).
5. **Testbed scope (TCP + Docker ACL) vs Internet security (TLS + authentication):** the Docker Compose testbed evaluated plain TCP transport (`tcp/`) and directional interface-scoped `access_control` filtering inside isolated Docker bridge/NAT networks. Before exposing a hub router over untrusted networks or the public Internet, **TLS/mTLS encryption (`tls/` or `quic/` endpoints with `enable_mtls: true`) and cryptographic peer authentication (`cert_common_names` / SROS2 enclaves via `zenoh_security_tools` or Zenoh user/pubkey auth)** must be configured as a separate deployment step.

---

## 4. Experimental Benchmark Results

All 10 scenarios were executed and contract-verified via [`research/inf-b/dds-zenoh/scripts/run_benchmarks.sh`](https://github.com/rp-course-2026-2027/brain/blob/36fa4ed79b0c43460ce27aba32ed9f116ea0d14e/research/inf-b/dds-zenoh/scripts/run_benchmarks.sh) and [`verify_benchmarks.py`](https://github.com/rp-course-2026-2027/brain/blob/36fa4ed79b0c43460ce27aba32ed9f116ea0d14e/research/inf-b/dds-zenoh/scripts/verify_benchmarks.py) on `Ubuntu 26.04` + `ROS 2 Lyrical Luth` (`ros:lyrical-ros-base`). Each robot publishes `heartbeat` (5 Hz), `diagnostics` (2 Hz), `tf` (`map -> odom -> base_link`, 10 Hz), `tf_static` (`TRANSIENT_LOCAL`, `base_link -> camera1_link` and `base_link -> lidar1_link`), a simulated D435 RGB stream `camera1/image_raw` (`640x480 rgb8`, `921.6 KB/frame` at 5 Hz = `~4.5 MiB/s` per robot), and `lidar1/scan` (`512` ranges at 10 Hz). `operator_probe` maintains independent `tf2_ros.Buffer` instances per robot, intentionally attempts to subscribe to every robot's camera and lidar topics, and runs 5 `mission_cmd` RPC calls per robot over a 5 s measurement window.

| Scenario | Topology | Max Peer Leakage (`hb`/`cam`) | Operator Sensor Frames (`cam`/`lidar`) | Operator RX (`KiB/s`) | Middleware UDP Mcast (6 s) | Per-Robot `tf2` Trees OK | RPCs OK | Mean Service RTT (ms) |
|---|---|---|---|---|---|---|---|---|
| **1. DDS Baseline** (`ROS_DOMAIN_ID=0`) | Shared LAN (`10.242.0.0/24`) | **58 / 58 (FAIL)** | **50 / 102 (FAIL)** | **9,375.60 KiB/s** | **11** (RTPS SPDP) | Y / Y | 5/5, 5/5 | 1.86 / 2.45 |
| **2. DDS Separate `ROS_DOMAIN_ID`** (`1` vs `2`) | Shared LAN (`10.242.0.0/24`) | 0 / 0 (PASS) | **25 / 51 (FAIL)** | **4,614.52 KiB/s** | **11** (RTPS SPDP) | **Y / N (FAIL)** | **5/5, 0/5 (FAIL)** | 1.09 / timeout |
| **3a. CycloneDDS Unicast XML** (`AllowMulticast=false`) | Shared LAN (`10.242.0.0/24`) | **59 / 58 (FAIL)** | **50 / 100 (FAIL)** | **9,340.71 KiB/s** | 0 | Y / Y | 5/5, 5/5 | 1.18 / 1.09 |
| **3b. FastDDS Hub-Spoke Static Peers** (`LOCALHOST` + `ROS_STATIC_PEERS`) | Shared LAN (`10.242.0.0/24`) | 0 / 0 (PASS) | **51 / 102 (FAIL)** | **9,264.15 KiB/s** | 0 | Y / Y | 5/5, 5/5 | 2.52 / 1.16 |
| **3c. FastDDS Discovery Server v2** (`SUPER_CLIENT`) | Shared LAN (`10.242.0.0/24`) | **55 / 55 (FAIL)** | **51 / 102 (FAIL)** | **9,432.99 KiB/s** | 0 | Y / Y | 5/5, 5/5 | 1.26 / 1.85 |
| **4. FastDDS Discovery Server across NAT** | Stateful `iptables MASQUERADE` NAT | 0 / 0 | 0 / 0 (all data broken) | 0.68 KiB/s | 0 | **N / N (FAIL)** | **0/5, 0/5 (FAIL)** | timeout / timeout |
| **5a. Zenoh (`rmw_zenoh_cpp` + Local/Hub `rmw_zenohd` + ACL)** | Stateful `iptables MASQUERADE` NAT | **0 / 0 (PASS)** | **0 / 0 (PASS)** | **8.86 KiB/s (-99.91%)** | **0 (PASS)** | **Y / Y (PASS)** | **5/5, 5/5 (PASS)** | **2.40 / 2.53** |
| **5b. Zenoh under Degraded Wi-Fi/WAN** (`40+-10 ms`, `5%` loss) | NAT + `tc netem` | **0 / 0 (PASS)** | **0 / 0 (PASS)** | **9.23 KiB/s** | **0 (PASS)** | **Y / Y (PASS)** | **5/5, 5/5 (PASS)** | **200.96 / 145.45** |
| **5c. Zenoh Hub Restart Resilience** (`restart zenohd_hub`) | NAT + hub outage | **0 / 0 (PASS)** *(24 local cam frames during restart)* | **0 / 0 (PASS)** | **8.90 KiB/s** | **0 (PASS)** | **Y / Y (PASS)** | **5/5, 5/5 (PASS)** | **2.23 / 2.28** |
| **5d. Zenoh 3-Robot Multi-TF Scaling** (Issue #45) | 3 NAT subnets (`r1`, `r2`, `r3`) | **0 / 0 (PASS)** | **0 / 0 (PASS)** | **13.48 KiB/s** (~4.5 KiB/s/robot) | **0 (PASS)** | **Y / Y / Y (PASS)** | **5/5, 5/5, 5/5 (PASS)** | **4.47 / 2.05 / 1.73** |

### Key Takeaways from Measurements
- **99.91% WAN/Wi-Fi bandwidth reduction:** Zenoh interface ACL reduced operator link utilization from **9,264-9,433 KiB/s** (DDS LAN/Unicast/Discovery Server) down to **8.86 KiB/s** for 2 robots and **13.48 KiB/s** for 3 robots (~4.5 KiB/s per robot), completely hiding `camera1/image_raw` and `lidar1/scan` from remote subscribers (`count_publishers == 0`, `0` frames leaked) while onboard perception processed 100% of local camera and lidar frames over loopback.
- **Directional ACL filtering on the Docker TCP testbed:** during Scenario 5a, an unauthenticated WAN node on the Docker network (`security_and_loopback_probe.py --mode wan-adversary`) attempted to inject fake `/robot_1/tf` (`y = -999 m`), global `/tf`, fake `/robot_2/heartbeat`, camera/lidar frames, and a hijacked `/robot_1/mission_cmd` server. Directional hub and robot interface ACLs (`put` and `declare_queryable` restricted on WAN ingress) blocked 100% of spoofed frames over TCP; for real Internet links, this ACL layer must be paired with mTLS and peer authentication.
- **Independent multi-robot `/tf` trees without frame prefixes (Issue #45 ready):** all 3 robots in Scenario 5d published unprefixed `map -> odom -> base_link -> camera1_link / lidar1_link` transforms into `/<robot_id>/tf` and `/<robot_id>/tf_static` at distinct `map`-frame coordinates (`y = 1.0, 2.0, 3.0 m`), resolving cleanly in per-robot `tf2_ros.Buffer` instances on `operator_pc` with zero frame-prefix violations or cross-tree contamination.
- **True NAT traversal and fault resilience:** unlike FastDDS Discovery Server (`0/5` RPCs across `MASQUERADE` NAT), Zenoh succeeded 100% across NAT (`2.4-2.5 ms` RTT), under `40+-10 ms` delay with `5%` packet loss (`5/5` RPCs), and across a full `zenohd_hub` restart (`24` local camera frames processed uninterrupted on `robot_1` during hub downtime, followed by automatic session & `tf_static` recovery).

---

## 5. Integration Pattern for `docker/compose.yaml`

Production integration into `docker/Dockerfile` (`core` stage) and `docker/compose.yaml` (initialized in PR #60) will be submitted as a dedicated follow-up PR once service profiles are finalized with #50 (adding mTLS and peer authentication before any public Internet WAN exposure):

1. **Install `ros-lyrical-rmw-zenoh-cpp`** in the `base` / `core` stage of `docker/Dockerfile` (`docker/scripts/install-dependencies.sh`).
2. **Robot container environment (`sim` and `real`):**
   ```yaml
   environment:
     ROBOT_ID: ${ROBOT_ID:-robot_1}
     ROS_DOMAIN_ID: "0"
     RMW_IMPLEMENTATION: rmw_zenoh_cpp
     ZENOH_ROUTER_CHECK_ATTEMPTS: "10"
     ZENOH_CONFIG_OVERRIDE: 'connect/endpoints=["tcp/127.0.0.1:7447"];listen/endpoints=["tcp/127.0.0.1:0"]'
   ```
3. **Robot-local `rmw_zenohd` sidecar/entrypoint:** renders `/tmp/zenoh_${ROBOT_ID}_router.json5` via [`isolation_testbed.zenoh_acl`](https://github.com/rp-course-2026-2027/brain/blob/36fa4ed79b0c43460ce27aba32ed9f116ea0d14e/research/inf-b/dds-zenoh/isolation_testbed/zenoh_acl.py) (reference output in [`configs/zenoh_robot1_router.json5`](https://github.com/rp-course-2026-2027/brain/blob/36fa4ed79b0c43460ce27aba32ed9f116ea0d14e/research/inf-b/dds-zenoh/configs/zenoh_robot1_router.json5)) and binds `tcp/127.0.0.1:7447`, dialing outbound `tcp/${FLEET_HUB_ADDR}:7447` when connected to an operator workstation or cloud hub.
4. **Operator workstation (`Foxglove` / CLI / Fleet Manager):** connects in client mode without needing a local router or custom namespace:
   ```bash
   export RMW_IMPLEMENTATION=rmw_zenoh_cpp
   export ZENOH_CONFIG_OVERRIDE='mode="client";connect/endpoints=["tcp/<hub_ip>:7447"]'
   ```
