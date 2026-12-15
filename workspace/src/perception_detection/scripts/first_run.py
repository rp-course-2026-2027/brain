"""Run several detector configurations on a folder of images and compare them.

Example:
    python scripts/first_run.py --images samples/ --out results/
Writes annotated images per configuration and results/results.md with a summary table.
"""

import argparse
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from perception_detection.detector import create_detector

PROMPTS = ["cube", "toy block", "bottle", "cup", "box", "ball", "person", "bus"]

CONFIGS = {
    "yolo11n-coco": {"backend": "yolo", "model": "yolo11n.pt"},
    "yolo11s-coco": {"backend": "yolo", "model": "yolo11s.pt"},
    "yolov8s-world": {"backend": "yolo_world", "model": "yolov8s-worldv2.pt", "classes": PROMPTS},
}

COLORS = [(56, 56, 255), (151, 157, 255), (31, 112, 255), (29, 178, 255), (49, 210, 207), (10, 249, 72)]


def draw(image, detections):
    out = image.copy()
    for index, d in enumerate(detections):
        color = COLORS[index % len(COLORS)]
        p1, p2 = (int(d.x_min), int(d.y_min)), (int(d.x_max), int(d.y_max))
        cv2.rectangle(out, p1, p2, color, 2)
        text = f"{d.label} {d.score:.2f}"
        (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(out, (p1[0], p1[1] - h - 6), (p1[0] + w + 4, p1[1]), color, -1)
        cv2.putText(out, text, (p1[0] + 2, p1[1] - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--configs", nargs="*", default=list(CONFIGS))
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()

    images = sorted(p for p in args.images.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not images:
        sys.exit(f"no images in {args.images}")
    loaded = {p.name: cv2.imread(str(p)) for p in images}

    rows, per_image = [], {}
    for name in args.configs:
        detector = create_detector(device=args.device, **CONFIGS[name])
        detector.detect(next(iter(loaded.values())))
        timings, total = [], 0
        (args.out / name).mkdir(parents=True, exist_ok=True)
        for file_name, image in loaded.items():
            for _ in range(args.repeats):
                started = time.perf_counter()
                detections = detector.detect(image)
                timings.append((time.perf_counter() - started) * 1000.0)
            total += len(detections)
            per_image[(name, file_name)] = detections
            cv2.imwrite(str(args.out / name / file_name), draw(image, detections))
        mean_ms = sum(timings) / len(timings)
        rows.append((name, mean_ms, 1000.0 / mean_ms, total))
        print(f"{name}: {mean_ms:.1f} ms/image ({1000.0 / mean_ms:.1f} FPS), {total} detections")

    lines = [
        "# First detection run",
        "",
        f"Device: `{args.device}`, images: {len(images)}, repeats per image: {args.repeats}",
        "",
        "| Config | ms / image | FPS | Detections |",
        "|---|---|---|---|",
        *[f"| {n} | {ms:.1f} | {fps:.1f} | {t} |" for n, ms, fps, t in rows],
        "",
        "## Detections per image",
        "",
    ]
    for file_name in loaded:
        lines.append(f"### {file_name}")
        for name in args.configs:
            found = ", ".join(f"{d.label} {d.score:.2f}" for d in per_image[(name, file_name)]) or "none"
            lines.append(f"- **{name}**: {found}")
        lines.append("")
    (args.out / "results.md").write_text("\n".join(lines))
    print(f"wrote {args.out / 'results.md'}")


if __name__ == "__main__":
    main()
