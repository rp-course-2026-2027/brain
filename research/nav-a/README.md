# NAV-A: youBot simulation and lidar SLAM

KUKA youBot base with two lidars in Gazebo, and 2D mapping and localization with Cartographer.

* [Gazebo simulation](docs/gazebo-sim.md): how to run, topics, TF tree, lidars, arena
* [Mapping and localization](docs/run.md): how to run Cartographer
* [Integration guide](docs/integration.md): for the Nav2 and fleet-manager teams
* [Report](docs/report.md): what we did and the results

## Folders

* `docs/`: documentation and pictures
* `maps/`: saved maps, `nav_a_arena` of our arena and `nav_a_arena_full` of the default world
* `nav_a_cartographer/`: ROS 2 package with the Cartographer config and launch files
* `sim/`: Docker environment, robot patches, scripts and RViz config

## Rosbag

[nav_a_arena.zip](https://drive.google.com/file/d/13eH_-xLoXly_Fg-FzkWpOPR4dFhaNy2Z/view?usp=sharing): the robot drives two routes through the arena, including sideways and turning in place.
It was recorded with [`follow_waypoints.py`](sim/scripts/follow_waypoints.py), without Cartographer.

Topics: `/front_scan`, `/rear_scan`, `/odom`, `/tf`, `/tf_static`, `/clock`.

Unzip it into `sim/bags/`, stop Gazebo, and play it without `--clock`, because the bag already has `/clock`:

```bash
docker exec -it nav-a-sim-gui bash -ic "ros2 bag play bags/nav_a_arena"
```
