# Changes vs. Repo B

Base: [`gokulkchenchani/youbot_nav2_ros2`](https://github.com/gokulkchenchani/youbot_nav2_ros2), commit `53d1ca9` (2023-10-17).
Only two of its packages are used: `youbot_description` and `youbot_gazebo`. They are not part of our repo:
`scripts/setup_sim.sh` clones Repo B, copies the two packages into `sim/` and applies the patches below.
Everything that differs from Repo B is one of these patches.

Each patch is a plain unified diff in [`patches/`](patches/), relative to `sim/`. Apply them in
order on a fresh copy of the two packages:

```bash
cd sim                      # contains youbot_description/ and youbot_gazebo/ from Repo B
patch -p1 < ../docs/patches/01-laser-frame.diff
patch -p1 < ../docs/patches/02-wheel-friction.diff
# ... and so on, in number order
```

`scripts/check_patches.sh <repo_b_clone>` does exactly this in a temporary folder and checks that the
result is identical to `sim/`. That check passed for the patches below.

| # | Patch | Files | What changes |
|---|---|---|---|
| 01 | [01-laser-frame.diff](patches/01-laser-frame.diff) | `youbot_description/urdf/youbot_base.urdf` | Front scan gets `frame_id` `base_laser_front_link` instead of `base_footprint` (this is fix B1 from the first test) |
| 02 | [02-wheel-friction.diff](patches/02-wheel-friction.diff) | `youbot_base.urdf` | Wheels get zero friction (`mu1`/`mu2` = 0), so `planar_move` moves the base at the commanded speed (fix B2) |
| 03 | [03-front-lidar-urg04lx.diff](patches/03-front-lidar-urg04lx.diff) | `youbot_base.urdf` | Front lidar matches the Hokuyo URG-04LX-UG01: 240°, 683 rays, 0.02–5.6 m, Gaussian noise σ = 0.01 m |
| 04 | [04-scan-topic-rename.diff](patches/04-scan-topic-rename.diff) | `youbot_base.urdf` | Topic `/front_scan` → `/scan_front` (same name as the real robot driver) |
| 05 | [05-rear-lidar.diff](patches/05-rear-lidar.diff) | `youbot_base.urdf` | New rear lidar `base_laser_rear_link` at (−0.30, 0, −0.03), yaw π, same settings, topic `/scan_rear` |
| 06 | [06-package-deps.diff](patches/06-package-deps.diff) | both `package.xml`, `youbot_gazebo/CMakeLists.txt` | Drop the unused `ros2_control`/`rclpy` dependencies; declare the run-time ones (`gazebo_plugins`, `robot_state_publisher`, `launch_ros`, `rviz2`) |
| 07 | [07-arena-world.diff](patches/07-arena-world.diff) | new `youbot_gazebo/worlds/nav_a_arena.world` | 6 × 8 m test room with alcove, pillar, 3 tables, 2 bins, 3 boxes |
| 08 | [08-sim-launch.diff](patches/08-sim-launch.diff) | new `youbot_gazebo/launch/sim.launch.py` | One launch file: world + robot (+ optional Gazebo window and RViz). Arguments `world`, `gui`, `rviz`, `x`, `y`, `yaw` |
| 09 | [09-rviz-config.diff](patches/09-rviz-config.diff) | new `youbot_gazebo/rviz/nav_a_sim.rviz`, `youbot_gazebo/CMakeLists.txt` | RViz config showing both scans, TF, robot, odometry; installed with the package |
| 10 | [10-laser-no-self-collision.diff](patches/10-laser-no-self-collision.diff) | `youbot_base.urdf` | Remove the `<collision>` of both lidar links: with `range_min` 0.02 m every ray started inside the sensor's own housing and hit it |

## Not patches (outside `sim/`)

* `docker/`: Dockerfile and compose file.
* `scripts/`: test and recording tools.

## Left out of Repo B on purpose

`behavior_tree`, `barriertape_costmap_plugin`, `youbot_navigation` (Nav2 / behaviour tree code, not
needed for the simulation) and `media/` (README pictures). Inside the two packages we copied, unused
files were **not** deleted, so the patches stay small: the xacro files (`robots/*.xacro`,
`urdf/**/*.xacro`, still with ROS 1 plugins), `urdf/test.urdf`, `robots/youbot.urdf`, the
`youbot_empty.world` world and the old launch files `start_world.launch.py` /
`spawn_youbot_ros2.launch.xml` (they still work).
