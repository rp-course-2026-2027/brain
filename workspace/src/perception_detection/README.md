# perception_detection

Batch object detection for the perception pipeline (L1A): cubes and general objects.
Issue: #18 (sub-issue #49). First-run results: [`research/per-c/detection`](../../../research/per-c/detection).

## Interface

| Name | Type | Direction |
|---|---|---|
| `~/image` | `sensor_msgs/Image` (`rgb8`, `bgr8`, `rgba8`, `bgra8`) | in |
| `~/detections` | `vision_msgs/Detection2DArray` (pixel boxes, `class_id` = label) | out |

Parameters (`config/detection.yaml`):

| Parameter | Default | Meaning |
|---|---|---|
| `backend` | `yolo_world` | `yolo` (closed set, COCO or fine-tuned weights) or `yolo_world` (open vocabulary) |
| `model` | `yolov8s-worldv2.pt` | Ultralytics weights file; downloaded on first use |
| `classes` | cube, toy block, ... | `yolo_world`: text prompts. `yolo`: output filter (empty = all) |
| `confidence` | `0.25` | Minimum score |
| `device` | `cpu` | `cpu`, `cuda:0`, ... |
| `image_size` | `640` | Inference size |

## Run

```bash
# Docker (from repo root)
docker compose -f docker/compose.yaml up --build perception
# Override camera topic / robot
ROBOT_ID=robot1 IMAGE_TOPIC=camera1/color/image_raw docker compose -f docker/compose.yaml up perception

# Without Docker, after colcon build
ros2 launch perception_detection detection.launch.py robot_id:=robot1 image_topic:=camera1/color/image_raw
ros2 topic echo /robot1/perception_detection/detections
```

## Model comparison (first run)

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install ultralytics
python scripts/first_run.py --images path/to/images --out results
```

Writes annotated images per model and `results/results.md`.

## Tests

```bash
PYTHONPATH=. python -m pytest tests
ruff check . && ruff format --check .
```
