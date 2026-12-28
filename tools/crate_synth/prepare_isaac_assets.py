"""Bake the Blender produce meshes and portable material maps once for Isaac Sim."""

import argparse
import json
import random
import sys
from pathlib import Path

import bpy
import numpy as np


def bake(obj, material, kind, path, resolution):
    nodes = material.node_tree.nodes
    image = bpy.data.images.new(path.stem, resolution, resolution, alpha=False)
    if kind != "DIFFUSE":
        image.colorspace_settings.name = "Non-Color"
    target = nodes.new("ShaderNodeTexImage")
    target.image = image
    nodes.active = target
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    options = {"pass_filter": {"COLOR"}} if kind == "DIFFUSE" else {}
    bpy.ops.object.bake(type=kind, margin=12, **options)
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    nodes.remove(target)
    bpy.data.images.remove(image)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from gen_scene import (
        produce_material,
        produce_mesh,
        skin_material,
        table_material,
        tomato_material,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--skins", type=Path)
    parser.add_argument("--produce-profile", type=Path)
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--resolution", type=int, default=512)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(
        sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    )
    if args.count < 1 or args.resolution < 64:
        parser.error("count must be positive and resolution must be at least 64")
    if args.skins and args.produce_profile:
        parser.error("photo skins apply to tomatoes only")
    profile = (
        json.loads(args.produce_profile.read_text()) if args.produce_profile else None
    )
    produce = profile["produce"] if profile else "tomato"
    if produce not in {
        "tomato",
        "lemon",
        "cucumber",
        "pear",
        "eggplant",
        "apple",
        "pepper",
    }:
        parser.error(f"unsupported produce: {produce}")
    skins = None
    if args.skins:
        skins = json.loads((args.skins / "skins.json").read_text())["skins"]
        if not skins:
            parser.error("skins.json contains no skins")

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    rng = random.Random(args.seed)
    for index in range(args.count):
        skin = skins[index % len(skins)] if skins else None
        low, mesh, _, _ = produce_mesh(
            rng, index, profile=skin["profile"] if skin else None, produce=profile
        )
        material = (
            skin_material(rng, (args.skins / skin["file"]).resolve(), index)
            if skin
            else produce_material(profile)
            if profile
            else tomato_material(rng)
        )
        mesh.materials.append(material)
        obj = bpy.data.objects.new(f"{produce}_{index:03d}", mesh)
        scene.collection.objects.link(obj)
        stem = f"{produce}_{index:03d}"
        bake(obj, material, "DIFFUSE", out / f"{stem}_albedo.png", args.resolution)
        bake(obj, material, "ROUGHNESS", out / f"{stem}_roughness.png", args.resolution)
        if profile:
            bake(obj, material, "NORMAL", out / f"{stem}_normal.png", args.resolution)
        np.savez_compressed(
            out / f"{stem}.npz",
            points=np.asarray([tuple(v.co) for v in mesh.vertices], dtype=np.float32),
            normals=np.asarray(
                [tuple(v.normal) for v in mesh.vertices], dtype=np.float32
            ),
            counts=np.asarray([len(p.vertices) for p in mesh.polygons], dtype=np.int32),
            indices=np.asarray(
                [loop.vertex_index for loop in mesh.loops], dtype=np.int32
            ),
            uv=np.asarray(
                [tuple(loop.uv) for loop in mesh.uv_layers.active.data],
                dtype=np.float32,
            ),
        )
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        bpy.data.meshes.remove(low)
        bpy.data.materials.remove(material)
        print(f"Baked {stem}", flush=True)

    bpy.ops.mesh.primitive_plane_add(size=2)
    worktop = bpy.context.object
    material = table_material(rng)
    worktop.data.materials.append(material)
    bake(worktop, material, "DIFFUSE", out / "worktop_albedo.png", args.resolution)
    bake(worktop, material, "ROUGHNESS", out / "worktop_roughness.png", args.resolution)


if __name__ == "__main__":
    main()
