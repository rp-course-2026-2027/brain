"""Turn gen_scene.py output into training labels (same layout as the hand-labelled data).

    python export_labels.py renders [--hidden-tol 0.01] [--crate-hides] [--no-camera-sim]

Per frame folder it writes:
    image.png         render after camera simulation (blur, sensor noise, JPEG round trip)
    instances.png     16-bit instance mask, 0 = background, 1..K = visible tomatoes
    bboxes.txt        YOLO detection: class cx cy w h (normalised)
    yolo_seg.txt      YOLO segmentation: class x1 y1 x2 y2 ... (normalised)
    annotations.json  COCO-style polygons and visibility estimates for every tomato
    preview.jpg       class 0 green, class 1 yellow (for a quick look)

Class rule (from the task): 0 = whole tomato visible, nothing in front of it;
1 = partly hidden. "Hidden" = share of the tomato's full silhouette covered by other
tomatoes (and by the crate walls/rim with --crate-hides, the default).
"""

import argparse
import io
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

CLASS_NAMES = {"0": "верхний (не перекрыт)", "1": "частично скрытый"}
TOP_LAYER_CLASSES = {"0": "top layer", "1": "below top layer"}


def camera_sim(img, rng):
    """Approximate a cheap RGB camera: slight defocus, noise stronger in shadows, cool cast, JPEG."""
    x = img.astype(np.float32) / 255.0
    sigma = rng.uniform(0.5, 1.1)
    x = cv2.GaussianBlur(x, (0, 0), sigma)
    lum = x.mean(axis=2, keepdims=True)
    shot = rng.uniform(0.015, 0.03) * np.sqrt(np.clip(lum, 0, 1))
    read = rng.uniform(0.006, 0.012)
    x = x + rng.normal(0, 1, x.shape).astype(np.float32) * (shot + read)
    # chroma noise in low resolution blobs, like a phone/USB camera
    h, w = x.shape[:2]
    chroma = rng.normal(
        0, rng.uniform(0.004, 0.01), (h // 4 + 1, w // 4 + 1, 3)
    ).astype(np.float32)
    x = x + cv2.resize(chroma, (w, h), interpolation=cv2.INTER_LINEAR)
    gain = np.array(
        [rng.uniform(0.94, 1.0), rng.uniform(0.98, 1.02), rng.uniform(1.0, 1.08)],
        np.float32,
    )
    # lens vignetting
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
    x = x * (1 - rng.uniform(0.15, 0.3) * r2 / 2)[..., None]
    x = np.clip(x * gain, 0, 1)
    out = (x * 255 + 0.5).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(out).save(buf, "JPEG", quality=int(rng.integers(80, 94)))
    return np.array(Image.open(buf).convert("RGB"))


def polygons(mask):
    cs, _ = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
    )
    polys = []
    for c in sorted(cs, key=cv2.contourArea, reverse=True):
        if cv2.contourArea(c) < 20:
            continue
        c = cv2.approxPolyDP(c, 0.8, True).reshape(-1, 2).astype(float)
        if len(c) >= 3:
            polys.append(c)
    return polys


