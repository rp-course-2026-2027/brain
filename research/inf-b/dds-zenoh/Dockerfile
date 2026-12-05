FROM ros:lyrical-ros-base

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONPATH=/testbed

RUN apt-get update && apt-get install -y --no-install-recommends \
    ros-lyrical-rmw-zenoh-cpp \
    ros-lyrical-rmw-cyclonedds-cpp \
    ros-lyrical-rmw-fastrtps-cpp \
    ros-lyrical-fastdds \
    ros-lyrical-tf2-ros \
    ros-lyrical-tf2-msgs \
    ros-lyrical-sensor-msgs \
    ros-lyrical-diagnostic-msgs \
    ros-lyrical-std-srvs \
    iproute2 \
    iptables \
    iputils-ping \
    tcpdump \
    procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /testbed
COPY configs /testbed/configs
COPY isolation_testbed /testbed/isolation_testbed
COPY scripts /testbed/scripts
RUN sed -i 's/\r$//' \
      /testbed/scripts/*.sh \
      /testbed/scripts/*.py \
      /testbed/isolation_testbed/*.py \
      /testbed/configs/* \
    && chmod +x /testbed/scripts/*.sh /testbed/scripts/*.py
