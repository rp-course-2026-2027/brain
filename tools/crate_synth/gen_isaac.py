"""Simulate a crate of produce and capture a dataset in Isaac Sim."""

import argparse
import inspect
import json
import math
import traceback
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--start-frame", type=int, default=0)
    parser.add_argument("--items", type=int, default=45)
    parser.add_argument(
        "--items-min",
        type=int,
        help="sample pile sizes from this value through --items",
    )
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--steps", type=int, default=240)
    parser.add_argument("--subframes", type=int, default=16)
    parser.add_argument("--hidden-tol", type=float, default=0.05)
    parser.add_argument("--min-area", type=int, default=150)
    parser.add_argument("--view", choices=("oblique", "top"), default="oblique")
    parser.add_argument(
        "--renderer", choices=("replicator", "software"), default="replicator"
    )
    parser.add_argument("--produce-profile", type=Path)
    parser.add_argument("--appearance-assets", type=Path)
    parser.add_argument(
        "--experience", type=Path, help="custom Isaac Sim Kit experience"
    )
    parser.add_argument("--export-usd", action="store_true")
    args = parser.parse_args()
    if (
        min(args.count, args.items, args.width, args.height, args.steps, args.subframes)
        < 1
    ):
        parser.error("count, items, dimensions, steps and subframes must be positive")
    if args.items_min is not None and not 1 <= args.items_min <= args.items:
        parser.error("--items-min must be between 1 and --items")
    if args.items >= 1000 or min(args.seed, args.start_frame) < 0:
        parser.error(
            "items must be below 1000 and seed and start frame must be non-negative"
        )
    if not 0 <= args.hidden_tol <= 1 or args.min_area < 1:
        parser.error(
            "hidden tolerance must be in [0, 1] and minimum area must be positive"
        )
    if args.appearance_assets and (
        args.renderer != "replicator" or args.produce_profile
    ):
        parser.error(
            "baked produce assets require Replicator and cannot be combined with a produce profile"
        )
    return args


