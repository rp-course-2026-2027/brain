"""Estimate a colour and shape profile from isolated Fruits-360 photos."""

import argparse
import io
import json
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image

CLASSES = {
    "lemon": "Lemon 1",
    "cucumber": "Cucumber 1",
    "pear": "Pear 1",
    "eggplant": "Eggplant 1",
    "apple": "Apple Red 1",
    "pepper": "Pepper Red 1",
}


def measure(data):
    with Image.open(io.BytesIO(data)) as image:
        rgb = np.asarray(image.convert("RGB"))
    foreground = rgb.min(axis=2) < 225
    _, labels, stats, _ = cv2.connectedComponentsWithStats(foreground.astype(np.uint8))
    if len(stats) < 2:
        return None
    mask = labels == (1 + stats[1:, cv2.CC_STAT_AREA].argmax())
    if mask.sum() < 100:
        return None
    axes = np.linalg.eigvalsh(np.cov(np.nonzero(mask)))
    if axes[0] <= 0:
        return None
    interior = cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    if not interior.any():
        return None
    widths = mask.sum(axis=1)
    rows = np.flatnonzero(widths > widths.max() * 0.21)
    height = rows[-1] - rows[0] + 1
    outline = None
    if height >= 0.9 * widths.max():
        sample = np.linspace(rows[0], rows[-1], 11)[1:-1]
        outline = np.interp(sample, np.arange(len(widths)), widths) / widths.max()
    return np.sqrt(axes[1] / axes[0]), np.median(rgb[interior], axis=0), outline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("produce", choices=CLASSES)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    prefix = f"fruits-360/Training/{CLASSES[args.produce]}/"
    with ZipFile(args.archive) as archive:
        names = sorted(
            n
            for n in archive.namelist()
            if n.startswith(prefix) and n.lower().endswith(".jpg")
        )
        results = [
            m for name in names if (m := measure(archive.read(name))) is not None
        ]
    if not results:
        parser.error(f"no usable photos in {prefix}")
    ratios, colours, outlines = zip(*results)
    profile = {
        "produce": args.produce,
        "aspect_ratio": round(float(np.median(ratios)), 3),
        "colour_srgb": np.rint(np.median(colours, axis=0)).astype(int).tolist(),
        "photo_count": len(results),
        "source": prefix.rstrip("/"),
    }
    upright = [o for o in outlines if o is not None]
    if upright:
        profile["width_profile"] = np.median(upright, axis=0).round(4).tolist()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
