#!/usr/bin/env bash
set -euo pipefail

: "${ROBOT_ID:?ROBOT_ID must be set}"
PEER_IDS="${PEER_IDS:-}"
WAN_GW="${WAN_GW:-}"
WAN_IFACE="${WAN_IFACE:-eth0}"
ZENOH_HUB_ENDPOINT="${ZENOH_HUB_ENDPOINT:-tcp/10.242.30.10:7447}"
ZENOH_LOCAL_PORT="${ZENOH_LOCAL_PORT:-7447}"
ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-0}"
ROUTER_CFG="/tmp/zenoh_${ROBOT_ID}_router.json5"

if [[ -n "${WAN_GW}" ]]; then
  ip route replace 10.242.30.0/24 via "${WAN_GW}"
fi

set +u
source /opt/ros/lyrical/setup.bash
set -u

export PYTHONPATH="/testbed${PYTHONPATH:+:${PYTHONPATH}}"
python3 -m isolation_testbed \
  --mode robot \
  --robot-id "${ROBOT_ID}" \
  --hub-endpoint "${ZENOH_HUB_ENDPOINT}" \
  --domain-id "${ROS_DOMAIN_ID}" \
  --wan-iface "${WAN_IFACE}" \
  --local-port "${ZENOH_LOCAL_PORT}" \
  --out "${ROUTER_CFG}"

ZENOH_ROUTER_CONFIG_URI="${ROUTER_CFG}" ZENOH_CONFIG_OVERRIDE="" \
  ros2 run rmw_zenoh_cpp rmw_zenohd &
ZENOHD_PID=$!

cleanup() {
  if [[ -n "${AGENT_PID:-}" ]] && kill -0 "${AGENT_PID}" 2>/dev/null; then
    kill -TERM "${AGENT_PID}" 2>/dev/null || true
    wait "${AGENT_PID}" 2>/dev/null || true
  fi
  if kill -0 "${ZENOHD_PID}" 2>/dev/null; then
    kill -TERM "${ZENOHD_PID}" 2>/dev/null || true
    wait "${ZENOHD_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

python3 - "${ZENOHD_PID}" "${ZENOH_LOCAL_PORT}" <<'PY'
import os
import socket
import sys
import time

pid = int(sys.argv[1])
port = int(sys.argv[2])
for _ in range(50):
    try:
        os.kill(pid, 0)
    except OSError:
        sys.exit("Local rmw_zenohd exited unexpectedly during startup")
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.1):
            sys.exit(0)
    except OSError:
        time.sleep(0.1)
sys.exit(f"Timed out waiting for local rmw_zenohd on 127.0.0.1:{port}")
PY

python3 /testbed/scripts/robot_agent.py \
  --robot-id "${ROBOT_ID}" \
  --peer-ids "${PEER_IDS}" \
  --ros-args -r "__ns:=/${ROBOT_ID}" -r /tf:=tf -r /tf_static:=tf_static &
AGENT_PID=$!
wait "${AGENT_PID}"
