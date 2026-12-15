# NAV-C — SLAM and omnidirectional navigation

Docker environment for KUKA youBot using ROS 2 Humble, Nav2 and Gazebo Classic.

- Cartographer SLAM with front and rear LiDAR.
- MPPI controller with Omni motion model.
- Adaptive corridor centering and wall clearance.
- Adaptive sideways recovery for narrow passages.
- Velocity smoothing and collision monitoring.
- Namespace-aware topic remapping.

## Quick start

Requires Docker Engine with Compose v2.

```bash
cd docker
docker compose build
docker compose up -d sim

docker exec -it nav-c-sim-headless bash -ic \
"cd /nav-c && colcon build --symlink-install --base-paths sim nav_c_navigation nav_c_corridor_centering"

docker exec -it nav-c-sim-headless bash -ic \
"source /nav-c/install/setup.bash && ros2 launch nav_c_navigation demo_slam_nav2.launch.py gui:=false use_rviz:=false slam:=true slam_backend:=cartographer nav_start_delay:=20.0"
```

For Gazebo and RViz on Linux with X11 configured, use the `gui` Compose profile:

```bash
docker compose --profile gui up -d gui
```

Run the build and launch commands in `nav-c-sim-gui` with `gui:=true use_rviz:=true` for the launch. Stop the headless simulation before starting the GUI simulation.

macOS requires a separately configured display server (e.g. VNC).

## Verification

Run in another terminal:

```bash
docker exec -it nav-c-sim-headless bash -ic \
"source /nav-c/install/setup.bash && ros2 run nav_c_navigation verify_stack.py"
```

Build and default-namespace stack checks passed. Composition and non-empty namespace testing are pending.

Based on the [original navigation project](https://github.com/y2421932143-netizen/youbot-nav2-slam).
