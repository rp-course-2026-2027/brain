# perception_calibration

Camera intrinsics calibration for the perception pipeline (L0/L1A). Issue: #17, sub-ticket 1.
The package wraps the standard tools, so every camera is calibrated the same way:

```text
calibrate:  camera -> ROS 2 driver -> image_raw -> cameracalibrator -> COMMIT / SAVE -> camera_info YAML
use:        camera -> ROS 2 driver (loads the YAML) -> image_raw + camera_info -> image_proc -> image_rect
```

- Driver: `v4l2_camera` for a webcam, `synthetic_camera` (this package) without hardware, or any other driver
  that publishes `image_raw`, such as `realsense2_camera`.
- Calibration: `cameracalibrator` and `cameracheck` from
  [`camera_calibration`](https://github.com/ros-perception/image_pipeline/tree/lyrical/camera_calibration).
- Result: a standard `camera_info` YAML file, loaded by the driver through `camera_info_url`.

![The calibration window: collecting board views (left), calibrated (right)](doc/calibration_window.png)

## Interface

Topics and services under `/<robot_id>/<camera>/` (defaults `robot1`, `camera1`):

| Name | Type | From |
|---|---|---|
| `image_raw` | `sensor_msgs/Image` | driver |
| `camera_info` | `sensor_msgs/CameraInfo` | driver, from `camera_info_url` |
| `set_camera_info` | `sensor_msgs/srv/SetCameraInfo` | driver; saves a new calibration to `camera_info_url` |
| `image_rect` | `sensor_msgs/Image` | `image_proc` `rectify_node` |

Launch arguments (both launch files):

| Argument | Default | Meaning |
|---|---|---|
| `robot_id` | `robot1` | robot namespace |
| `camera` | `camera1` | camera namespace and calibration file name |
| `driver` | `v4l2_camera` | `v4l2_camera`, `synthetic` or `none` (driver started elsewhere) |
| `image` | `image_raw` | raw image topic in the camera namespace |
| `size` | `8x6` | board inner corners, cols x rows |
| `square` | `0.025` | board square side, metres |
| `camera_info_url` | see below | `calibrate.launch.py`: where COMMIT saves; `camera.launch.py`: what the driver loads |

## Calibrate a camera

1. Get a board. `ros2 run perception_calibration make_board --out board.png` writes an 8x6 board.
   Print it or show it full screen, then measure one square in metres.
2. Start the driver and the calibration window (needs a desktop):

   ```bash
   ros2 launch perception_calibration calibrate.launch.py camera:=webcam square:=0.025
   ```

3. Move the board: left/right, up/down, near/far, tilted. When CALIBRATE lights up, press it, wait for
   the result, then press COMMIT. The driver saves the result to `~/.ros/camera_info/webcam.yaml`.
   SAVE also keeps the views and `ost.yaml` in `/tmp/calibrationdata.tar.gz`.
4. Keep the result: copy it to `config/camera_info/webcam.yaml` in this package and rebuild.
5. Check it. cameracheck logs the linearity and reprojection RMS error of every board view; good values
   are below about 0.5 px:

   ```bash
   ros2 launch perception_calibration camera.launch.py camera:=webcam check:=true
   ```

6. Compare two calibrations, e.g. two runs, or a new one against a reference:

   ```bash
   ros2 run perception_calibration compare_calibration reference.yaml candidate.yaml --tolerance 0.01
   ```

## Without hardware

`synthetic_camera` renders board views of a known camera (`config/synthetic_truth.yaml`) on the same
interface as `v4l2_camera`, so the whole procedure runs without a camera:

```bash
ros2 launch perception_calibration calibrate.launch.py driver:=synthetic camera:=synthetic
# press CALIBRATE, then COMMIT: saves ~/.ros/camera_info/synthetic.yaml
ros2 run perception_calibration compare_calibration \
  "$(ros2 pkg prefix perception_calibration)/share/perception_calibration/config/synthetic_truth.yaml" \
  ~/.ros/camera_info/synthetic.yaml
# use and check the stored result, config/camera_info/synthetic.yaml
ros2 launch perception_calibration camera.launch.py driver:=synthetic camera:=synthetic check:=true
```

## Notes

- `cameracalibrator` and `cameracheck` run through `upstream_fixes.py`: the Lyrical binary of
  `camera_calibration` (7.1.7) crashes on Python 3.14 and NumPy 2.3. The bugs are fixed upstream but not
  released yet; delete the module when a newer binary ships.
- Drivers without the `set_camera_info` service (e.g. `realsense2_camera`): use SAVE, not COMMIT, and take
  `ost.yaml` from `/tmp/calibrationdata.tar.gz`. In 7.1.7 COMMIT waits forever for a missing service.
- `usb_cam` has no Lyrical binary yet, so the webcam driver is `v4l2_camera`.

## Tests

```bash
PYTHONPATH=. python3 -m pytest tests
ruff check . && ruff format --check .
```

Two tests need `camera_calibration` (a sourced ROS workspace) and are skipped without it. In the
`brain` dev image use `/usr/bin/python3`: the `python3` on `PATH` is the uv/ruff tool environment.
