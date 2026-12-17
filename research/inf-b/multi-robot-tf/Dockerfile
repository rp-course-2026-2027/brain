FROM ros:lyrical-ros-base

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONPATH=/testbed

RUN apt-get update && apt-get install -y --no-install-recommends \
    ros-lyrical-rmw-zenoh-cpp \
    ros-lyrical-robot-state-publisher \
    ros-lyrical-tf2-ros \
    ros-lyrical-tf2-msgs \
    ros-lyrical-tf2-tools \
    ros-lyrical-geometry-msgs \
    ros-lyrical-sensor-msgs \
    procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /testbed
COPY urdf /testbed/urdf
COPY launch /testbed/launch
COPY tf_testbed /testbed/tf_testbed
COPY scripts /testbed/scripts
RUN sed -i 's/\r$//' \
      /testbed/scripts/*.sh \
      /testbed/scripts/*.py \
      /testbed/launch/*.py \
      /testbed/tf_testbed/*.py \
      /testbed/urdf/*.urdf \
    && chmod +x /testbed/scripts/*.sh /testbed/scripts/*.py
