#!/usr/bin/env bash
# Installs ROS core, selected robotics features, tooling or discovered workspace dependencies.
set -euo pipefail

if [[ "$EUID" -ne 0 ]]; then
    echo "Dependency installation must run as root inside the container." >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
export ROS_DISTRO="${ROS_DISTRO:-lyrical}"

case "${1:-}" in
    base)
        ros_apt_source_version="${ROS_APT_SOURCE_VERSION:-1.3.0}"
        apt-get update
        apt-get install -y --no-install-recommends ca-certificates curl
        curl -fsSL --retry 3 -o /tmp/ros2-apt-source.deb \
            "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ros_apt_source_version}/ros2-apt-source_${ros_apt_source_version}.resolute_all.deb"
        apt-get install -y /tmp/ros2-apt-source.deb
        apt-get update
        apt-get install -y --no-install-recommends \
            "ros-${ROS_DISTRO}-ros-base${ROS_BASE_VERSION:+=$ROS_BASE_VERSION}" \
            "ros-${ROS_DISTRO}-rmw-fastrtps-cpp${RMW_FASTRTPS_VERSION:+=$RMW_FASTRTPS_VERSION}"
        rm -f /tmp/ros2-apt-source.deb
        ;;
    features)
        shift
        if [[ "$#" -eq 0 ]]; then
            echo "Select at least one feature: control, nav2, moveit, perception." >&2
            exit 2
        fi
        packages=()
        for feature in "$@"; do
            case "$feature" in
                control)
                    packages+=(
                        "ros-${ROS_DISTRO}-ros2-control${ROS2_CONTROL_VERSION:+=$ROS2_CONTROL_VERSION}"
                        "ros-${ROS_DISTRO}-ros2-controllers${ROS2_CONTROLLERS_VERSION:+=$ROS2_CONTROLLERS_VERSION}"
                    )
                    ;;
                nav2)
                    packages+=(
                        "ros-${ROS_DISTRO}-navigation2${NAV2_VERSION:+=$NAV2_VERSION}"
                        "ros-${ROS_DISTRO}-nav2-bringup${NAV2_BRINGUP_VERSION:+=$NAV2_BRINGUP_VERSION}"
                    )
                    ;;
                moveit)
                    packages+=("ros-${ROS_DISTRO}-moveit${MOVEIT_VERSION:+=$MOVEIT_VERSION}")
                    ;;
                perception)
                    packages+=("ros-${ROS_DISTRO}-vision-msgs" python3-pip)
                    install_perception_python=1
                    ;;
                *)
                    echo "Unknown dependency feature: $feature" >&2
                    exit 2
                    ;;
            esac
        done
        apt-get update
        apt-get install -y --no-install-recommends "${packages[@]}"
        if [[ -n "${install_perception_python:-}" ]]; then
            pip install --no-cache-dir --break-system-packages \
                --index-url https://download.pytorch.org/whl/cpu \
                "torch${TORCH_VERSION:+==$TORCH_VERSION}" "torchvision${TORCHVISION_VERSION:+==$TORCHVISION_VERSION}"
            # Debian-installed packages (typing_extensions, urllib3, requests, ...) have no pip RECORD
            # file, so pip cannot replace them. Install over them into /usr/local instead, and keep
            # numpy at the system version so ROS Python packages keep the ABI they were built against.
            system_numpy="$(python3 -c 'import numpy; print(numpy.__version__)')"
            pip install --no-cache-dir --break-system-packages --ignore-installed \
                "ultralytics${ULTRALYTICS_VERSION:+==$ULTRALYTICS_VERSION}" "numpy==${system_numpy}"
        fi
        ;;
    build)
        apt-get update
        apt-get install -y --no-install-recommends \
            build-essential cmake ninja-build ccache git \
            python3-colcon-common-extensions python3-rosdep python3-venv
        ;;
    dev)
        python3 -m venv /opt/tooling
        /opt/tooling/bin/pip install --no-cache-dir \
            "uv==${UV_VERSION:-0.9.16}" "ruff==${RUFF_VERSION:-0.14.8}"
        ;;
    workspace)
        cd /workspace
        set +u
        source "/opt/ros/${ROS_DISTRO}/setup.bash"
        set -u
        packages="$(colcon list --base-paths . --names-only)"
        if [[ -z "$packages" ]]; then
            echo "Workspace is empty; no package dependencies to install."
            exit 0
        fi
        if [[ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]]; then
            rosdep init
        fi
        rosdep update --rosdistro="$ROS_DISTRO"
        apt-get update
        rosdep install --from-paths . --ignore-src --rosdistro "$ROS_DISTRO" -y
        ;;
    *)
        echo "Usage: install-dependencies {base|features FEATURE...|build|dev|workspace}" >&2
        exit 2
        ;;
esac

rm -rf /var/lib/apt/lists/*
