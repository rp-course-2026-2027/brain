# Container guide

[English](README.md) | [Русский](README.ru.md)

Ubuntu 26.04 and ROS 2 Lyrical Luth. All commands below run from the repository
root and require Docker with BuildKit. Images have not been built or tested yet.

## Choose dependencies

Dependency images are independent of application sources. Build only the targets
needed by a service:

| Target | Contents on top of Ubuntu |
| --- | --- |
| `core` | ROS base and Fast DDS RMW |
| `control` | Core + ros2_control and ros2_controllers |
| `nav2` | Core + Nav2 and its bring-up package |
| `moveit` | Core + MoveIt |
| `full` | Core + control, Nav2 and MoveIt |
| `perception` | Core + vision_msgs, PyTorch (CPU) and Ultralytics |

Each feature inherits `core`. The selected apt packages bring their transitive
requirements, which may overlap with other features. `core` does not explicitly
install the heavy robotics stacks. These are dependency choices, not a prescribed
set of application modules.

```bash
docker build -f docker/Dockerfile --target core -t brain/ros-core:lyrical .
docker build -f docker/Dockerfile --target control -t brain/ros-control:lyrical .
docker build -f docker/Dockerfile --target nav2 -t brain/ros-nav2:lyrical .
docker build -f docker/Dockerfile --target moveit -t brain/ros-moveit:lyrical .
docker build -f docker/Dockerfile --target full -t brain/ros-full:lyrical .
```

Run only the commands you need. BuildKit skips unrelated stages. Common image
layers can be reused; service source changes do not invalidate dependency layers.

## Build an application

`DEPENDENCY_IMAGE` selects a local stage or a previously built dependency image.
It defaults to `core`. Both compilation and runtime use the same selected base.

```bash
# Build dependencies as part of this build.
docker build -f docker/Dockerfile --target runtime \
  --build-arg DEPENDENCY_IMAGE=nav2 -t brain/navigation:dev .

# Reuse the MoveIt image built above.
docker build -f docker/Dockerfile --target runtime \
  --build-arg DEPENDENCY_IMAGE=brain/ros-moveit:lyrical \
  -t brain/manipulation:dev .

# Development environment with every robotics feature.
docker build -f docker/Dockerfile --target dev \
  --build-arg DEPENDENCY_IMAGE=full -t brain:dev .
```

The `build` stage adds compilers, colcon, CMake, Ninja and ccache, installs workspace
build dependencies with rosdep, and compiles packages discovered in `workspace/`.
The `dev` stage additionally provides uv and Ruff. The `runtime` stage inherits
the selected dependency image and copies `/workspace/install` from `build`,
without inheriting its compilers or source tree. No static linking is forced.

The workspace currently contains only `.gitkeep`; dependency discovery and
compilation skip it. Its future layout and service boundaries remain undecided.
The generic build discovers all workspace packages: it does not yet select
application packages per service.

Runtime must contain every execution dependency declared by the application.
Packages installed by rosdep only in `build` are not transferred by copying the
install directory. Once modules exist, include their runtime requirements in the
appropriate dependency image. Use matching Ubuntu, ROS versions and CPU
architecture for build and runtime.

## Reuse and combine images

The dependency images can also be parents of separate service Dockerfiles:

```dockerfile
FROM brain/ros-moveit:lyrical AS runtime
COPY --from=application-build --chown=brain:brain /workspace/install/ /workspace/install/
```

Here `application-build` must be a preceding compilation stage or an existing
image containing the compiled application. Copy the application artifacts, not
individual ROS binaries: plugins, shared libraries and resources remain available
through the parent image.

For a custom combination, use a small dependency Dockerfile such as:

```dockerfile
FROM brain/ros-core:lyrical
USER root
RUN install-dependencies features nav2 moveit
USER brain
```

Build and tag it, then pass that tag as `DEPENDENCY_IMAGE`. Two `FROM` statements
do not merge dependency images. For sharing across machines or CI builders,
publish dependency images to your registry and use their full image references.
A local image must be available to the selected builder. Prefer digests for shared
builds: tags can be reassigned. Nothing is published automatically.

## Select dependency versions

Pass versions using `--build-arg NAME=VALUE`. ROS stays on **Lyrical** and the
supported OS stays on **Ubuntu 26.04 (Resolute)**; these arguments do not provide
automatic compatibility with other ROS distributions or Ubuntu releases.

| Argument | Default | What it selects |
| --- | --- | --- |
| `UBUNTU_IMAGE` | `ubuntu:26.04` | Ubuntu base; accepts an Ubuntu 26.04 image digest |
| `DEPENDENCY_IMAGE` | `core` | Dependency stage or previously built image, including a digest |
| `ROS_APT_SOURCE_VERSION` | `1.3.0` | ROS apt repository configuration package; not the ROS distribution version |
| `ROS_BASE_VERSION` | unset | Exact Debian version of `ros-lyrical-ros-base` |
| `RMW_FASTRTPS_VERSION` | unset | Exact Debian version of `ros-lyrical-rmw-fastrtps-cpp` |
| `ROS2_CONTROL_VERSION` | unset | Exact Debian version of `ros-lyrical-ros2-control` |
| `ROS2_CONTROLLERS_VERSION` | unset | Exact Debian version of `ros-lyrical-ros2-controllers` |
| `NAV2_VERSION` | unset | Exact Debian version of `ros-lyrical-navigation2` |
| `NAV2_BRINGUP_VERSION` | unset | Exact Debian version of `ros-lyrical-nav2-bringup` |
| `MOVEIT_VERSION` | unset | Exact Debian version of `ros-lyrical-moveit` |
| `UV_VERSION` | `0.9.16` | uv version in the `dev` stage |
| `RUFF_VERSION` | `0.14.8` | Ruff version in the `dev` stage |

