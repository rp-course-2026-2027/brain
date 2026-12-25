FROM osrf/ros:humble-desktop-full

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        ros-humble-gazebo-ros-pkgs \
        ros-humble-xacro \
	ros-humble-laser-filters \
        ros-humble-robot-state-publisher \
        ros-humble-joint-state-publisher \
	ros-humble-cartographer-ros \
        python3-colcon-common-extensions \
    && rm -rf /var/lib/apt/lists/*

RUN rosdep update --rosdistro humble

ENV GAZEBO_MODEL_DATABASE_URI=""
ENV GAZEBO_MODEL_PATH=/usr/share/gazebo-11/models

RUN echo 'source /opt/ros/humble/setup.bash' >> /root/.bashrc \
 && echo 'source /usr/share/gazebo/setup.sh' >> /root/.bashrc \
 && echo '[ -f /nav-a-sim/install/setup.bash ] && source /nav-a-sim/install/setup.bash' >> /root/.bashrc

WORKDIR /nav-a-sim
CMD ["bash"]