def export_frame(d, args):
    meta = json.loads((d / "meta.json").read_text())
    top_layer = args.class_rule == "top-layer"
    if top_layer and (
        not meta.get("top_layer_pass")
        or any("top_layer" not in t for t in meta["tomatoes"].values())
    ):
        raise SystemExit(
            f"{d.name}: regenerate with --top-layer-pass to export top-layer labels"
        )
    ids = np.load(d / "ids.npy")
    expected_shape = (meta["height"], meta["width"])
    if ids.shape != expected_shape:
        raise SystemExit(
            f"{d.name}: ids.npy has shape {ids.shape}, expected {expected_shape}"
        )
    H, W = ids.shape
    rng = np.random.default_rng(meta["seed"])
    with Image.open(d / "render.png") as source:
        if source.size != (W, H):
            raise SystemExit(
                f"{d.name}: render.png has size {source.size}, expected {(W, H)}"
            )
        render = np.array(source.convert("RGB"))
    image = render if args.no_camera_sim else camera_sim(render, rng)
    Image.fromarray(image).save(d / "image.png")

    objs, inst = [], np.zeros((H, W), np.uint16)
    # stable order: top of the image first (like a person scanning the crate)
    items = sorted(
        meta["tomatoes"].items(),
        key=lambda kv: np.mean([p[1] for p in kv[1]["amodal_polygon"]]),
    )
    for key, t in items:
        mask = ids == int(key)
        area = int(mask.sum())
        if area < args.min_area:
            continue
        hidden = t["hidden_by_tomatoes_frac"] + (
            t["hidden_by_crate_frac"] if args.crate_hides else 0.0
        )
        cls = 0 if hidden <= args.hidden_tol else 1
        if top_layer:
            top = t["top_layer"]
            hidden_above = top["hidden_by_objects_frac"]
            if args.crate_hides:
                hidden_above += top["hidden_by_crate_frac"]
            cls = 0 if top["visible_area_px"] and hidden_above <= args.hidden_tol else 1
        polys = polygons(mask)
        if not polys:
            continue
        ys, xs = np.nonzero(mask)
        k = len(objs) + 1
        inst[mask] = k
        objs.append(
            {
                "instance_id": k,
                "class_id": cls,
                "bbox_xyxy": [
                    int(xs.min()),
                    int(ys.min()),
                    int(xs.max()) + 1,
                    int(ys.max()) + 1,
                ],
                "area_pixels": area,
                "segmentation": [
                    [round(float(v), 2) for v in p.reshape(-1)] for p in polys
                ],
                "mask_source": "render",
                "class_source": "overhead_occlusion"
                if top_layer
                else "render_visibility",
                "visible_fraction_of_full_silhouette": round(
                    1 - t["hidden_by_tomatoes_frac"] - t["hidden_by_crate_frac"], 4
                ),
                "hidden_by_tomatoes_frac": t["hidden_by_tomatoes_frac"],
                "hidden_by_crate_frac": t["hidden_by_crate_frac"],
                "tomatoes_resting_on_it": len(t.get("tomatoes_resting_on_it", [])),
                "amodal_polygon": [v for p in t["amodal_polygon"] for v in p],
                "location_m": t["location_m"],
                "rotation_quat": t["rotation_quat"],
                "scene_object": t["name"],
            }
        )
        if top_layer:
            objs[-1]["top_layer"] = top
    Image.fromarray(inst).save(d / "instances.png")

    with open(d / "bboxes.txt", "w") as f:
        for o in objs:
            x0, y0, x1, y1 = o["bbox_xyxy"]
            f.write(
                f"{o['class_id']} {(x0 + x1) / 2 / W:.8f} {(y0 + y1) / 2 / H:.8f} {(x1 - x0) / W:.8f} {(y1 - y0) / H:.8f}\n"
            )
    with open(d / "yolo_seg.txt", "w") as f:
        for o in objs:
            p = np.array(o["segmentation"][0]).reshape(-1, 2) / [W, H]
            f.write(
                str(o["class_id"])
                + " "
                + " ".join(f"{v:.6f}" for v in p.reshape(-1))
                + "\n"
            )
    ann = {
        "source_image": "image.png",
        "produce": meta.get("produce", "tomato"),
        "width": W,
        "height": H,
        "tool": f"crate_synth ({meta.get('backend', 'Blender/Cycles render')})",
        "class_ids": [0, 1],
        "class_names": TOP_LAYER_CLASSES if top_layer else CLASS_NAMES,
        "background_id": 0,
        "overlap_policy": "no overlaps: every pixel belongs to exactly one rendered object",
        "bbox_format": "xyxy pixels; x2 and y2 exclusive",
        "segmentation_format": "COCO polygon lists in original-image pixel coordinates",
        "review_status": "synthetic",
        "class_rule": {
            "mode": args.class_rule,
            "hidden_tol": args.hidden_tol,
            "crate_counts_as_hiding": args.crate_hides,
        },
        "camera": meta["camera"],
        "crate_outer_size_m": meta["crate_outer_size_m"],
        "tomatoes_in_crate_total": meta["tomatoes_in_crate"],
        "objects": objs,
    }
    (d / "annotations.json").write_text(json.dumps(ann, ensure_ascii=False, indent=1))

    prev = image.copy()
    # class 1 first, class 0 on top: otherwise a neighbour's yellow line covers parts of the green one
    for o in sorted(objs, key=lambda o: -o["class_id"]):
        col = (0, 255, 0) if o["class_id"] == 0 else (255, 230, 0)
        for p in o["segmentation"]:
            cv2.polylines(
                prev,
                [np.array(p).reshape(-1, 2).astype(np.int32)],
                True,
                col,
                3,
                cv2.LINE_AA,
            )
    Image.fromarray(prev).save(d / "preview.jpg", quality=88)
    n0 = sum(o["class_id"] == 0 for o in objs)
    print(f"{d.name}: {len(objs)} labelled ({n0} class 0, {len(objs) - n0} class 1)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument(
        "--class-rule",
        choices=("camera-visibility", "top-layer"),
        default="camera-visibility",
    )
    ap.add_argument(
        "--hidden-tol", type=float, default=0.01, help="max hidden share for class 0"
    )
    ap.add_argument(
        "--crate-hides",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="crate walls/rim in front of a tomato make it class 1 (default: yes)",
    )
    ap.add_argument(
        "--min-area",
        type=int,
        default=150,
        help="skip slivers smaller than this many pixels",
    )
    ap.add_argument("--no-camera-sim", action="store_true")
    args = ap.parse_args()
    for d in sorted(Path(args.folder).iterdir()):
        if (d / "meta.json").exists():
            export_frame(d, args)


if __name__ == "__main__":
    main()
