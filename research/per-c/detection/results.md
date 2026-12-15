# First detection run

Device: `cpu`, images: 4, repeats per image: 3

| Config | ms / image | FPS | Detections |
|---|---|---|---|
| yolo11n-coco | 82.1 | 12.2 | 8 |
| yolo11s-coco | 191.0 | 5.2 | 9 |
| yolov8s-world | 274.1 | 3.6 | 11 |

## Detections per image

### bus.jpg
- **yolo11n-coco**: bus 0.94, person 0.89, person 0.88, person 0.86, person 0.62
- **yolo11s-coco**: bus 0.93, person 0.90, person 0.88, person 0.87, person 0.66
- **yolov8s-world**: person 0.92, person 0.91, bus 0.89, person 0.89, person 0.64

### synthetic_cubes_1.png
- **yolo11n-coco**: none
- **yolo11s-coco**: none
- **yolov8s-world**: toy block 0.46, toy block 0.25

### synthetic_cubes_2.png
- **yolo11n-coco**: none
- **yolo11s-coco**: none
- **yolov8s-world**: toy block 0.41, toy block 0.36

### zidane.jpg
- **yolo11n-coco**: person 0.84, person 0.78, tie 0.45
- **yolo11s-coco**: person 0.92, person 0.84, tie 0.79, tie 0.30
- **yolov8s-world**: person 0.84, person 0.77
