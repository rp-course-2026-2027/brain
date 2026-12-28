# Synthetic crate dataset

Generate RGB images and instance annotations for detecting the top layer of
produce in a crate. The Isaac Sim backend builds the scene, settles the
objects with PhysX, and captures RGB and instance IDs with Replicator or
an in-process software camera.

## Run in Isaac Sim

Use the [Isaac Sim standalone Python environment](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/install_python.html#default-python-environment).
Run from this directory and set `ISAAC_SIM_DIR` to the installation directory.
The exporter uses the same NumPy, OpenCV, and Pillow dependencies as the
Blender workflow.

```bash
"$ISAAC_SIM_DIR/python.sh" gen_isaac.py --out renders/isaac --renderer software --count 10 --export-usd
```

The software camera uses PhysX for the scene and traces camera rays on the
CPU against the crate and produce proxies. It uses simple lighting and
writes the same file formats as Replicator. Select `--renderer replicator`
on an Isaac Sim and NVIDIA driver combination that supports RTX rendering.

The top-layer label compares the upper surfaces of ellipsoid proxies at
the settled PhysX poses on a grid of vertical rays. Crate walls are excluded
from this calculation. The training mask follows the RGB camera and can
include objects partially hidden from above.
One run writes the images, masks, and labels. Adjust the overlap threshold
with `--hidden-tol` (0.05 by default) and the minimum mask area with `--min-area`.
Use `--view top` for overhead training images or `--start-frame` to resume
a batch. This workflow needs no external simulation assets.

### Baked materials with RTX

Baked tomato assets and RTX capture were verified with Isaac Sim 6.3.
Bake a reusable asset pack once from the detailed Blender tomato meshes.
Add `--skins /path/to/skins` to bake photo-derived skins prepared by
`make_skins.py`; otherwise the existing procedural skin is baked.

```bash
blender -b --factory-startup --python-exit-code 1 -P prepare_isaac_assets.py -- --out profiles/tomato-appearance
"$ISAAC_SIM_DIR/python.sh" gen_isaac.py --out renders/isaac-rtx \
  --renderer replicator --appearance-assets profiles/tomato-appearance \
  --items 60 --width 1280 --height 960 --subframes 32 --export-usd
```

The pack includes mesh normals, UVs, albedo, and roughness. Isaac Sim
settles the meshes with PhysX and renders them with RTX Path Tracing.
The crate uses visible slats and separate collision walls. Two area lights
provide soft directional highlights and shadows. The exported training image
uses the existing camera effects, while `render.png` keeps the original RTX
capture. Blender is used only
to prepare the reusable assets. Keep the pack available when reopening
an exported USD scene.

## Run in Blender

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

The default is tomatoes. The local Fruits-360 archive also supports
`lemon`, `cucumber`, `pear`, `eggplant`, `apple`, and `pepper`
(red bell pepper). Each output directory contains one produce type.

```bash
python measure_produce.py /path/to/fruits-360_100x100.zip lemon --out profiles/lemon.json
blender -b --factory-startup --python-exit-code 1 -P prepare_isaac_assets.py -- --produce-profile profiles/lemon.json --out profiles/lemon-appearance
"$ISAAC_SIM_DIR/python.sh" gen_isaac.py --out renders/lemon --renderer replicator --appearance-assets profiles/lemon-appearance --items 25
```

The profiles use colour and silhouette proportions measured from the photos.
Run `measure_produce.py` again to record median relative widths at nine
heights from upright silhouettes. Rebuild the asset pack to use the fitted
shape. Older profiles use a default outline for each crop. The asset
seed controls shape, pigmentation, bruises and abrasions. Dents and cucumber
bumps are part of the render mesh. Each specimen has a 21% chance of one
light scuff and a 7% chance of one shallow bruise. The remaining specimens
have only natural skin variation. Colour and roughness follow the damage.
RTX uses tangent-space normal maps for pores when available. Older packs
without normal maps still work. For more distinct specimens per crate, increase
`--count` when baking the pack. For a software-camera run, pass
`--renderer software --produce-profile profiles/lemon.json` in place of
the Replicator and appearance arguments. Tomato skins from existing
labelled photos can be prepared with `make_skins.py`.

Add `--items-min 29 --items 44` to sample a different pile size per frame.
The RTX scene also varies the camera, light, crate tint, mesh choice, and
positions at release. Use the same seed and frame index to repeat the
scene settings. The baked variants include crop-specific shapes and
stem colours for apples, pears, peppers, and eggplants.

Fruits-360 photos are by [Mihai Oltean](https://github.com/fruits-360/fruits-360-100x100)
under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## USD and references

Both generators can export `scene.usdc` with settled poses. The Isaac Sim
scene also contains the physics setup. [Isaac Sim Replicator scene example](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/replicator_tutorials/tutorial_replicator_scene_based_sdg.html)

The [BlenderProc2 paper](https://joss.theoj.org/papers/10.21105/joss.04901)
and [BOP physics example](https://github.com/DLR-RM/BlenderProc/tree/main/examples/datasets/bop_object_physics_positioning)
describe settling objects and rendering annotated cluttered scenes.
