"""Build tomato skins and shapes from real labelled photos.

    python make_skins.py <labelled_dir> [<labelled_dir> ...] --out skins

Each labelled dir holds image.png, instances.png, annotations.json (hand-label format).
Only fully visible tomatoes (class 0) are used. For each one:
  * specular highlights are found (bright, low-saturation) and painted over,
  * the lighting falloff (bright centre, dark rim) is flattened, leaving skin colour,
  * the top view is unwrapped to an equirectangular texture (u = longitude, v = latitude),
    with the bottom half mirrored across the equator,
  * the outline gives a radial shape profile r(angle) (oval, ribs).
Writes skins/skin_XX.png and skins/skins.json (profiles), used by gen_scene.py --skins.
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

TEX_W, TEX_H = 1024, 512
N_PROFILE = 72


def crops(folder):
    a = json.loads((folder / "annotations.json").read_text())
    img = np.array(Image.open(folder / "image.png").convert("RGB"))
    inst = np.array(Image.open(folder / "instances.png"))
    for o in a["objects"]:
        if o["class_id"] != 0:
            continue
        m = inst == o["instance_id"]
        x0, y0, x1, y1 = o["bbox_xyxy"]
        pad = 4
        x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
        x1, y1 = min(img.shape[1], x1 + pad), min(img.shape[0], y1 + pad)
        yield img[y0:y1, x0:x1].copy(), m[y0:y1, x0:x1].copy()


def clean(rgb, mask):
    """Remove highlights and shading; returns (albedo-like RGB, centre, radial profile)."""
    m8 = mask.astype(np.uint8)
    m8 = cv2.erode(m8, np.ones((3, 3), np.uint8))
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    v, s = hsv[..., 2].astype(float), hsv[..., 1].astype(float)
    spec = ((v > 200) & (s < 140)) | ((v > 170) & (s < 90))
    spec = cv2.dilate(
        (spec & (m8 > 0)).astype(np.uint8), np.ones((7, 7), np.uint8), iterations=2
    )
    # the photo's own stem scars (yellowish, greenish, pale) go too: the generator draws a varied scar at the pole
    h = hsv[..., 0].astype(float)
    scar = ((h > 12) & (h < 150)) | (s < 110)
    scar = cv2.morphologyEx(
        (scar & (m8 > 0)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)
    )
    scar = cv2.dilate(scar, np.ones((5, 5), np.uint8), iterations=2)
    out = cv2.inpaint(rgb, np.maximum(spec, scar), 9, cv2.INPAINT_TELEA)
    # radial geometry
    ys, xs = np.nonzero(m8)
    cy, cx = ys.mean(), xs.mean()
    cs, _ = cv2.findContours(m8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea).reshape(-1, 2).astype(float)
    ang = np.arctan2(c[:, 1] - cy, c[:, 0] - cx)
    rad = np.hypot(c[:, 1] - cy, c[:, 0] - cx)
    bins = np.linspace(-np.pi, np.pi, N_PROFILE + 1)
    prof = np.array(
        [
            rad[(ang >= bins[i]) & (ang < bins[i + 1])].max(initial=0)
            for i in range(N_PROFILE)
        ]
    )
    prof[prof == 0] = np.median(prof[prof > 0])
    # flatten lighting in Lab: L minus a smooth (large-blur) version, keep chroma
    lab = cv2.cvtColor(out, cv2.COLOR_RGB2LAB).astype(float)
    L = lab[..., 0]
    w = m8.astype(float)
    sig = 0.10 * prof.mean()
    blur = cv2.GaussianBlur(L * w, (0, 0), sig) / np.maximum(
        cv2.GaussianBlur(w, (0, 0), sig), 1e-3
    )
    target = np.median(L[m8 > 0])
    lab[..., 0] = np.clip(
        0.6 * (L - blur) + target, 0, 255
    )  # shading bands out, fine skin texture kept
    out = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2RGB)
    return out, (cx, cy), prof


def hemisphere(rgb, centre, prof, flip):
    """Sample the top-view disc onto half an equirect texture (TEX_H/2 rows)."""
    cx, cy = centre
    h = TEX_H // 2
    v = (np.arange(h) + 0.5) / h * (np.pi / 2)  # 0 at pole .. pi/2 at equator
    u = (np.arange(TEX_W) + 0.5) / TEX_W * 2 * np.pi - np.pi
    th, ph = np.meshgrid(v, u, indexing="ij")
    if flip:
        ph = -ph
    k = ((ph + np.pi) / (2 * np.pi) * N_PROFILE).astype(int) % N_PROFILE
    rr = 0.75 * np.sin(th) * prof[k]  # stay off the dark/blurry rim
    mx = (cx + rr * np.cos(ph)).astype(np.float32)
    my = (cy + rr * np.sin(ph)).astype(np.float32)
    return cv2.remap(rgb, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def match_colour(src, ref):
    """Give `src` the mean/std of `ref` per Lab channel (hides the seam between two tomatoes)."""
    a = cv2.cvtColor(src, cv2.COLOR_RGB2LAB).astype(float)
    b = cv2.cvtColor(ref, cv2.COLOR_RGB2LAB).astype(float)
    for c in range(3):
        a[..., c] = (a[..., c] - a[..., c].mean()) / (a[..., c].std() + 1e-6) * b[
            ..., c
        ].std() + b[..., c].mean()
    return cv2.cvtColor(np.clip(a, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--out", default="skins")
    ap.add_argument("--count", type=int, default=24)
    ap.add_argument(
        "--lab-shift",
        default="0,0,0",
        help="colour calibration dL,da,db (OpenCV Lab units)",
    )
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cleaned = []
    for d in args.dirs:
        for rgb, m in crops(Path(d)):
            cleaned.append(clean(rgb, m))
    shift = np.array([float(v) for v in args.lab_shift.split(",")])
    mean_ab = np.mean(
        [
            cv2.cvtColor(hemisphere(*c, flip=False), cv2.COLOR_RGB2LAB)
            .reshape(-1, 3)[:, 1:]
            .astype(float)
            .mean(0)
            for c in cleaned
        ],
        axis=0,
    )
    rng = np.random.default_rng(0)
    order = rng.permutation(len(cleaned))
    meta = []
    n = min(args.count, len(cleaned))
    for i in range(n):
        top = cleaned[order[i]]
        a = hemisphere(*top, flip=False)
        # bottom half = the same tomato mirrored at the equator: the equator rows are the same pixels, no seam
        tex = np.concatenate([a, a[::-1]], axis=0)
        # colour spread: pull this skin's mean chroma 85% toward the mean of all real tomatoes (no magenta/orange outliers)
        lab = cv2.cvtColor(tex, cv2.COLOR_RGB2LAB).astype(float)
        lab[..., 1:] -= 0.85 * (lab[..., 1:].reshape(-1, 2).mean(0) - mean_ab)
        tex = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
        if shift.any():
            lab = cv2.cvtColor(tex, cv2.COLOR_RGB2LAB).astype(float) + shift
            tex = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
        Image.fromarray(tex).save(out / f"skin_{i:02d}.png")
        prof = top[2] / top[2].mean()
        meta.append(
            {"file": f"skin_{i:02d}.png", "profile": [round(float(p), 4) for p in prof]}
        )
    (out / "skins.json").write_text(
        json.dumps(
            {"tex_layout": "equirect, row 0 = top pole (stem end)", "skins": meta},
            indent=1,
        )
    )
    # contact sheet
    sheet = np.concatenate(
        [
            np.concatenate(
                [
                    np.array(
                        Image.open(out / meta[r * 4 + c]["file"]).resize((256, 128))
                    )
                    for c in range(4)
                ],
                axis=1,
            )
            for r in range(min(6, n // 4))
        ],
        axis=0,
    )
    Image.fromarray(sheet).save(out / "sheet.jpg", quality=90)
    print(f"{n} skins from {len(cleaned)} fully visible tomatoes -> {out}")


if __name__ == "__main__":
    main()
