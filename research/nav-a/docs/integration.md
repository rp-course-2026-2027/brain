# Integration guide: localization for Nav2 and fleet manager

The package `nav_a_cartographer` gives you the robot position on a map: the TF `map -> odom` and the topic `map`.
Build and start the simulation first: [gazebo-sim.md](gazebo-sim.md).

## Start

Run one of them, in the container `nav-a-sim-gui`:

```bash
# make a new map
ros2 launch nav_a_cartographer mapping.launch.py

# localize on a saved map
ros2 launch nav_a_cartographer localization.launch.py map_file:=/nav-a-sim/maps/nav_a_arena.pbstream
```

Copy the maps to `sim/maps/` first, and see how to save a new map: [run.md](run.md).

| Argument | Default | Meaning |
|---|---|---|
| `map_file` | required | saved map, `.pbstream` (localization only) |
| `start_x`, `start_y`, `start_yaw` | `0.0` | where the robot is on the map at the start, in m and rad (localization only) |
| `namespace` | empty | robot name, for example `robot1` |
| `use_sim_time` | `true` | set to `false` on the real robot |
| `use_rviz` | `false` | open RViz, only without a namespace |
| `scan_topic`, `rear_scan_topic` | `front_scan`, `rear_scan` | lidar topics |
| `odom_topic` | `odom` | odometry topic |
| `resolution` | `0.05` | cell size of the `map` topic in m |
| `publish_period_sec` | `1.0` | period of the `map` topic in s |

The start position must be roughly right. We tested errors up to 0.5 m and 15°.

### From your own launch file

```python
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource


def generate_launch_description():
    return LaunchDescription([
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(
                get_package_share_directory('nav_a_cartographer'), 'launch', 'localization.launch.py')),
            launch_arguments={
                'namespace': 'robot1',
                'map_file': '/nav-a-sim/maps/nav_a_arena.pbstream',
                'start_x': '0.0',
                'start_y': '0.0',
                'start_yaw': '0.0',
            }.items(),
        ),
    ])
```

## Topics

| Topic | Type | Direction |
|---|---|---|
| `front_scan`, `rear_scan` | `sensor_msgs/msg/LaserScan` | in |
| `odom` | `nav_msgs/msg/Odometry` | in |
| `front_scan_filtered`, `rear_scan_filtered` | `sensor_msgs/msg/LaserScan` | out |
| `map` | `nav_msgs/msg/OccupancyGrid` | out |

* **Use the filtered scans for costmaps.** In the raw scans the robot sees its own wheels.
* Issue #30 says `/scan_front` and `/scan_rear`. The real names are `/front_scan` and `/rear_scan`.

## TF

| Transform | Published by |
|---|---|
| `map -> odom` | `cartographer_node` |
| `odom -> base_footprint` | Gazebo; on the real robot, the base controller |
| `base_footprint -> base_link -> base_laser_front_link`, `base_laser_rear_link` | `robot_state_publisher` |

* **Run our localization or AMCL, never both.** Both publish `map -> odom`. We recommend our localization; AMCL also
  works with our maps, see the [report](report.md#map-check-with-amcl).
* **Set `transform_tolerance` in Nav2 to 0.3 s or more.** `map -> odom` has the time of the last scan. In our test it was
  0.19 to 0.25 s older than the newest odometry. We have not tested it together with Nav2 yet.

## Several robots

Start the launch file once per robot, each with its own `namespace`, start position and `map_file`.
With `namespace:=robot1` all nodes and the topics above are under `/robot1`, also `/robot1/tf` and `/robot1/tf_static`.
Two robots at the same time are not tested yet.

Frame names have **no** robot prefix: `odom`, not `robot1/odom`. Issue #30 asked for a prefix, but
[architecture.md](../../../docs/architecture.md), section 6, says that each robot has its own `tf` topic instead.

All robots that use the same map file share the same `map` frame, so their positions can be compared.

## Real robot

* The driver or base controller must publish `odom -> base_footprint` on `tf`, and the odometry on `odom`
  (or set `odom_topic`).
* `robot_state_publisher` must publish the lidar positions. In the simulation they are estimated, not measured.
* Set `use_sim_time:=false`.
* Everything here was tested only in simulation.
