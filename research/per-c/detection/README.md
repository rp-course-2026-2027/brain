# PER-C: first model run for detection

Task: #49 (parent #18 PER Detection).

Tried two kinds of detector on CPU, both through Ultralytics:

1. **YOLO11 (n and s), pretrained on COCO.** A fixed set of 80 classes.
2. **YOLO-World v2 (s).** Open vocabulary: you set the classes with text prompts and no training is needed.

| Model | ms / image (CPU) | FPS | Finds cubes? | Finds general objects? |
|---|---|---|---|---|
| yolo11n (COCO) | ~70–80 | ~12–14 | ❌ no "cube" class | ✅ |
| yolo11s (COCO) | ~170–190 | ~5–6 | ❌ | ✅ |
| yolov8s-worldv2 | ~245–275 | ~4 | ⚠️ partly, with the prompt "toy block" | ✅ |

Test set: 2 COCO sample photos and 2 synthetic cube renders (not real camera images yet). Annotated images are in the model folders next to this file; the full per-image list is in [`results.md`](results.md).

**Findings**
- COCO YOLO can't detect cubes, because they aren't one of its classes.
- With YOLO-World, the prompt wording matters: "cube" found nothing, while "toy block" found 2 of 3 visible cubes per image (scores 0.25–0.46).
- On general objects (person, bus), all models give similar results.

**Proposal / next steps**
1. Record real D435 images of the actual cubes and objects on the robot.
2. Fine-tune YOLO11n on about 200 labeled cube images. This should be fast (more than 10 FPS on CPU) and reliable for cubes.
3. Keep YOLO-World as the open-vocabulary fallback for "general objects".
4. Measure on the real Intel NUC.

## Reproduce

```bash
cd workspace/src/perception_detection
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install ultralytics
python scripts/first_run.py --images path/to/images --out ../../../research/per-c/detection
```

The code is in [`workspace/src/perception_detection`](../../../workspace/src/perception_detection).