def run(args, app):
    import numpy as np
    import omni.usd
    from export_labels import export_frame
    from isaac_visibility import camera_occlusion, vertical_occlusion
    from isaacsim.core.api import World
    from PIL import Image
    from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdPhysics, UsdShade

    context = omni.usd.get_context()
    assets = []
    if args.appearance_assets:
        from isaac_appearance import (
            apply_mesh,
            build_set,
            load_assets,
            textured_material,
        )

        assets = load_assets(args.appearance_assets)
    crate_id = 1000
    size = (0.60, 0.40, 0.21)
    if args.renderer == "replicator":
        import carb.settings
        import omni.replicator.core as rep

        carb.settings.get_settings().set("/rtx/post/dlss/execMode", 2)
        if assets:
            settings = carb.settings.get_settings()
            settings.set("/rtx/pathtracing/spp", 2)
            settings.set("/rtx/pathtracing/totalSpp", args.subframes * 2)
        rep.orchestrator.set_capture_on_play(False)
    else:
        from isaac_software_camera import render_camera
    export_options = argparse.Namespace(
        class_rule="top-layer",
        crate_hides=False,
        hidden_tol=args.hidden_tol,
        min_area=args.min_area,
        no_camera_sim=not assets,
    )

    profile = {"produce": "tomato", "aspect_ratio": 0.82, "colour_srgb": [184, 37, 28]}
    if args.produce_profile:
        profile = json.loads(args.produce_profile.read_text(encoding="utf-8"))
    produce = assets[0].path.stem.rsplit("_", 1)[0] if assets else profile["produce"]
    aspect = float(profile["aspect_ratio"])
    colour = np.asarray(profile["colour_srgb"], dtype=float) / 255
    if not assets and (
        produce
        not in {"tomato", "lemon", "cucumber", "pear", "eggplant", "apple", "pepper"}
        or not 0.5 <= aspect <= 6
    ):
        raise ValueError("Invalid produce profile")
    if colour.shape != (3,) or not np.all((0 <= colour) & (colour <= 1)):
        raise ValueError("Invalid produce colour")
    linear = np.where(
        colour <= 0.04045, colour / 12.92, ((colour + 0.055) / 1.055) ** 2.4
    )

    def material(stage, name, rgb, roughness):
        path = f"/World/Looks/{name}"
        mat = UsdShade.Material.Define(stage, path)
        shader = UsdShade.Shader.Define(stage, f"{path}/Preview")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(
            Gf.Vec3f(*rgb)
        )
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(roughness)
        mat.CreateSurfaceOutput().ConnectToSource(
            shader.CreateOutput("surface", Sdf.ValueTypeNames.Token)
        )
        return mat

    def box(stage, name, centre, dimensions, mat):
        cube = UsdGeom.Cube.Define(stage, f"/World/Crate/{name}")
        cube.CreateSizeAttr(1.0)
        cube.AddTranslateOp().Set(Gf.Vec3d(*centre))
        cube.AddScaleOp().Set(Gf.Vec3d(*dimensions))
        UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
        UsdShade.MaterialBindingAPI.Apply(cube.GetPrim()).Bind(mat)
        if assets:
            cube.MakeInvisible()

    # Use a convex mesh so elongated produce has the same collider as its geometry.
    sectors = 20
    points = [(0.0, 0.0, 1.0)]
    for ring in range(1, 12):
        pitch = math.pi * ring / 12
        for sector in range(sectors):
            yaw = 2 * math.pi * sector / sectors
            points.append(
                (
                    math.sin(pitch) * math.cos(yaw),
                    math.sin(pitch) * math.sin(yaw),
                    math.cos(pitch),
                )
            )
    points.append((0.0, 0.0, -1.0))
    faces = []
    for sector in range(sectors):
        following = (sector + 1) % sectors
        faces.append((0, 1 + sector, 1 + following))
        for ring in range(10):
            a = 1 + ring * sectors
            faces.append(
                (
                    a + sector,
                    a + sectors + sector,
                    a + sectors + following,
                    a + following,
                )
            )
        faces.append(
            (len(points) - 1, 1 + 10 * sectors + following, 1 + 10 * sectors + sector)
        )
    counts = [len(face) for face in faces]
    indices = [index for face in faces for index in face]
    unit_points = np.asarray(points)

    for frame_index in range(args.start_frame, args.start_frame + args.count):
        name = f"isaac_{args.seed:03d}_{frame_index:05d}"
        folder = args.out / name
        if folder.exists():
            raise FileExistsError(f"Output frame already exists: {folder}")
        World.clear_instance()
        context.new_stage()
        app.update()
        stage = context.get_stage()
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        UsdGeom.Xform.Define(stage, "/World")
        world = World(
            stage_units_in_meters=1.0, physics_dt=1 / 120, rendering_dt=1 / 60
        )
        physics = world.get_physics_context()
        physics.enable_fabric(False)
        physics.set_physx_update_transformations_settings(update_to_usd=True)
        UsdGeom.Xform.Define(stage, "/World/Crate")
        UsdGeom.Xform.Define(stage, "/World/Produce")
        seed = args.seed * 100000 + frame_index
        rng = np.random.default_rng(seed)
        set_rng = np.random.default_rng([seed, 1])
        matte_colour = (0.11, 0.13, 0.16)
        if assets:
            matte_colour = [
                (value * set_rng.uniform(0.85, 1.15)) for value in matte_colour
            ]
        matte = material(stage, "Crate", matte_colour, 0.65)
        fruit = material(stage, "Produce", linear.tolist(), 0.38)
        if assets:
            asset_materials = [textured_material(stage, asset.path) for asset in assets]
            asset_folder = assets[0].path.parent
            worktop = (
                textured_material(stage, asset_folder / "worktop", produce=False)
                if all(
                    (asset_folder / f"worktop_{channel}.png").is_file()
                    for channel in ("albedo", "roughness")
                )
                else material(stage, "Worktop", (0.65, 0.62, 0.57), 0.32)
            )
            build_set(stage, size, matte, worktop, set_rng)
        length, width, height = size
        boxes = [("Base", (0, 0, -0.01), (length, width, 0.02))]
        for side in (-1, 1):
            boxes.append(
                (
                    f"Long_{side + 1}",
                    (0, side * width / 2, height / 2),
                    (length + 0.02, 0.02, height),
                )
            )
            boxes.append(
                (
                    f"Short_{side + 1}",
                    (side * length / 2, 0, height / 2),
                    (0.02, width, height),
                )
            )
        for box_name, centre, dimensions in boxes:
            box(stage, box_name, centre, dimensions, matte)

        rigid_items = []
        tilt = 12 if produce in {"cucumber", "eggplant"} else 180
        spacing = 0.103
        if assets and produce != "tomato":
            spacing = max(
                spacing,
                2.2
                * max(
                    float(max(asset.radii[:2]))
                    + float(asset.radii[2]) * math.sin(math.radians(tilt))
                    if tilt == 12
                    else float(max(asset.radii))
                    for asset in assets
                ),
            )
        columns = max(1, int((length - 0.04) / spacing))
        lanes = max(1, int((width - 0.04) / spacing))
        item_count = (
            args.items
            if args.items_min is None
            else int(rng.integers(args.items_min, args.items + 1))
        )
        slots = np.arange(columns * lanes)
        for index in range(item_count):
            radius = (
                rng.uniform(0.035, 0.044)
                if produce == "tomato"
                else rng.uniform(0.02, 0.03)
            )
            radii = np.array([radius, radius * rng.uniform(0.9, 1.05), radius * aspect])
            mesh_points = unit_points * radii
            mesh = UsdGeom.Mesh.Define(stage, f"/World/Produce/Item_{index + 1:04d}")
            if assets:
                asset_index = rng.integers(len(assets))
                asset = assets[asset_index]
                radii, mesh_points = asset.radii, asset.points
                apply_mesh(mesh, asset)
                item_material = asset_materials[asset_index]
            else:
                mesh.CreatePointsAttr([Gf.Vec3f(*p.tolist()) for p in mesh_points])
                mesh.CreateFaceVertexCountsAttr(counts)
                mesh.CreateFaceVertexIndicesAttr(indices)
                mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
                mesh.CreateExtentAttr(
                    [Gf.Vec3f(*(-radii).tolist()), Gf.Vec3f(*radii.tolist())]
                )
                item_material = fruit
            layer, slot_in_layer = divmod(index, columns * lanes)
            if assets and slot_in_layer == 0:
                rng.shuffle(slots)
            lane, slot = divmod(int(slots[slot_in_layer]), columns)
            x = (slot - (columns - 1) / 2) * spacing + rng.uniform(-0.012, 0.012)
            y = (lane - (lanes - 1) / 2) * spacing + rng.uniform(-0.012, 0.012)
            spawn_z = max(0.16, float(max(radii)) + 0.06) + layer * max(
                0.12, float(max(radii)) * 2.2
            )
            mesh.AddTranslateOp().Set(Gf.Vec3d(x, y, spawn_z))
            mesh.AddRotateXYZOp().Set(
                Gf.Vec3f(*rng.uniform((-tilt, -tilt, -180), (tilt, tilt, 180)).tolist())
            )
            prim = mesh.GetPrim()
            UsdPhysics.RigidBodyAPI.Apply(prim)
            UsdPhysics.CollisionAPI.Apply(prim)
            UsdPhysics.MeshCollisionAPI.Apply(prim).CreateApproximationAttr(
                "convexHull"
            )
            UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(0.12)
            UsdShade.MaterialBindingAPI.Apply(prim).Bind(item_material)
            rigid_items.append((index + 1, prim, radii, mesh_points, spawn_z))

        if not assets:
            light = UsdLux.DomeLight.Define(stage, "/World/Dome")
            light.CreateIntensityAttr(650)
        camera = UsdGeom.Camera.Define(stage, "/World/Camera")
        camera_position = (
            Gf.Vec3d(0, -0.73, 0.83) if args.view == "oblique" else Gf.Vec3d(0, 0, 1.05)
        )
        target = Gf.Vec3d(0, 0, 0.10)
        if assets and args.view == "oblique":
            camera_position = Gf.Vec3d(
                *set_rng.uniform((-0.24, -0.74, 0.94), (0.24, -0.57, 1.08)).tolist()
            )
            target = Gf.Vec3d(
                *set_rng.uniform(
                    (-0.028, -0.025, 0.085), (0.028, 0.025, 0.115)
                ).tolist()
            )
        up = Gf.Vec3d(0, 0, 1) if args.view == "oblique" else Gf.Vec3d(0, 1, 0)
        view = Gf.Matrix4d().SetLookAt(camera_position, target, up)
        camera.AddTransformOp().Set(view.GetInverse())
        camera.CreateHorizontalApertureAttr(36)
        camera.CreateVerticalApertureAttr(36 * args.height / args.width)
        camera.CreateFocalLengthAttr(36 if assets else 30)
        camera.CreateClippingRangeAttr(Gf.Vec2f(0.01, 20))

        world.reset()
        for _ in range(args.steps):
            world.step(render=False)
        world.pause()
        app.update()

        cache = UsdGeom.XformCache()
        world_items = []
        paths = {}
        dropped = 0
        for index, prim, radii, mesh_points, spawn_z in rigid_items:
            transform = cache.GetLocalToWorldTransform(prim)
            matrix = np.asarray(transform)
            position = matrix[3, :3]
            dropped += int(position[2] < spawn_z - 0.02)
            if (
                abs(position[0]) > length / 2
                or abs(position[1]) > width / 2
                or not 0 <= position[2] <= height + 0.08
            ):
                stage.RemovePrim(prim.GetPath())
                continue
            paths[str(prim.GetPath())] = index
            points_world = mesh_points @ matrix[:3, :3] + position
            q = transform.ExtractRotationQuat()
            world_items.append(
                (index, position, radii[:, None] * matrix[:3, :3], points_world, q)
            )
        if not dropped or not world_items:
            raise RuntimeError("Physics did not settle any produce inside the crate")

        projection = np.asarray(camera.GetCamera().frustum.ComputeProjectionMatrix())
        if args.renderer == "software":
            rgb, image_ids = render_camera(
                args.width,
                args.height,
                np.asarray(view.GetInverse()),
                (projection[0, 0], projection[1, 1]),
                [
                    (centre, dimensions, (0.11, 0.13, 0.16), crate_id)
                    for _, centre, dimensions in boxes
                ],
                [
                    (position, axes, linear, index)
                    for index, position, axes, _, _ in world_items
                ],
            )
            backend = "Isaac Sim / software camera"
        else:
            product = rep.create.render_product(
                str(camera.GetPath()), (args.width, args.height)
            )
            rgb_annotator = rep.AnnotatorRegistry.get_annotator("rgb")
            id_annotator = rep.AnnotatorRegistry.get_annotator(
                "instance_id_segmentation", init_params={"colorize": False}
            )
            rgb_annotator.attach([product])
            id_annotator.attach([product])
            try:
                rep.orchestrator.step(rt_subframes=args.subframes, delta_time=0)
                rgb = np.asarray(rgb_annotator.get_data())[..., :3].copy()
                segmented = id_annotator.get_data()
                raw = np.asarray(segmented["data"]).reshape(args.height, args.width)
                lookup = segmented["info"]["idToLabels"]
                image_ids = np.zeros(raw.shape, dtype=np.uint16)
                for value, prim_path in lookup.items():
                    prim_path = str(prim_path)
                    object_id = (
                        crate_id
                        if prim_path.startswith("/World/Crate/")
                        else paths.get(prim_path, 0)
                    )
                    if object_id:
                        image_ids[raw == int(value)] = object_id
            finally:
                rgb_annotator.detach([product])
                id_annotator.detach([product])
                product.destroy()
            backend = "Isaac Sim / Replicator"

        if rgb.shape != (args.height, args.width, 3) or not np.any(
            (image_ids > 0) & (image_ids < crate_id)
        ):
            raise RuntimeError(f"No valid RGB/produce instances from {backend}")

        camera_transform = np.asarray(view) @ projection
        top = vertical_occlusion(
            [(index, position, axes) for index, position, axes, _, _ in world_items],
            (length * 0.65, width * 0.70),
        )
        items = {}
        for index, position, _, points_world, q in world_items:
            if not np.any(image_ids == index):
                continue
            items[index] = {
                **camera_occlusion(
                    points_world, camera_transform, image_ids, index, crate_id
                ),
                "top_layer": top[index],
                "name": f"{produce}_{index:04d}",
                "location_m": position.tolist(),
                "rotation_quat": [q.GetReal(), *q.GetImaginary()],
            }

        folder.mkdir(parents=True)
        if args.export_usd and not stage.Export(str(folder / "scene.usdc")):
            raise RuntimeError(f"Could not export USD scene to {folder}")
        Image.fromarray(rgb).save(folder / "render.png")
        np.save(folder / "ids.npy", image_ids)
        (folder / "meta.json").write_text(
            json.dumps(
                {
                    "frame": name,
                    "backend": backend,
                    "produce": produce,
                    "spawned_items": item_count,
                    "seed": seed,
                    "width": args.width,
                    "height": args.height,
                    "camera": {"view": args.view, "location_m": list(camera_position)},
                    "crate_outer_size_m": size,
                    "tomatoes_in_crate": len(world_items),
                    "tomatoes": items,
                    "top_layer_pass": True,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"{name}: {dropped} items fell, {len(items)} visible", flush=True)
        export_frame(folder, export_options)
        world.stop()


def main():
    args = parse_args()
    from isaacsim import SimulationApp

    experience = args.experience
    if experience is None and args.renderer == "software":
        experience = Path(__file__).with_name("isaac_physics.kit")
    app = SimulationApp(
        {
            "headless": True,
            "renderer": "PathTracing"
            if args.appearance_assets
            else "RayTracedLighting",
            "sync_loads": True,
        },
        experience=str(experience.resolve()) if experience else "",
    )
    try:
        run(args, app)
    except BaseException:
        traceback.print_exc()
        if "exit_code" in inspect.signature(app.close).parameters:
            app.close(exit_code=1)
        raise
    else:
        app.close()


if __name__ == "__main__":
    main()
