
# NAV-A: Cartographer 2D SLAM

## LiDAR configuration and filtering

- Integrated the rear LiDAR and Cartographer 2D configuration from NAV-C.
- Updated both simulated LiDARs according to the Hokuyo URG-04LX-UG01 specifications (683 measurements, 239.77° field of view, 0.35156° angular resolution, 10 Hz).
- Calculated the wheel occlusion angles analytically (±97.73°) and verified them experimentally in Gazebo.
- Implemented angular filtering using `laser_filters` with limits of ±97° and connected both filtered scans to Cartographer.

## Mapping

- Manually drove the robot around the arena and recorded about 12 minutes of sensor data using rosbag.
- Built and saved the arena map in three formats: `.pbstream`, `.pgm`, and `.yaml`.
- Verified loop closure.
- Rebuilt the map using the recorded rosbag and compared it with the original map obtained during live mapping.

### Map comparison results

- Occupied-space IoU: 48.56%
- Free-space IoU: 97.68%
- Known-area IoU: 93.93%

## Pure localization

- Configured Cartographer to localize the robot on the saved map from a given start position (default: the spawn point).
- Tested localization from different initial positions and verified that the robot maintains its correct position on the map while moving using teleoperation.


## Demo

![Cartographer mapping demo](nav_a_mapping_demo.gif)

## How to run

See [Run instructions](run.md).


## Localization fixes

- Fixed the wrong heading while turning (`use_pose_extrapolator = false`).
- Fixed the wrong position by joining both LiDARs into one scan (`num_accumulated_range_data = 2`).

| Worst error in Gazebo, once localized | Before (1 run) | After (5 runs) |
|---|---|---|
| Heading | 9.0° | 0.5° |
| Position | 27 cm | 4 cm |

- Fixed the wrong start place. Many places look almost the same, so the search in the whole map sometimes picked a wrong one. Now the launch file gives Cartographer the start position (`start_x`, `start_y`, `start_yaw`), and the whole-map search is off (`global_constraint_search_after_n_seconds = 1e6`).

| Start test in Gazebo | Correct starts | Worst position error |
|---|---|---|
| Default world, spawn point, 8 headings | 8 of 8 | 5.5 cm |
| Arena, 3 places with 3 headings each | 9 of 9 | 6.1 cm |
| Arena, given position 0.5 m and 15° wrong | 3 of 3 | 3.8 cm |

Limit: the start position must be roughly right. We tested errors up to 0.5 m and 15°.

## Map of our arena

`maps/nav_a_arena` was built from the rosbag in the [README](../README.md). The distance from the occupied map cells to the real walls (`sim/scripts/compare_map.py`) is 2.4 cm (median) and 7.4 cm (worst).

Known issue: the map does not show all sides of the pillar, boxes and bins, although the LiDARs saw them. The cause is not known yet.

## Evaluation

All tests were done in the Gazebo arena, one run each. The odometry in Gazebo is perfect, so `sim/scripts/noisy_odom.py` adds wheel slip: distances are 3 % too long (sideways 10 %), turns 3 % too large, plus random noise. **This slip is a guess, it was not measured on the real robot.**

| Test | Odometry alone, worst | With Cartographer, mean | With Cartographer, worst |
|---|---|---|---|
| Mapping with slip, 43.5 m | 1.22 m, 29.7° | 3.6 cm | 5.5 cm, 0.3° |
| Localization with slip, 24.5 m | 0.55 m, 20.3° | 3.4 cm | 5.2 cm, 0.4° |

| Other results | |
|---|---|
| Wall error of the map, perfect odometry | median 2.4 cm, worst 7.4 cm |
| Wall error of the map, with slip | median 2.3 cm, worst 7.3 cm |
| Loop closure | on the second lap, 398 scan matches with submaps of the first lap |
| CPU load while driving (Intel i5-10300H) | `cartographer_node` up to 26 % and `cartographer_occupancy_grid_node` about 1 % of one core |

### Map check with AMCL

The saved map also works with Nav2 `map_server` and AMCL (`sim/amcl_test/`). Both drove the same route with perfect odometry:

| | Position error, mean | Position error, worst | Heading error, worst |
|---|---|---|---|
| Cartographer (both LiDARs) | 3.3 cm | 5.2 cm | 0.5° |
| AMCL (front LiDAR) | 2.7 cm | 6.4 cm | 1.5° |

We recommend Cartographer as the default, because it uses both LiDARs and its start was tested 20 times. AMCL is a good alternative. Never run both, because both publish `map -> odom`.
