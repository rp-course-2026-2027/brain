
# NAV-A Simulation

## Docker

```bash
cd research/nav-a

mkdir -p sim/maps
cp maps/nav_a_arena_full.{pbstream,pgm,yaml} sim/maps/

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

The saved map `nav_a_arena_full` shows the default world, not our arena `nav_a_arena.world`.

```bash
docker exec -it nav-a-sim-gui bash
source /nav-a-sim/install/setup.bash

ros2 launch nav_a_cartographer localization.launch.py \
  map_file:=/nav-a-sim/maps/nav_a_arena_full.pbstream \
  use_rviz:=true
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

## Localization check

```bash
ros2 run tf2_ros tf2_echo map base_footprint
```


