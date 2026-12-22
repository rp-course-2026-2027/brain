# Synthetic crate dataset

Generate RGB images and instance annotations for detecting the top layer of
produce in a crate. Blender settles the objects with rigid-body physics,
renders the training image, and measures vertical occlusion with a separate
orthographic pass.

## Run

Use Blender 5.3 and a Python environment with NumPy, OpenCV, and Pillow.
Run these commands from this directory.

```bash
blender -b --factory-startup --python-exit-code 1 -P gen_scene.py -- --out renders/top-layer --count 10 --top-layer-pass --export-usd
python export_labels.py renders/top-layer --class-rule top-layer --hidden-tol 0.05 --no-crate-hides
```

With those settings, class 0 has at least one pixel exposed from above and
at most 5% overlap by other items. Class 1 fails that rule. The overlap
estimate uses the convex hull of the projected mesh. Training masks and
boxes come from the camera that rendered the RGB image. Gripper clearance
and grasp success require a separate test.

Each frame includes an image, an instance mask, YOLO detection and segmentation
labels, COCO-style polygon annotations in JSON, and a preview. Use `--view top`
for overhead training images. Use `--start-frame` with the original seed and
settings to resume a batch. For a small CPU run, add
`--cpu --width 320 --height 180 --samples 2 --tomatoes 45,45`.

## Optional produce profiles

The default is tomatoes. To create a lemon or cucumber profile from a local
Fruits-360 archive, run:

```bash
python measure_produce.py /path/to/fruits-360_100x100.zip lemon --out profiles/lemon.json
blender -b --factory-startup --python-exit-code 1 -P gen_scene.py -- --out renders/lemon --produce-profile profiles/lemon.json --tomatoes 20,30 --top-layer-pass
```

The generated models use colour and silhouette proportions measured from the
photos. Replace `lemon` with `cucumber` for the other profile. Tomato skins
from existing labelled photos can be prepared with `make_skins.py`.

Fruits-360 photos are by [Mihai Oltean](https://github.com/fruits-360/fruits-360-100x100)
under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## Isaac Sim and references

`--export-usd` exports a static `scene.usdc` with settled poses. The file was
opened with OpenUSD. Running physics in Isaac Sim requires configuring rigid
bodies and colliders there. [Isaac Sim Replicator scene example](https://docs.isaacsim.omniverse.nvidia.com/latest/replicator_tutorials/tutorial_replicator_scene_based_sdg.html)

The [BlenderProc2 paper](https://joss.theoj.org/papers/10.21105/joss.04901)
and [BOP physics example](https://github.com/DLR-RM/BlenderProc/tree/main/examples/datasets/bop_object_physics_positioning)
describe settling objects and rendering annotated cluttered scenes.
