# Gazebo simulation

KUKA youBot base with two lidars in a test arena: ROS 2 Humble + Gazebo Classic 11 in Docker.

## How to run

You need Linux with a desktop and Docker Engine with Compose v2 (`docker compose`).

### Build (first time)

```bash
cd research/nav-a/sim/docker
docker compose build
xhost +SI:localuser:root
docker compose --profile gui up -d gui
docker exec -it nav-a-sim-gui scripts/setup_sim.sh
docker exec -it nav-a-sim-gui bash -ic "colcon build --symlink-install --base-paths sim nav_a_cartographer"
```

After a reboot, only `xhost` and `docker compose --profile gui up -d gui` are needed again.

### Terminal 1: Gazebo with the arena

```bash
docker exec -it nav-a-sim-gui bash -ic "ros2 launch youbot_gazebo start_world.launch.py world:=/nav-a-sim/install/youbot_gazebo/share/youbot_gazebo/worlds/nav_a_arena.world"
```

Without `world:=...` Gazebo opens the default world of the original package.

### Terminal 2: robot

Run it when the Gazebo window shows the arena. The command keeps running.

```bash
docker exec -it nav-a-sim-gui bash -ic "ros2 launch youbot_gazebo spawn_youbot_ros2.launch.xml"
```

### Terminal 3: RViz

```bash
docker exec -it nav-a-sim-gui bash -ic "rviz2 -d /nav-a-sim/rviz/nav_a_sim.rviz --ros-args -p use_sim_time:=true"
```

### Terminal 4: keyboard

```bash
docker exec -it nav-a-sim-gui bash -ic "ros2 run teleop_twist_keyboard teleop_twist_keyboard"
```

`i` / `,` drive forward / back, `j` / `l` turn, `Shift`+`J` / `Shift`+`L` drive left / right, `k` stops.

## What you should see

![RViz: front scan red, rear scan green](images/rviz_arena.png)

Front scan is red, rear scan is green, odometry is yellow. The bottom wall is missing here because it is
farther away than the lidar range.

## Topics

| Topic | Type | Rate | Frame |
|---|---|---|---|
| `/front_scan` | `sensor_msgs/msg/LaserScan` | 10 Hz | `base_laser_front_link` |
| `/rear_scan` | `sensor_msgs/msg/LaserScan` | 10 Hz | `base_laser_rear_link` |
| `/odom` | `nav_msgs/msg/Odometry` | 20 Hz | `odom` → `base_footprint` |
| `/cmd_vel` (input) | `geometry_msgs/msg/Twist` | – | – |

Rates are in simulation time. If Gazebo runs slower than real time, `ros2 topic hz` shows less.

Issue #29 planned the names `/scan_front` and `/scan_rear`. The real names are `/front_scan` and `/rear_scan`.

## TF tree

```text
odom
└── base_footprint
    └── base_link
        ├── base_laser_front_link
        ├── base_laser_rear_link
        └── caster_link_{fl,fr,bl,br}
            └── wheel_link_{fl,fr,bl,br}
```

The Gazebo plugin (node `object_controller`) publishes both `/odom` and `odom → base_footprint`.
There is no `map` frame: it appears only when Cartographer runs.

## Lidars

Both lidars have the same settings, based on the Hokuyo URG-04LX-UG01.

| | |
|---|---|
| Rays | 683 |
| Angles | -119.9° to +119.9° |
| Range | 0.05 to 5.6 m |
| Noise | 1 mm (standard deviation) |
| Position | 0.30 m in front of / behind the center of `base_link`, 5 cm above the floor |

The robot sees its own wheels at 97.7° and more on both sides. Use only -97° to +97°.

## Arena

![Top view of the arena](images/arena_layout.png)

A 6 × 8 m room with walls 1 m high. The robot starts at (0, 0) and looks along +x. Nothing in the arena moves.
The world file is `nav_a_arena.world`, created by [`06-arena-world.diff`](../sim/patches/06-arena-world.diff).

| Object | Center x, y [m] | Size x × y × height [m] |
|---|---|---|
| Room (inside) | 0, 0 | 6.0 × 8.0 × 1.0 |
| Alcove (inside) | 3.5, 2.0 | 1.0 × 1.6 × 1.0 |
| `pillar` | -0.60, 1.00 | 0.30 × 0.30 × 1.00 |
| `table_1` | -2.35, -1.00 | 0.60 × 1.20 × 0.75 |
| `table_2` | 1.50, -3.35 | 1.20 × 0.60 × 0.75 |
| `table_3` | 0.30, 3.35 | 1.20 × 0.60 × 0.75 |
| `bin_1` | 2.55, -1.00 | 0.40 × 0.40 × 0.40 |
| `bin_2` | -2.55, 2.20 | 0.40 × 0.40 × 0.40 |
| `box_1` (turned by 17°) | 1.00, 1.00 | 0.25 × 0.25 × 0.25 |
| `box_2` | -1.00, -1.80 | 0.30 × 0.20 × 0.20 |
| `box_3` | 3.50, 2.30 | 0.30 × 0.30 × 0.30 |

Three 5 cm cubes lie on the tables: two on `table_2`, one on `table_3`. The lidars see only the table legs
(4 × 4 cm), not the table tops or the cubes.

## Good to know

* **Odometry is perfect:** `/odom` is the true pose in Gazebo, without slip or drift. The real robot will be worse.
* **Turning is slower than commanded:** the robot reaches about 90 % of `angular.z`. Driving forward, back and
  sideways reaches 100 %. `/odom` shows the true motion.
* **The robot does not stop by itself:** it repeats the last `/cmd_vel`. Send zeros (`k` on the keyboard) to stop.
* **`scan_time` and `time_increment` are 0** in both scans.
* **If there are no scans or Gazebo crashes at the start,** run `docker compose --profile gui restart gui`
  in `sim/docker` and start again from terminal 1.
* **Do not run Gazebo in two containers at the same time:** they share the host network.
