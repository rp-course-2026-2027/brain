"""Portable tomato textures and the RTX scene's visible crate and lighting."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdShade, Vt


@dataclass
class TomatoAsset:
    path: Path
    points: np.ndarray
    normals: np.ndarray
    counts: np.ndarray
    indices: np.ndarray
    uv: np.ndarray

    @property
    def radii(self):
        return np.abs(self.points).max(axis=0)


def load_assets(folder):
    assets = []
    for path in sorted(folder.resolve().glob("tomato_*.npz")):
        for channel in ("albedo", "roughness"):
            texture = path.with_name(f"{path.stem}_{channel}.png")
            if not texture.is_file():
                raise FileNotFoundError(texture)
        with np.load(path, allow_pickle=False) as data:
            assets.append(TomatoAsset(path, **data))
    if not assets:
        raise ValueError(f"No baked tomato assets in {folder}")
    return assets


def apply_mesh(mesh, asset):
    mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(asset.points))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(asset.counts))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(asset.indices))
    mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(asset.normals))
    mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
    uv = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar(
        "st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.faceVarying
    )
    uv.Set(Vt.Vec2fArray.FromNumpy(asset.uv))
    mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    mesh.CreateExtentAttr(
        [
            Gf.Vec3f(*asset.points.min(axis=0).tolist()),
            Gf.Vec3f(*asset.points.max(axis=0).tolist()),
        ]
    )


def textured_material(stage, textures, *, produce=True):
    path = f"/World/Looks/{textures.stem}"
    material = UsdShade.Material.Define(stage, path)
    surface = UsdShade.Shader.Define(stage, f"{path}/Preview")
    surface.CreateIdAttr("UsdPreviewSurface")
    surface_output = surface.CreateOutput("surface", Sdf.ValueTypeNames.Token)
    material.CreateSurfaceOutput().ConnectToSource(surface_output)
    surface.CreateInput("clearcoat", Sdf.ValueTypeNames.Float).Set(
        0.07 if produce else 0.0
    )
    surface.CreateInput("clearcoatRoughness", Sdf.ValueTypeNames.Float).Set(0.28)
    uv = UsdShade.Shader.Define(stage, f"{path}/UV")
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", Sdf.ValueTypeNames.String).Set("st")
    uv_output = uv.CreateOutput("result", Sdf.ValueTypeNames.Float2)
    for channel, input_name, output_name, value_type, colour_space in (
        ("albedo", "diffuseColor", "rgb", Sdf.ValueTypeNames.Color3f, "sRGB"),
        ("roughness", "roughness", "r", Sdf.ValueTypeNames.Float, "raw"),
    ):
        texture = UsdShade.Shader.Define(stage, f"{path}/{channel}")
        texture.CreateIdAttr("UsdUVTexture")
        texture_path = textures.with_name(f"{textures.stem}_{channel}.png")
        texture.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(
            Sdf.AssetPath(str(texture_path))
        )
        texture.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set(
            colour_space
        )
        texture.CreateInput("wrapS", Sdf.ValueTypeNames.Token).Set("repeat")
        texture.CreateInput("wrapT", Sdf.ValueTypeNames.Token).Set("clamp")
        if channel == "roughness" and produce:
            texture.CreateInput("scale", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(0.75))
            texture.CreateInput("bias", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(0.14))
        texture.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(uv_output)
        surface.CreateInput(input_name, value_type).ConnectToSource(
            texture.CreateOutput(
                output_name,
                Sdf.ValueTypeNames.Float3 if channel == "albedo" else value_type,
            )
        )
    return material


def build_set(stage, size, plastic, worktop):
    def solid(path, centre, dimensions, material):
        mesh = UsdGeom.Mesh.Define(stage, path)
        x, y, z = (value / 2 for value in dimensions)
        vertices = [
            Gf.Vec3f(sx * x, sy * y, sz * z)
            for sz in (-1, 1)
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        mesh.CreatePointsAttr(vertices)
        mesh.CreateFaceVertexCountsAttr([4] * 6)
        mesh.CreateFaceVertexIndicesAttr(
            [
                3,
                2,
                1,
                0,
                4,
                5,
                6,
                7,
                0,
                1,
                5,
                4,
                1,
                2,
                6,
                5,
                2,
                3,
                7,
                6,
                3,
                0,
                4,
                7,
            ]
        )
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        mesh.CreateExtentAttr([Gf.Vec3f(-x, -y, -z), Gf.Vec3f(x, y, z)])
        uv = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar(
            "st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.faceVarying
        )
        uv.Set([Gf.Vec2f(u, v) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))] * 6)
        mesh.AddTranslateOp().Set(Gf.Vec3d(*centre))
        UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)

    length, width, height = size
    solid("/World/Worktop", (0.0, 0.0, -0.048), (2.1, 1.65, 0.052), worktop)
    solid("/World/Crate/BaseMesh", (0, 0, -0.01), (length, width, 0.02), plastic)

    def side_wall(axis, span, across, slats, side):
        prefix = f"/World/Crate/Side_{axis}_{side + 1}"

        def rail(name, along, z, along_width, depth, rail_height):
            centre = (along, side * across / 2, z)
            dimensions = (along_width, depth, rail_height)
            if axis == 1:
                centre = (centre[1], centre[0], centre[2])
                dimensions = (dimensions[1], dimensions[0], dimensions[2])
            solid(f"{prefix}_{name}", centre, dimensions, plastic)

        for idx, z in enumerate((0.012, height * 0.32, height * 0.64, height - 0.009)):
            rail(
                f"Rail_{idx}",
                0,
                z,
                span + 0.017 if axis == 0 else span - 0.029,
                0.027 if idx == 3 else 0.019,
                0.021 if idx == 3 else 0.014,
            )
        for idx, along in enumerate(
            np.linspace(-span / 2 + 0.022, span / 2 - 0.022, slats)
        ):
            rail(
                f"Slat_{idx:02d}",
                float(along),
                height / 2,
                0.012,
                0.021,
                height - 0.015,
            )

    for axis, span, across, slats in ((0, length, width, 15), (1, width, length, 9)):
        for side in (-1, 1):
            side_wall(axis, span, across, slats, side)

    dome = UsdLux.DomeLight.Define(stage, "/World/Dome")
    dome.CreateIntensityAttr(430)
    for name, position, dimensions, intensity, colour in (
        ("Key", (-0.55, -0.4, 1.17), (0.72, 0.48), 3200, (0.91, 0.96, 1.0)),
        ("Fill", (0.70, -0.22, 0.96), (0.58, 0.34), 2450, (1.0, 0.89, 0.78)),
    ):
        light = UsdLux.RectLight.Define(stage, f"/World/{name}")
        light.CreateWidthAttr(dimensions[0])
        light.CreateHeightAttr(dimensions[1])
        light.CreateIntensityAttr(intensity)
        light.CreateColorAttr(Gf.Vec3f(*colour))
        view = Gf.Matrix4d().SetLookAt(
            Gf.Vec3d(*position), Gf.Vec3d(0, 0, 0.10), Gf.Vec3d(0, 0, 1)
        )
        light.AddTransformOp().Set(view.GetInverse())
