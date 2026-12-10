#!/usr/bin/env bash
# Loads ROS and the optional workspace overlay, prepares HOME, then executes the container command.
set -e
source "/opt/ros/${ROS_DISTRO}/setup.bash"
if [[ -f /workspace/install/setup.bash ]]; then
    source /workspace/install/setup.bash
fi
mkdir -p "$HOME"
exec "$@"
