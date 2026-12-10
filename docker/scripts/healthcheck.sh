#!/usr/bin/env bash
# Checks ROS middleware initialization by creating a temporary node; does not check robot readiness.
set -e
source "/opt/ros/${ROS_DISTRO}/setup.bash"
python3 - <<'PY'
import rclpy

rclpy.init()
node = rclpy.create_node("container_healthcheck", enable_rosout=False)
node.destroy_node()
rclpy.shutdown()
PY
