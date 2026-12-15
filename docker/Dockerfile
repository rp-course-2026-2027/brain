# syntax=docker/dockerfile:1
ARG DEPENDENCY_IMAGE=core
ARG UBUNTU_IMAGE=ubuntu:26.04

FROM ${UBUNTU_IMAGE} AS base

ARG ROS_APT_SOURCE_VERSION=1.3.0
ARG ROS_BASE_VERSION
ARG RMW_FASTRTPS_VERSION
ENV ROS_DISTRO=lyrical LANG=C.UTF-8 LC_ALL=C.UTF-8
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
COPY --chmod=755 docker/scripts/install-dependencies.sh /usr/local/bin/install-dependencies
RUN install-dependencies base
RUN useradd --create-home --uid 10001 brain && mkdir -p /workspace/install \
    && chown -R brain:brain /workspace
COPY --chmod=755 docker/scripts/entrypoint.sh docker/scripts/healthcheck.sh /usr/local/bin/
WORKDIR /workspace
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 CMD ["/usr/local/bin/healthcheck.sh"]
CMD ["sleep", "infinity"]

FROM base AS core
USER brain

FROM core AS control
ARG ROS2_CONTROL_VERSION
ARG ROS2_CONTROLLERS_VERSION
USER root
RUN install-dependencies features control
USER brain

FROM core AS nav2
ARG NAV2_VERSION
ARG NAV2_BRINGUP_VERSION
USER root
RUN install-dependencies features nav2
USER brain

FROM core AS moveit
ARG MOVEIT_VERSION
USER root
RUN install-dependencies features moveit
USER brain

FROM core AS perception
ARG TORCH_VERSION
ARG TORCHVISION_VERSION
ARG ULTRALYTICS_VERSION
USER root
RUN install-dependencies features perception \
    && mkdir -p /models && chown brain:brain /models
USER brain

FROM core AS full
ARG ROS2_CONTROL_VERSION
ARG ROS2_CONTROLLERS_VERSION
ARG NAV2_VERSION
ARG NAV2_BRINGUP_VERSION
ARG MOVEIT_VERSION
USER root
RUN install-dependencies features control nav2 moveit
USER brain

FROM ${DEPENDENCY_IMAGE} AS build
USER root
RUN install-dependencies build
COPY --chmod=755 docker/scripts/build.sh /usr/local/bin/build-workspace
COPY workspace/ /workspace/
RUN install-dependencies workspace \
    && build-workspace \
    && chown -R brain:brain /workspace

FROM build AS dev
ARG UV_VERSION=0.9.16
ARG RUFF_VERSION=0.14.8
RUN install-dependencies dev
ENV PATH="/opt/tooling/bin:${PATH}" HOME=/tmp/brain-home CCACHE_DIR=/workspace/.ccache
USER brain
CMD ["sleep", "infinity"]

FROM ${DEPENDENCY_IMAGE} AS runtime
USER root
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 && rm -rf /var/lib/apt/lists/*
# YOLO-World needs OpenAI CLIP (ultralytics fork) at runtime; --no-deps keeps torch/numpy untouched.
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && pip install --no-cache-dir --break-system-packages --no-deps git+https://github.com/ultralytics/CLIP.git \
    && pip install --no-cache-dir --break-system-packages ftfy regex tqdm \
    && apt-get purge -y git && rm -rf /var/lib/apt/lists/*
COPY --from=build --chown=brain:brain /workspace/install/ /workspace/install/
USER brain
CMD ["sleep", "infinity"]
