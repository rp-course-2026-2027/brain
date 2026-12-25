# NAV-C Research Report: SLAM & Nav2 on KUKA youBot

> Deliverable for [issue #34](https://github.com/rp-course-2026-2027/brain/issues/34) (`team-NAV-C`).

> Historical research report: this records the earlier DWB and single-lidar experiments. The shipped release uses dual-lidar Cartographer and MPPI Omni with Corridor Centering and Wall Clearance. See ../README.md for the current configuration and build instructions.

## 1. Robot & Simulation Selection

Per the decision in [issue #29](https://github.com/rp-course-2026-2027/brain/issues/29#issuecomment-7313523101) and [issue #34](https://github.com/rp-course-2026-2027/brain/issues/34), we use `gokulkchenchani/youbot_nav2_ros2` pinned at commit `53d1ca9` with the three NAV-A patches rather than `a2s-institute/youbot_simulation` (which lacks ROS 2 laser/base plugins and a working description launch on Humble).

### Verified Simulation Interface

| Interface | Name | Type / Details |
|---|---|---|
| Velocity command | `/cmd_vel` | `geometry_msgs/msg/Twist` (omnidirectional `vx`, `vy`, `wz` via `libgazebo_ros_planar_move.so`) |
| Odometry | `/odom` | `nav_msgs/msg/Odometry`, 30 Hz, `odom -> base_footprint` TF |
| Front lidar | `/front_scan` | `sensor_msgs/msg/LaserScan`, 10 Hz, `frame_id: base_laser_front_link` (after patch `01`), 180 deg, `[0.05, 5.6]` m |
| TF tree | `map -> odom -> base_footprint -> base_link -> base_laser_front_link` | `map -> odom` published by SLAM or AMCL; `base_laser_front_link` at `(0.30, 0.0, -0.03)` from `base_link` |

## 2. SLAM Setup & Backend Comparison

Issue #34 requests evaluating SLAM (`slam gmapping`, `cartographer`) for mapping alongside Nav2:

| Backend | ROS 2 Humble Status | Role in `nav_c_navigation` | Notes |
|---|---|---|---|
| `slam_gmapping` | Legacy ROS 1 package (no official `ros-humble-*` apt binary) | Replaced by `slam_toolbox` | Retained only as historical reference |
| **Cartographer 2D** (`cartographer_ros`) | Official Humble binary (`ros-humble-cartographer-ros`) | **Primary (`slam_backend:=cartographer`)** | Matches NAV-A (#30) direction; natively supports `num_laser_scans = 2` for the real dual-Hokuyo youBot without IMU (`use_online_correlative_scan_matching = true`); exports `.pbstream` for pure localization plus `/map` via `cartographer_occupancy_grid_node` |
| **SLAM Toolbox** (`slam_toolbox`) | Official Humble binary (`ros-humble-slam-toolbox`) | **Secondary (`slam_backend:=slam_toolbox`)** | Official ROS 2 successor to `gmapping`; simple YAML configuration, interactive loop closure, and direct compatibility with Nav2 `map_saver_cli` |

### Key Cartographer Decisions (`config/cartographer_2d.lua`)
- `published_frame = "odom"` with `provide_odom_frame = false` and `use_odometry = true`: Gazebo's `planar_move` plugin already publishes `odom -> base_footprint`, so Cartographer publishes only `map -> odom`, avoiding dual-publisher TF conflicts.
- `use_imu_data = false` and `use_online_correlative_scan_matching = true`: matches the real hardware spec (`docs/hardware-spec.md`, no IMU).
- Range limits `[0.08, 5.5]` m match the Hokuyo URG-04LX-UG01.
- Upgrading to dual lidar when NAV-A adds `/scan_rear` requires only setting `num_laser_scans = 2` and remapping `scan_1 -> scan_front`, `scan_2 -> scan_rear`.

## 3. Issues Found in Upstream `youbot_nav2_ros2/youbot_navigation`

Instead of copying upstream's `youbot_navigation` package verbatim, we audited it and built `nav_c_navigation` from scratch to resolve the following defects:

1. **Broken holonomic DWB limits**: upstream set `min_vel_x: 0.5` and `min_vel_y: 0.5`, preventing reverse motion, negative lateral motion, and smooth stopping. Fixed to `min_vel_x: -0.5`, `min_vel_y: -0.5`, `max_vel_x: 0.5`, `max_vel_y: 0.5`, `min_speed_xy: 0.0`.
2. **Velocity smoother stripped sideways motion**: upstream set `max_velocity: [0.7, 0.0, 1.0]` and `min_velocity: [-0.2, 0.0, -1.0]`, zeroing out all holonomic `vy` commands before `/cmd_vel`. Fixed to `[-0.5, -0.5, -1.0]` .. `[0.5, 0.5, 1.0]` with symmetric `y` acceleration limits.
3. **Invalid costmap geometry**: upstream specified both `robot_radius: 2.0` and a rectangular `footprint`, and set `global_costmap` `inflation_radius: 0.2` (smaller than the robot's 0.22 m inscribed radius). Fixed to rectangular footprint `[[0.34, 0.22], [0.34, -0.22], [-0.34, -0.22], [-0.34, 0.22]]` and `inflation_radius: 0.55` in both costmaps.
4. **Launch crashes and lifecycle hang**: upstream `navigation.launch.py` read `os.environ['ROBOT']` unconditionally (crashing with `KeyError`), launched `collision_detector` twice instead of `collision_monitor` (blocking `lifecycle_manager_navigation`), and `youbot_nav2_bringup.launch.py` spawned a static `map -> odom` transform conflicting with AMCL/SLAM. Fixed by delegating lifecycle management to official `nav2_bringup` launch files.
5. **Deprecated & duplicated YAML sections**: upstream included deprecated `recoveries_server`, duplicate `robot_state_publisher` blocks, and duplicate `sim_time` keys. All cleaned up in `config/nav2_params.yaml`.

## 4. Alignment with `brain` Architecture & Migration to Lyrical + MuJoCo

Per `docs/architecture.md`:
- **Layer boundary (L1A)**: `nav_c_navigation` lives strictly at **L1A (Algorithms)**. It consumes `/front_scan`, `/odom`, and TF from L0/L1B and publishes `/cmd_vel` downward.
- **L2 Skill readiness**: `scripts/send_nav_goal.py` wraps Nav2's `NavigateToPose` / `FollowWaypoints` actions with explicit `success | failure | timeout | cancelled` outcomes matching the L2 skill client contract (`BaseSendGoal`, issue #16).
- **Multi-robot namespace & TF**: launch files accept a `namespace` argument, remap `/tf -> tf` and `/tf_static -> tf_static`, and avoid robot prefixes on frame names (`map`, `odom`, `base_footprint`), following Section 6 of `docs/architecture.md`.
- **Porting to ROS 2 Lyrical + MuJoCo**:
  - When L0 switches from Gazebo Classic (`planar_move`) to MuJoCo + `ros2_control` mecanum controller (#6, #32, #44), Nav2 requires no architectural change as long as the same `/cmd_vel`, `/odom`, `/scan_front` (and `/scan_rear`), and TF contracts are exposed.
  - Note for ROS 2 Jazzy/Lyrical Nav2 upgrades: `velocity_smoother` / `controller_server` support `TwistStamped` (`enable_stamped_cmd_vel`), `nav2_behaviors` uses `::` plugin namespaces (`nav2_behaviors::Spin`), and `bt_navigator` no longer requires the full manual `plugin_lib_names` list.

## 5. Experimental Verification Results (ROS 2 Humble + Gazebo Classic Docker)

All three end-to-end modes were executed inside `nav-c-sim:humble` against the patched KUKA youBot in `youbot_empty.world` (`test_zone`):

| Mode | `verify_stack.py` | `send_nav_goal.py` | Saved Map Artifacts |
|---|---|---|---|
| **Cartographer 2D + Nav2** (`slam:=true slam_backend:=cartographer`) | 11/11 PASSED (exit 0) | 5-waypoint closed loop `--demo-route` → `RESULT: success` (exit 0) | `maps/cartographer_map.pgm` (`299×282 @ 0.05 m/pix`), `.yaml`, `.pbstream` (1.1 MB) |
| **SLAM Toolbox + Nav2** (`slam:=true slam_backend:=slam_toolbox`) | 11/11 PASSED (exit 0) | 5-waypoint closed loop `--demo-route` → `RESULT: success` (exit 0, ~66 s) | `maps/slam_toolbox_map.pgm` (`248×239 @ 0.05 m/pix`), `.yaml` |
| **Saved-Map AMCL + Nav2** (`slam:=false map:=/nav-c/maps/slam_toolbox_map.yaml`) | 11/11 PASSED (exit 0) | `--wait-for-amcl --set-initial-pose --x 2.0 --y 2.2 --yaw 1.57` (`3.00 m → 0.15 m`) → `RESULT: success` (exit 0) | Verified localization & path execution on saved map |

![SLAM Maps Comparison](slam_maps_comparison.png)

### Key Findings from Live Testing
1. **Gazebo/Nav2 `params_file` launch arg collision**: `gazebo_ros/launch/gazebo.launch.py` declares a global launch argument named `params_file` defaulting to `''`. When combined in a single launch file (`demo_slam_nav2.launch.py`), this shadowed Nav2's `params_file` default. Resolved by exposing a dedicated `nav2_params_file` argument in `demo_slam_nav2.launch.py` and explicitly passing it to `nav2_bringup.launch.py`.
2. **Cartographer loop closure in symmetric rooms (single 180 deg lidar, no IMU)**: With default `min_score = 0.65`, parallel walls in `test_zone` triggered false loop closures (74–83% match score across ~4.9 m). Tightening `POSE_GRAPH.constraint_builder.min_score = 0.82`, `max_constraint_distance = 3.5`, and increasing odometry/rotation weights eliminated map drift and produced crisp orthogonal walls.
3. **Cartographer vs SLAM Toolbox**: On single 180 deg lidar without IMU, SLAM Toolbox produced sharper wall edges out of the box and completed the 5-waypoint mapping loop faster (~66 s), while Cartographer 2D also exports `.pbstream` state and natively supports `num_laser_scans = 2` for NAV-A's upcoming dual-lidar setup.

