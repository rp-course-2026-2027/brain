# NAV-A simulation environment

Docker environment for the youBot simulation: ROS 2 Humble + Gazebo Classic 11.
The robot packages come from [`gokulkchenchani/youbot_nav2_ros2`](https://github.com/gokulkchenchani/youbot_nav2_ros2)
@ `53d1ca9` with six patches in `patches/`:

* `01-laser-frame.diff`: the front scan had `frame_id` `base_footprint`, so it was placed 0.30 m too far back
* `02-wheel-friction.diff`: wheel friction made the robot move only ~25 % of the commanded distance
* `03-package-deps.diff`: drop the unused `ros2_control` dependency so the packages build
* `04-rear-lidar.diff`: add the rear lidar (`/rear_scan`)
* `05-hokuyo-parameters.diff`: set both lidars to the Hokuyo URG-04LX-UG01 values (683 rays, ±119.9°)
* `06-arena-world.diff`: add our test arena `nav_a_arena.world`, see [gazebo-sim.md](../docs/gazebo-sim.md)

## Quick start

Needs Docker Engine with Compose v2 (`docker compose`).

```bash
cd docker
docker compose build
docker compose up -d sim
docker exec -it nav-a-sim-headless scripts/setup_sim.sh    # once: Repo B + patches/ -> sim/
docker exec -it nav-a-sim-headless bash -ic "colcon build --symlink-install --base-paths sim"
docker exec -it nav-a-sim-headless bash -ic "ros2 launch youbot_gazebo start_world.launch.py gui:=false"
docker exec -it nav-a-sim-headless bash -ic "ros2 launch youbot_gazebo spawn_youbot_ros2.launch.xml"   # second terminal
```

With windows: `xhost +SI:localuser:root` on the host, `docker compose --profile gui up -d gui`,
then the same commands in `nav-a-sim-gui` (without `gui:=false`).

The container runs as root. To get ownership of `build/`, `install/`, `log/` back:
`docker exec nav-a-sim-headless chown -R --reference=/nav-a-sim /nav-a-sim`.
