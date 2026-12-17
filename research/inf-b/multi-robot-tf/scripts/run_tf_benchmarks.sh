#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

DC="docker compose -p infb_multi_robot_tf_bench"
RESULTS_BASE_DIR="${RESULTS_DIR:-/tmp/infb_multi_robot_tf_results}"
mkdir -p "${RESULTS_BASE_DIR}"
RUN_RESULTS_DIR="$(mktemp -d "${RESULTS_BASE_DIR%/}/run-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
echo "Benchmark run directory: ${RUN_RESULTS_DIR}"

cleanup() {
  ${DC} \
    --profile global-tf-collision \
    --profile namespaced-tf-zenoh \
    down -v --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "Building ROS 2 Lyrical Luth multi-robot /tf testbed image..."
${DC} --profile namespaced-tf-zenoh build

run_tf_case() {
  local profile="$1"
  local robots="$2"
  echo ""
  echo "================================================================"
  echo "Scenario: ${profile}"
  echo "================================================================"
  cleanup
  ${DC} --profile "${profile}" up -d
  sleep 4

  if ! ${DC} exec -T operator_pc bash -c \
    "source /opt/ros/lyrical/setup.bash && python3 /testbed/scripts/tf_verifier.py --scenario ${profile} --robots ${robots} --duration 5.0 --out /tmp/${profile}.json"; then
    echo "FAILED scenario ${profile}; container logs:"
    ${DC} --profile "${profile}" logs --tail=40
    return 1
  fi
  ${DC} exec -T operator_pc cat "/tmp/${profile}.json" > "${RUN_RESULTS_DIR}/${profile}.json"
}

run_tf_case "global-tf-collision" "robot_1,robot_2"
run_tf_case "namespaced-tf-zenoh" "robot_1,robot_2,robot_3"

echo ""
echo "TF_BENCHMARK_SUITE_OK (2/2 scenarios verified)"
