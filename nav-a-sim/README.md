# nav-a-sim

KUKA youBot base in **Gazebo Classic 11 + ROS 2 Humble**, in Docker, so everybody has the same environment.

* two Hokuyo URG-04LX-UG01 lidars like the real robot: `/scan_front`, `/scan_rear` (240°, 683 rays, 10 Hz, 0.02–5.6 m), no IMU
* omnidirectional driving on `/cmd_vel`, odometry on `/odom` (20 Hz)
* a 6 × 8 m test arena ([top view](docs/images/arena_layout.png))
* based on [`gokulkchenchani/youbot_nav2_ros2`](https://github.com/gokulkchenchani/youbot_nav2_ros2) @ `53d1ca9`
  plus 10 patches ([docs/changes.md](docs/changes.md))

## Quick start

Needs only Docker Engine with Compose v2 (`docker compose`), any Linux distro.

```bash
cd docker
docker compose build        # first time ~10–20 min
docker compose up -d sim
docker exec -it nav-a-sim-headless scripts/setup_sim.sh    # once: Repo B + docs/patches/ -> sim/
docker exec -it nav-a-sim-headless bash -ic "colcon build --symlink-install --base-paths sim"
docker exec -it nav-a-sim-headless bash -ic "ros2 launch youbot_gazebo sim.launch.py"
```

Second terminal: `docker exec -it nav-a-sim-headless bash`, then e.g.
`ros2 run teleop_twist_keyboard teleop_twist_keyboard`. All checks at once: `scripts/run_checks.sh`.

With windows: `xhost +SI:localuser:root` on the host, then
`docker compose --profile gui up -d gui` and
`docker exec -it nav-a-sim-gui bash -ic "ros2 launch youbot_gazebo sim.launch.py gui:=true rviz:=true"`.
Don't run Gazebo in both containers at once (shared host network).
The `gui` service needs `/dev/dri` (present on normal desktop installs) and `xhost`.

The container runs as root, so `build/`, `install/`, `log/` and bags belong to root on the host.
Give them back with `docker exec nav-a-sim-headless chown -R --reference=/nav-a-sim /nav-a-sim`.

Launch arguments: `world`, `gui`, `rviz`, `x`, `y`, `yaw`. Bags: `scripts/record_bag.sh loop|strafe` → `bags/`.

## Good to know

* **TF:** `odom → base_footprint → base_link → base_laser_front_link / base_laser_rear_link`.
  `base_footprint` is 8 cm above the floor (same as `base_link`).
* **Odometry is perfect** (no slip, no drift) and starts at the spawn pose, not at 0.
  SLAM/localization will look better than on the real robot.
* **Turning reaches only ~88 %** of the commanded `cmd_vel` angular speed (translation 97–100 %).
  `/odom` still reports the true motion.
* **Lidars see the robot itself** at ±97.8°…±120° (front and rear), always closer than 0.21 m.
  Use `min_range` ≥ 0.25 m or a `laser_filters` angle filter. Next to the robot's sides there is a
  narrow wedge that neither lidar sees.
* **Lidar model is ideal-ish:** σ = 1 cm noise, no dropouts, `scan_time`/`time_increment` = 0.
  Lidar positions (±0.30 m, 5 cm above floor) are estimated, not measured on the real robot.
* **Edit `youbot_description/urdf/youbot_base.urdf`**, not the xacro files (those still use ROS 1 plugins).

## Changing the simulation

Edit files in `sim/`, then save the change as a patch so everybody gets it:

```bash
mkdir -p /tmp/p && cp -a sim /tmp/p/a      # before editing
# ... edit files in sim/ ...
cp -a sim /tmp/p/b && (cd /tmp/p && diff -ruN a b) > docs/patches/11-my-change.diff
rm -rf /tmp/p
```
Add a line for it to `docs/changes.md`. `setup_sim.sh` applies all patches in number order.