An unset or empty ROS package version uses the apt repository candidate. A supplied
version is passed as `package=version`; an unavailable or incompatible version
fails installation. Use the complete Debian version, including any epoch, release
suffix and build timestamp, not just the upstream version. List available versions
using a previously built core image (this downloads apt indexes, not the stacks):

See the APT documentation for [exact version installation](https://manpages.debian.org/bookworm/apt/apt-get.8.en.html)
and [listing available versions](https://manpages.debian.org/bookworm/apt/apt-cache.8.en.html).

```bash
docker run --rm --user root brain/ros-core:lyrical bash -c \
  'apt-get update && apt-cache madison ros-lyrical-moveit ros-lyrical-navigation2 ros-lyrical-ros2-control'

# Replace the placeholder with an exact version from apt-cache output.
MOVEIT_DEB_VERSION='<exact Debian version>'
docker build -f docker/Dockerfile --target moveit \
  --build-arg MOVEIT_VERSION="$MOVEIT_DEB_VERSION" \
  -t brain/ros-moveit:pinned .

docker build -f docker/Dockerfile --target dev \
  --build-arg DEPENDENCY_IMAGE=brain/ros-moveit:pinned \
  --build-arg UV_VERSION=0.9.16 --build-arg RUFF_VERSION=0.14.8 \
  -t brain:dev .
```

Version arguments apply only to stages that install those packages. When
`DEPENDENCY_IMAGE` refers to an external image, its ROS/Ubuntu contents are already
built: rebuild that dependency image to change them. For custom dependency
Dockerfiles, declare the matching `ARG` before `RUN install-dependencies features`.
The installer reads the same names as environment variables.

Pinning a metapackage does **not** freeze all its transitive dependencies. The
compiler/system packages and rosdep-resolved dependencies also follow apt unless
separately constrained. For repeatable reuse, publish the dependency image and
select it by digest; replace the placeholder below with the actual registry digest:

```bash
docker build -f docker/Dockerfile --target runtime \
  --build-arg DEPENDENCY_IMAGE='ghcr.io/your-org/ros-moveit@sha256:<digest>' \
  -t brain/manipulation:dev .
```

This fixes the dependency image contents, not subsequent build-stage apt/rosdep
installs. Rebuilding the entire stack reproducibly requires pinning the full
dependency graph and retaining packages in a snapshot repository. Old package
versions may disappear from live apt repositories. `UBUNTU_IMAGE` accepts
`ubuntu:26.04@sha256:<digest>` to pin the OS image as well.

## Scripts and development

- `scripts/install-dependencies.sh`: installs `base`, selected `features`, `build`,
  `dev` or discovered `workspace` dependencies. Installation runs as root inside
  the image; features require base, and dev/workspace require build tooling.
- `scripts/build.sh`: builds discovered packages with Ninja and ccache, producing
  a merged install without symlinks into the source tree.
- `scripts/entrypoint.sh`: loads ROS and the optional application overlay, then
  executes the container command.
- `scripts/healthcheck.sh`: checks middleware initialization, not robot readiness.

```bash
docker run --rm -it --init \
  --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$(pwd)/workspace,dst=/workspace" \
  brain:dev bash

# Inside the development container:
build-workspace
uv --version
ruff check .
```

Dev and runtime images run as an unprivileged user. The dev bind mount preserves
source changes and build output; matching the host UID/GID avoids root-owned
files on Linux. Dev HOME is `/tmp/brain-home`, ccache uses `/workspace/.ccache`.
The default command is `sleep infinity`; no robot is launched automatically.

The build context is the repository root. `Dockerfile.dockerignore` limits its
contents and excludes generated workspace output. Compose contains only the
project name and empty services; root `.devcontainer/` and CI remain placeholders.
No device access, sim/real bring-up, application recovery or DDS/Zenoh isolation
policies are configured before application requirements exist.

By default, ROS apt-source, uv and Ruff versions are pinned; Ubuntu and ROS apt
packages follow upstream repositories. See the version selection section above
for explicit pins and their limits.

## References

Research checked on 2026-12-10:

- [Lyrical release announcement](https://discourse.openrobotics.org/t/ros-2-lyrical-luth-released/55021)
- [Released ROS packages and platforms](https://github.com/ros/rosdistro/blob/master/lyrical/distribution.yaml)
- [Official ROS apt-source package](https://github.com/ros-infrastructure/ros-apt-source/releases/tag/1.3.0)
- [Docker stages and external images](https://docs.docker.com/build/building/multi-stage/)
- [Dockerfile-specific ignore files](https://docs.docker.com/build/concepts/context/#dockerignore-files)
- [Docker build arguments](https://docs.docker.com/build/building/variables/)
