FROM osrf/ros:humble-desktop-full

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        patch \
        python3-colcon-common-extensions \
        python3-pytest \
        ros-humble-gazebo-ros-pkgs \
        ros-humble-xacro \
        ros-humble-robot-state-publisher \
        ros-humble-joint-state-publisher \
        ros-humble-navigation2 \
        ros-humble-nav2-bringup \
        ros-humble-nav2-mppi-controller \
        ros-humble-nav2-collision-monitor \
        libxtensor-dev \
        libxsimd-dev \
        python3-yaml \
        ros-humble-nav2-simple-commander \
        ros-humble-cartographer \
        ros-humble-cartographer-ros \
        ros-humble-slam-toolbox \
        ros-humble-teleop-twist-keyboard \
        ros-humble-tf2-tools \
    && rm -rf /var/lib/apt/lists/*

RUN rosdep update --rosdistro humble || true

ENV GAZEBO_MODEL_DATABASE_URI=""
ENV GAZEBO_MODEL_PATH=/usr/share/gazebo-11/models

RUN echo 'source /opt/ros/humble/setup.bash' >> /root/.bashrc \
 && echo 'source /usr/share/gazebo/setup.sh' >> /root/.bashrc \
 && echo '[ -f /nav-c/install/setup.bash ] && source /nav-c/install/setup.bash' >> /root/.bashrc

WORKDIR /nav-c
CMD ["bash"]
