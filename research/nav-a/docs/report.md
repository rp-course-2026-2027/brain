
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

- Configured Cartographer to localize the robot on the saved map without manually specifying its initial position.
- Tested localization from different initial positions and verified that the robot maintains its correct position on the map while moving using teleoperation.


## Demo

![Cartographer localization demo](nav_a_localization_demo.gif)

## How to run

See [Run instructions](run.md).


## Localization fixes

- Fixed the wrong heading while turning (`use_pose_extrapolator = false`).
- Fixed the wrong position by joining both LiDARs into one scan (`num_accumulated_range_data = 2`).

| Worst error in Gazebo, once localized | Before (1 run) | After (5 runs) |
|---|---|---|
| Heading | 9.0° | 0.5° |
| Position | 27 cm | 4 cm |

Known issue: localization can still start in a wrong place.