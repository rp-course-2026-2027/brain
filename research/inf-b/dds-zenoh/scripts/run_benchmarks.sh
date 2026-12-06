#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

DC="docker compose -p infb_dds_zenoh_bench"
RESULTS_BASE_DIR="${RESULTS_DIR:-/tmp/infb_dds_zenoh_results}"
mkdir -p "${RESULTS_BASE_DIR}"
RUN_RESULTS_DIR="$(mktemp -d "${RESULTS_BASE_DIR%/}/run-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
echo "Benchmark run directory: ${RUN_RESULTS_DIR}"

cleanup() {
  ${DC} \
    --profile dds-baseline \
    --profile dds-domain \
    --profile dds-cyclone-unicast \
    --profile dds-static-peers \
    --profile dds-discovery-server \
    --profile dds-nat \
    --profile zenoh-lan-wan \
    --profile zenoh-scale-tf \
    down -v --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT

start_mcast_capture() {
  local op_svc="$1"
  local seconds="$2"
  ${DC} exec -T "${op_svc}" bash -c "
    set -euo pipefail
    rc=0
    timeout ${seconds} tcpdump -i eth0 -nn -p 'udp and ( dst net 239.255.0.0/16 or dst host 224.0.0.224 )' > /tmp/mcast_dump.txt 2>/tmp/mcast_err.txt || rc=\$?
    if [[ \$rc -ne 0 && \$rc -ne 124 ]]; then
      cat /tmp/mcast_err.txt >&2
      exit \$rc
    fi
    grep -cE '^[0-9]{2}:[0-9]{2}:[0-9]{2}\\.' /tmp/mcast_dump.txt > /tmp/mcast_count.txt || true
  " &
  MCAST_PID=$!
}

finish_mcast_capture() {
  local op_svc="$1"
  wait "${MCAST_PID}"
  ${DC} exec -T "${op_svc}" cat /tmp/mcast_count.txt | tr -d '[:space:]'
}

collect_robot_stats_args() {
  local scenario_id="$1"
  local robot_map_csv="$2"
  ROBOT_STAT_ARGS=()
  IFS=',' read -ra PAIRS <<< "${robot_map_csv}"
  for pair in "${PAIRS[@]}"; do
    local rid="${pair%%=*}"
    local svc="${pair#*=}"
    local dst="${RUN_RESULTS_DIR}/_${scenario_id}_${rid}.json"
    ${DC} exec -T "${svc}" cat /tmp/agent_stats.json > "${dst}"
    ROBOT_STAT_ARGS+=(--robot-stat "${rid}=${dst}")
  done
}

verify_zenoh_security_and_loopback() {
  LOOPBACK_MP_OK="false"
  WAN_DEFENSE_OK="false"

  ${DC} exec -T zenoh_op bash -c \
    "source /opt/ros/lyrical/setup.bash && python3 /testbed/scripts/security_and_loopback_probe.py --mode wan-hub-listener --duration 3.4 --out /tmp/hub_audit.json --ros-args -r __ns:=/operator_audit" >/dev/null &
  local listener_pid=$!
  sleep 0.4

  ${DC} exec -T zenoh_op bash -c \
    "source /opt/ros/lyrical/setup.bash && python3 /testbed/scripts/security_and_loopback_probe.py --mode wan-adversary --duration 2.6 --ros-args -r __ns:=/rogue_wan" >/dev/null &
  local adversary_pid=$!
  sleep 0.4

  if ${DC} exec -T zenoh_r1 bash -c \
    "source /opt/ros/lyrical/setup.bash && python3 /testbed/scripts/security_and_loopback_probe.py --mode loopback-multiproc --robot-id robot_1 --duration 1.6 --out /tmp/loopback_mp.json" >/dev/null; then
    LOOPBACK_MP_OK="true"
  fi

  local listener_ok="false"
  if wait "${listener_pid}"; then
    listener_ok="true"
  fi
  wait "${adversary_pid}" || true

  local r1_post_ok
  r1_post_ok=$(${DC} exec -T zenoh_r1 python3 -c "
import json, math
s = json.load(open('/tmp/agent_stats.json'))
ok = s.get('local_tf_ok') is True and math.isclose(s.get('local_map_y', -1.0), 1.0, abs_tol=0.05) and s.get('peer_hb_rx', 1) == 0
print('true' if ok else 'false')
" | tr -d '[:space:]')

  if [[ "${LOOPBACK_MP_OK}" == "true" && "${listener_ok}" == "true" && "${r1_post_ok}" == "true" ]]; then
    WAN_DEFENSE_OK="true"
  fi
}

run_profile_case() {
  local scenario_id="$1"
  local profile="$2"
  local op_svc="$3"
  local robot_map_csv="$4"
  local robots="$5"
  local label="$6"

  echo ""
  echo "================================================================"
  echo "Scenario: ${label} (id=${scenario_id})"
  echo "================================================================"
  cleanup
  ${DC} --profile "${profile}" up -d
  sleep 3.5

  start_mcast_capture "${op_svc}" 6

  if ! ${DC} exec -T "${op_svc}" bash -c \
    "source /opt/ros/lyrical/setup.bash && python3 /testbed/scripts/operator_probe.py --robots ${robots} --warmup 2.5 --duration 5.0 --rpc-count 5 --out /tmp/probe_out.json --ros-args -r __ns:=/operator_pc" >/dev/null; then
    echo "ERROR running operator_probe in ${scenario_id}:"
    ${DC} --profile "${profile}" logs --tail=60
    return 1
  fi

  local udp_mcast
  udp_mcast=$(finish_mcast_capture "${op_svc}")
  ${DC} exec -T "${op_svc}" cat /tmp/probe_out.json > "${RUN_RESULTS_DIR}/_${scenario_id}_probe.json"
  collect_robot_stats_args "${scenario_id}" "${robot_map_csv}"

  local extra_args=(--udp-mcast "${udp_mcast}")
  if [[ "${scenario_id}" == "zenoh-lan-wan" ]]; then
    if ${DC} exec -T "${op_svc}" bash -c \
      "source /opt/ros/lyrical/setup.bash && out=\$(timeout 10 ros2 service call /robot_1/mission_cmd std_srvs/srv/Trigger '{}') && grep -Eiq 'success[=: ]+true' <<<\"\${out}\""; then
      extra_args+=(--cli-default-ns-ok true)
    else
      extra_args+=(--cli-default-ns-ok false)
    fi
    verify_zenoh_security_and_loopback
    extra_args+=(
      --loopback-multiproc-ok "${LOOPBACK_MP_OK}"
      --wan-spoof-defense-ok "${WAN_DEFENSE_OK}"
    )
  fi

  python3 ./scripts/record_scenario.py \
    --probe-file "${RUN_RESULTS_DIR}/_${scenario_id}_probe.json" \
    "${ROBOT_STAT_ARGS[@]}" \
    --out-file "${RUN_RESULTS_DIR}/${scenario_id}.json" \
    "${extra_args[@]}"
}

run_zenoh_resilience_cases() {
  local robot_map_csv="robot_1=zenoh_r1,robot_2=zenoh_r2"

  echo ""
  echo "================================================================"
  echo "Scenario: 5b. Zenoh under Degraded Wi-Fi/WAN (40+-10ms, 5% loss)"
  echo "================================================================"
  ${DC} exec -T zenohd_hub tc qdisc add dev eth0 root netem delay 40ms 10ms loss 5%
  start_mcast_capture zenoh_op 6
  ${DC} exec -T zenoh_op bash -c \
    "source /opt/ros/lyrical/setup.bash && python3 /testbed/scripts/operator_probe.py --robots robot_1,robot_2 --warmup 1.5 --duration 5.0 --rpc-count 5 --out /tmp/probe_netem.json --ros-args -r __ns:=/operator_pc" >/dev/null
  local netem_mcast
  netem_mcast=$(finish_mcast_capture zenoh_op)
  ${DC} exec -T zenohd_hub tc qdisc del dev eth0 root
  ${DC} exec -T zenoh_op cat /tmp/probe_netem.json > "${RUN_RESULTS_DIR}/_zenoh-netem_probe.json"
  collect_robot_stats_args "zenoh-netem" "${robot_map_csv}"
  python3 ./scripts/record_scenario.py \
    --probe-file "${RUN_RESULTS_DIR}/_zenoh-netem_probe.json" \
    "${ROBOT_STAT_ARGS[@]}" \
    --out-file "${RUN_RESULTS_DIR}/zenoh-netem.json" \
    --udp-mcast "${netem_mcast}"

  echo ""
  echo "================================================================"
  echo "Scenario: 5c. Zenoh Hub Restart Resilience"
  echo "================================================================"
  local cam_before cam_after delta
  cam_before=$(${DC} exec -T zenoh_r1 python3 -c "import json; print(json.load(open('/tmp/agent_stats.json'))['local_cam_rx'])")
  ${DC} restart zenohd_hub
  sleep 4
  cam_after=$(${DC} exec -T zenoh_r1 python3 -c "import json; print(json.load(open('/tmp/agent_stats.json'))['local_cam_rx'])")
  delta=$((cam_after - cam_before))
  echo "Robot 1 onboard camera frames during hub restart: before=${cam_before}, after=${cam_after}, delta=${delta}"
  start_mcast_capture zenoh_op 6
  ${DC} exec -T zenoh_op bash -c \
    "source /opt/ros/lyrical/setup.bash && python3 /testbed/scripts/operator_probe.py --robots robot_1,robot_2 --warmup 2.0 --duration 4.0 --rpc-count 5 --out /tmp/probe_restart.json --ros-args -r __ns:=/operator_pc" >/dev/null
  local restart_mcast
  restart_mcast=$(finish_mcast_capture zenoh_op)
  ${DC} exec -T zenoh_op cat /tmp/probe_restart.json > "${RUN_RESULTS_DIR}/_zenoh-hub-restart_probe.json"
  collect_robot_stats_args "zenoh-hub-restart" "${robot_map_csv}"
  python3 ./scripts/record_scenario.py \
    --probe-file "${RUN_RESULTS_DIR}/_zenoh-hub-restart_probe.json" \
    "${ROBOT_STAT_ARGS[@]}" \
    --out-file "${RUN_RESULTS_DIR}/zenoh-hub-restart.json" \
    --udp-mcast "${restart_mcast}" \
    --hub-restart-cam-delta "${delta}"
}

echo "Building ROS 2 Lyrical Luth testbed image..."
${DC} --profile dds-baseline build

run_profile_case "dds-baseline" "dds-baseline" "dds_base_op" \
  "robot_1=dds_base_r1,robot_2=dds_base_r2" "robot_1,robot_2" \
  "1. DDS Baseline (Shared LAN, DOMAIN_ID=0)"
run_profile_case "dds-domain" "dds-domain" "dds_dom_op" \
  "robot_1=dds_dom_r1,robot_2=dds_dom_r2" "robot_1,robot_2" \
  "2. DDS Separate ROS_DOMAIN_ID (1 vs 2)"
run_profile_case "dds-cyclone-unicast" "dds-cyclone-unicast" "dds_cyc_op" \
  "robot_1=dds_cyc_r1,robot_2=dds_cyc_r2" "robot_1,robot_2" \
  "3a. CycloneDDS Unicast XML (AllowMulticast=false)"
run_profile_case "dds-static-peers" "dds-static-peers" "dds_sp_op" \
  "robot_1=dds_sp_r1,robot_2=dds_sp_r2" "robot_1,robot_2" \
  "3b. FastDDS Hub-Spoke Static Peers (DISCOVERY_RANGE=LOCALHOST)"
run_profile_case "dds-discovery-server" "dds-discovery-server" "dds_ds_op" \
  "robot_1=dds_ds_r1,robot_2=dds_ds_r2" "robot_1,robot_2" \
  "3c. FastDDS Discovery Server v2 (SUPER_CLIENT LAN)"
run_profile_case "dds-nat" "dds-nat" "dds_nat_op" \
  "robot_1=dds_nat_r1,robot_2=dds_nat_r2" "robot_1,robot_2" \
  "4. FastDDS Discovery Server across NAT / WAN"
run_profile_case "zenoh-lan-wan" "zenoh-lan-wan" "zenoh_op" \
  "robot_1=zenoh_r1,robot_2=zenoh_r2" "robot_1,robot_2" \
  "5a. Zenoh (Local + Hub Routers + ACL across NAT)"

run_zenoh_resilience_cases

run_profile_case "zenoh-scale-tf" "zenoh-scale-tf" "zenoh_op" \
  "robot_1=zenoh_r1,robot_2=zenoh_r2,robot_3=zenoh_r3" "robot_1,robot_2,robot_3" \
  "5d. Zenoh 3-Robot Multi-TF Scaling across NAT (Issue #45)"

python3 ./scripts/verify_benchmarks.py --results-dir "${RUN_RESULTS_DIR}"
