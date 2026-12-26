
# NAV-A Simulation

## Docker

```bash
cd research/nav-a

mkdir -p sim/maps
cp maps/nav_a_arena*.{pbstream,pgm,yaml} sim/maps/

cd sim/docker

docker compose build
xhost +SI:localuser:root
docker compose --profile gui up -d gui
```

## Build ROS packages (first run)

```bash
docker exec -it nav-a-sim-gui bash

scripts/setup_sim.sh

source /opt/ros/humble/setup.bash

colcon build --symlink-install --base-paths sim nav_a_cartographer

source install/setup.bash
```

## Terminal 1 — Gazebo

```bash
docker exec -it nav-a-sim-gui bash
source /nav-a-sim/install/setup.bash

ros2 launch youbot_gazebo start_world.launch.py
```

## Terminal 2 — Spawn robot

```bash
docker exec -it nav-a-sim-gui bash
source /nav-a-sim/install/setup.bash

ros2 launch youbot_gazebo spawn_youbot_ros2.launch.xml
```

## Terminal 3 — Localization

Use the map of the world that runs in Gazebo:

| World | Map |
|---|---|
| Default world (terminal 1 above) | `nav_a_arena_full` |
| Our arena `nav_a_arena.world`, see [gazebo-sim.md](gazebo-sim.md) | `nav_a_arena` |

```bash
docker exec -it nav-a-sim-gui bash
source /nav-a-sim/install/setup.bash

ros2 launch nav_a_cartographer localization.launch.py \
  map_file:=/nav-a-sim/maps/nav_a_arena_full.pbstream \
  use_rviz:=true
```

Localization needs to know where the robot is on the map. The default is the spawn point (0, 0, 0). If the robot
is somewhere else, add its position in meters and its heading in radians:

```bash
ros2 launch nav_a_cartographer localization.launch.py \
  map_file:=/nav-a-sim/maps/nav_a_arena_full.pbstream \
  start_x:=1.6 start_y:=2.4 start_yaw:=1.57
```

## Terminal 4 — Teleop

```bash
docker exec -it nav-a-sim-gui bash
source /nav-a-sim/install/setup.bash

ros2 run teleop_twist_keyboard teleop_twist_keyboard
```

## Mapping 

```bash
ros2 launch nav_a_cartographer mapping.launch.py use_rviz:=true
```

Start mapping at the spawn point, because the map begins where the robot stands. When the map is complete, save it:

```bash
ros2 service call /finish_trajectory cartographer_ros_msgs/srv/FinishTrajectory "{trajectory_id: 0}"
ros2 service call /write_state cartographer_ros_msgs/srv/WriteState \
  "{filename: '/nav-a-sim/maps/my_map.pbstream', include_unfinished_submaps: true}"
ros2 run cartographer_ros cartographer_pbstream_to_ros_map \
  -pbstream_filename=/nav-a-sim/maps/my_map.pbstream -map_filestem=/nav-a-sim/maps/my_map -resolution=0.05
```

`localization.launch.py` uses the `.pbstream` file, Nav2 uses `.pgm` and `.yaml`.

## Localization check

```bash
ros2 run tf2_ros tf2_echo map base_footprint
```


