#!/usr/bin/env bash
# Checks the ROS environment and this package's generated configuration.
# Usage: scripts/preflight.sh

set -uo pipefail

PKG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="${PKG_DIR}/config"

failures=0
warnings=0

ok() { printf '  ok      %s\n' "$*"; }
fail() { failures=$((failures + 1)); printf '  FAIL    %s\n' "$*"; }
warn() { warnings=$((warnings + 1)); printf '  warn    %s\n' "$*"; }
note() { printf '          %s\n' "$*"; }

have_cmd() { command -v "$1" >/dev/null 2>&1; }
have_pkg() { ros2 pkg prefix "$1" >/dev/null 2>&1; }

echo "== ROS environment"
if [ -n "${ROS_DISTRO:-}" ]; then
  ok "ROS_DISTRO=${ROS_DISTRO}"
else
  fail "ROS_DISTRO is empty"
  note "source /opt/ros/<distro>/setup.bash, or enter the course container"
fi

if have_cmd ros2; then
  ok "ros2 on PATH"
else
  fail "ros2 not found"
fi

if have_cmd colcon; then
  ok "colcon on PATH"
else
  warn "colcon not found; needed only to build the workspace"
fi

echo "== MoveIt packages"
if have_cmd ros2; then
  for pkg in \
    moveit_core \
    moveit_ros_move_group \
    moveit_kinematics \
    moveit_planners_ompl \
    moveit_ros_visualization \
    moveit_configs_utils \
    moveit_setup_assistant \
    robot_state_publisher \
    rviz2 \
    tf2_ros \
    joint_state_publisher_gui; do
    if have_pkg "$pkg"; then
      ok "$pkg"
    else
      fail "$pkg missing"
    fi
  done

  for pkg in controller_manager ros2_controllers; do
    if have_pkg "$pkg"; then
      ok "$pkg"
    else
      warn "$pkg missing; trajectory execution will not work"
    fi
  done
else
  warn "ros2 not available: package checks skipped"
fi

echo "== Stage A: stock-robot demo"
if have_cmd ros2; then
  if have_pkg moveit_resources_panda_moveit_config; then
    ok "moveit_resources_panda_moveit_config"
    note "ros2 launch moveit_resources_panda_moveit_config demo.launch.py"
  elif have_pkg moveit_resources_panda; then
    warn "panda description without the moveit config package"
    note "install ros-\${ROS_DISTRO}-moveit-resources-panda-moveit-config"
  else
    warn "no panda config package; any stock robot works, pick what this image ships"
    note "ros2 pkg list | grep moveit_resources"
  fi
else
  warn "ros2 not available: skipped"
fi

echo "== Stage B: generated configuration for the youBot"
if [ -f "${CONFIG_DIR}/youbot.urdf" ] || [ -f "${CONFIG_DIR}/youbot.urdf.xacro" ]; then
  ok "URDF in config/"
elif have_cmd ros2 && have_pkg youbot_description; then
  YOUBOT_DESC_SHARE="$(ros2 pkg prefix youbot_description)/share/youbot_description"
  if [ -f "${YOUBOT_DESC_SHARE}/robots/youbot.urdf.xacro" ]; then
    ok "URDF from youbot_description (robots/youbot.urdf.xacro)"
  else
    fail "youbot_description installed, but robots/youbot.urdf.xacro is missing"
  fi
else
  fail "no config/youbot.urdf(.xacro) and youbot_description package not found"
  note "install/build youbot_description or generate a URDF copy via Setup Assistant"
fi

if [ -f "${CONFIG_DIR}/youbot.srdf" ]; then
  ok "youbot.srdf"
else
  fail "no config/youbot.srdf"
  note "run: ros2 run moveit_setup_assistant moveit_setup_assistant \\"
  note "       --config_pkg \"\$(ros2 pkg prefix youbot_moveit_config)/share/youbot_moveit_config\""
fi

for file in kinematics.yaml joint_limits.yaml moveit.rviz ompl_planning.yaml; do
  if [ -f "${CONFIG_DIR}/${file}" ]; then
    ok "config/${file}"
  else
    fail "no config/${file}"
  fi
done

for file in ros2_controllers.yaml moveit_controllers.yaml; do
  if [ -f "${CONFIG_DIR}/${file}" ]; then
    ok "config/${file}"
  else
    warn "no config/${file}; execution needs it, planning does not"
  fi
done

if [ -f "${PKG_DIR}/.setup_assistant" ]; then
  ok ".setup_assistant present: the package is generated"
else
  warn "no .setup_assistant at the package root: still a skeleton"
fi

echo
if [ "${failures}" -eq 0 ] && [ "${warnings}" -eq 0 ]; then
  echo "All checks passed."
  exit 0
fi
echo "${failures} failure(s), ${warnings} warning(s)."
[ "${failures}" -eq 0 ] || exit 1
exit 0
