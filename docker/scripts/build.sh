#!/usr/bin/env bash
# Builds discovered ROS workspace packages with colcon, Ninja and ccache; skips an empty workspace.
set -euo pipefail
cd /workspace
set +u
source "/opt/ros/${ROS_DISTRO}/setup.bash"
set -u
mkdir -p install
if [[ -z "$(colcon list --base-paths . --names-only)" ]]; then
    echo "Workspace is empty; no ROS packages to build."
    exit 0
fi
exec colcon build --base-paths . --merge-install \
    --cmake-args -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo \
    -DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache "$@"
