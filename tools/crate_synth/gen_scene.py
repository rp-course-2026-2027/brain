"""Render annotated produce crates with Blender Cycles."""

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import NamedTuple

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector, noise

CRATE_ID = 1000


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="renders")
    p.add_argument("--count", type=int, default=4, help="number of frames")
    p.add_argument(
        "--start-frame", type=int, default=0, help="index of the first frame to render"
    )
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--tomatoes", default="95,120", help="min,max tomatoes in the crate")
    p.add_argument(
        "--hfov",
        type=float,
        default=55.0,
        help="camera horizontal field of view in degrees",
    )
    p.add_argument("--view", choices=("oblique", "top"), default="oblique")
    p.add_argument(
        "--top-layer-pass",
        action="store_true",
        help="measure overlap along the vertical axis",
    )
    p.add_argument(
        "--export-usd",
        action="store_true",
        help="save a static USD scene for simulator import",
    )
    p.add_argument(
        "--cpu", action="store_true", help="render on CPU even if a GPU exists"
    )
    p.add_argument(
        "--skins",
        default="",
        help="folder from make_skins.py: real-photo skins and outline profiles",
    )
    p.add_argument(
        "--produce-profile",
        type=Path,
        help="produce profile from measure_produce.py",
    )
    args = p.parse_args(argv)
    if args.start_frame < 0:
        p.error("--start-frame must be non-negative")
    if args.produce_profile and args.skins:
        p.error("--produce-profile cannot be combined with tomato skins")
    return args


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def new_material(name):
    m = bpy.data.materials.new(name)
    if hasattr(m, "use_nodes"):
        m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links


def principled(nodes):
    p = nodes.get("Principled BSDF")
    if p is None:
        p = nodes.new("ShaderNodeBsdfPrincipled")
        out = nodes.get("Material Output") or nodes.new("ShaderNodeOutputMaterial")
        p.id_data.links.new(p.outputs[0], out.inputs[0])
    return p


def box_mesh(name, size, center=(0, 0, 0)):
    """Axis-aligned box mesh with real dimensions in local coordinates."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector(
            (
                v.co.x * size[0] + center[0],
                v.co.y * size[1] + center[1],
                v.co.z * size[2] + center[2],
            )
        )
    bm.to_mesh(me)
    bm.free()
    return me


def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def crate_material(rng):
    m, nodes, links = new_material("crate_plastic")
    p = principled(nodes)
    hue_jit = rng.uniform(-0.02, 0.02)
    p.inputs["Base Color"].default_value = (
        0.001,
        0.003 + hue_jit * 0.05,
        rng.uniform(0.04, 0.07),
        1,
    )
    p.inputs["Roughness"].default_value = rng.uniform(0.35, 0.5)
    # rectangular lattice holes in the walls: mix with transparent where hole mask = 1
    tc = nodes.new("ShaderNodeTexCoord")
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(tc.outputs["Object"], sep.inputs[0])
    cell_u, cell_v = 0.018, 0.016

    def frac_less(inp, cell, keep):
        d = nodes.new("ShaderNodeMath")
        d.operation = "DIVIDE"
        d.inputs[1].default_value = cell
        links.new(inp, d.inputs[0])
        f = nodes.new("ShaderNodeMath")
        f.operation = "FRACT"
        links.new(d.outputs[0], f.inputs[0])
        lt = nodes.new("ShaderNodeMath")
        lt.operation = "LESS_THAN"
        lt.inputs[1].default_value = keep
        links.new(f.outputs[0], lt.inputs[0])
        return lt.outputs[0]

    hu = frac_less(sep.outputs["X"], cell_u, 0.5)
    hv = frac_less(sep.outputs["Z"], cell_v, 0.45)
    hole = nodes.new("ShaderNodeMath")
    hole.operation = "MULTIPLY"
    links.new(hu, hole.inputs[0])
    links.new(hv, hole.inputs[1])
    # solid bands: wall object carries attribute "lattice" (1 where holes are allowed)
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "lattice"
    band = nodes.new("ShaderNodeMath")
    band.operation = "MULTIPLY"
    links.new(hole.outputs[0], band.inputs[0])
    links.new(attr.outputs["Fac"], band.inputs[1])
    tr = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(band.outputs[0], mix.inputs[0])
    links.new(p.outputs[0], mix.inputs[1])
    links.new(tr.outputs[0], mix.inputs[2])
    out = nodes.get("Material Output")
    links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def tomato_material(rng):
    m, nodes, links = new_material("tomato")
    p = principled(nodes)
    info = nodes.new("ShaderNodeObjectInfo")
    # per-object colour from a ramp of real tomato reds (deep red .. pinkish .. orange-red)
    ramp = nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position = 0.0
    els[0].color = (0.40, 0.006, 0.012, 1)
    els[1].position = 1.0
    els[1].color = (0.62, 0.050, 0.060, 1)
    e = els.new(0.6)
    e.color = (0.52, 0.012, 0.018, 1)
    e = els.new(0.9)
    e.color = (0.60, 0.035, 0.022, 1)
    links.new(info.outputs["Random"], ramp.inputs[0])
    # low-frequency blotches across the skin
    tc = nodes.new("ShaderNodeTexCoord")
    nz = nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 18.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    blot = nodes.new("ShaderNodeMix")
    blot.data_type = "RGBA"
    blot.blend_type = "MULTIPLY"
    blot.inputs["Factor"].default_value = 0.25
    links.new(ramp.outputs[0], blot.inputs["A"])
    links.new(nz.outputs["Color"], blot.inputs["B"])
    # stem scar: pale beige / greenish star around the top pole (vertex attribute "scar")
    scar = nodes.new("ShaderNodeAttribute")
    scar.attribute_name = "scar"
    scar_col = nodes.new("ShaderNodeMix")
    scar_col.data_type = "RGBA"
    links.new(scar.outputs["Fac"], scar_col.inputs["Factor"])
    links.new(blot.outputs[2], scar_col.inputs["A"])
    scar_col.inputs["B"].default_value = (0.42, 0.30, 0.18, 1)
    links.new(scar_col.outputs[2], p.inputs["Base Color"])
    rough = nodes.new("ShaderNodeMapRange")
    links.new(scar.outputs["Fac"], rough.inputs["Value"])
    rough.inputs["To Min"].default_value = rng.uniform(0.18, 0.28)
    rough.inputs["To Max"].default_value = 0.7
    links.new(rough.outputs[0], p.inputs["Roughness"])
    p.inputs["Subsurface Weight"].default_value = 0.12
    p.inputs["Subsurface Radius"].default_value = (1.0, 0.25, 0.12)
    p.inputs["Subsurface Scale"].default_value = 0.002
    p.inputs["Coat Weight"].default_value = rng.uniform(0.1, 0.35)
    p.inputs["Coat Roughness"].default_value = 0.08
    # fine skin bump
    bnz = nodes.new("ShaderNodeTexNoise")
    bnz.inputs["Scale"].default_value = 160.0
    links.new(tc.outputs["Object"], bnz.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    links.new(bnz.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs[0], p.inputs["Normal"])
    return m


def stem_scar(nodes, links, tc, info, rng, base):
    """Stem scar at the mesh's +Z pole, per pixel from object coordinates, different on every tomato:
    shape (star with 4-7 lobes, round, ragged, stretched), size, colour (beige, tan, brown, yellow-green, grey),
    corky texture, a dark core on most, and a dip around it of random width and depth.
    `base`: skin colour socket. Returns (colour socket, scar mask socket, height socket for the bump; high = sunken)."""

    def mnode(op, a=None, b=None, va=None, vb=None):
        n = nodes.new("ShaderNodeMath")
        n.operation = op
        if a is not None:
            links.new(a, n.inputs[0])
        elif va is not None:
            n.inputs[0].default_value = va
        if b is not None:
            links.new(b, n.inputs[1])
        elif vb is not None:
            n.inputs[1].default_value = vb
        return n.outputs[0]

    rnd = info.outputs["Random"]
    r2 = mnode("FRACT", mnode("MULTIPLY", rnd, vb=13.7))
    # shape: stretched, then angle from the pole and around it
    sx = rng.uniform(0.75, 1.3)
    st = nodes.new("ShaderNodeVectorMath")
    st.operation = "MULTIPLY"
    links.new(tc.outputs["Object"], st.inputs[0])
    st.inputs[1].default_value = (sx, 1 / sx, 1.0)
    nrm = nodes.new("ShaderNodeVectorMath")
    nrm.operation = "NORMALIZE"
    links.new(st.outputs[0], nrm.inputs[0])
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(nrm.outputs[0], sep.inputs[0])
    theta = mnode("ARCCOSINE", sep.outputs["Z"])
    phi = mnode("ARCTAN2", sep.outputs["Y"], sep.outputs["X"])
    lobes = rng.choice([0, 0, 5, 6])  # mostly round; a faint star on some
    size = mnode(
        "ADD", mnode("MULTIPLY", rnd, vb=0.10), vb=0.20
    )  # 0.20..0.30 rad: the whole bottom of the pit
    edge_nz = nodes.new("ShaderNodeTexNoise")
    edge_nz.inputs["Scale"].default_value = rng.uniform(4, 14)
    links.new(tc.outputs["Object"], edge_nz.inputs["Vector"])
    rag = mnode(
        "MULTIPLY",
        mnode("SUBTRACT", edge_nz.outputs["Fac"], vb=0.5),
        vb=rng.uniform(0.15, 0.45),
    )
    shape = mnode("ADD", rag, vb=1.0)
    if lobes:
        wav = mnode(
            "COSINE",
            mnode("ADD", mnode("MULTIPLY", phi, vb=lobes), vb=rng.uniform(0, 6.3)),
        )
        amp = mnode("MULTIPLY", mnode("ADD", r2, vb=0.5), vb=rng.uniform(0.03, 0.1))
        shape = mnode("ADD", shape, mnode("MULTIPLY", wav, amp))
    star = mnode("MULTIPLY", size, shape)

    def inside(limit, edge):
        mr = nodes.new("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        links.new(theta, mr.inputs["Value"])
        links.new(mnode("SUBTRACT", limit, vb=edge), mr.inputs["From Min"])
        links.new(mnode("ADD", limit, vb=edge), mr.inputs["From Max"])
        mr.inputs["To Min"].default_value = 1.0
        mr.inputs["To Max"].default_value = 0.0
        return mr.outputs[0]

    scar = mnode(
        "MULTIPLY", inside(star, rng.uniform(0.04, 0.08)), vb=rng.uniform(0.7, 0.95)
    )
    # colour with corky texture
    # light corky scars like on the reference tomatoes: beige, grey-beige, pale tan, occasionally greenish
    palette = [
        (0.62, 0.55, 0.42),
        (0.58, 0.52, 0.44),
        (0.55, 0.45, 0.32),
        (0.66, 0.60, 0.50),
        (0.50, 0.48, 0.32),
    ]
    c = rng.choice(palette)
    j = rng.uniform(0.85, 1.15)
    tex = nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = rng.uniform(60, 180)
    tex.inputs["Detail"].default_value = 4.0
    links.new(tc.outputs["Object"], tex.inputs["Vector"])
    tv = nodes.new("ShaderNodeMapRange")
    links.new(tex.outputs["Fac"], tv.inputs["Value"])
    tv.inputs["From Min"].default_value = 0.3
    tv.inputs["From Max"].default_value = 0.7
    tv.inputs["To Min"].default_value = 0.55
    tv.inputs["To Max"].default_value = 1.25
    rgb = nodes.new("ShaderNodeRGB")
    rgb.outputs[0].default_value = (c[0] * j, c[1] * j, c[2] * j, 1)
    scol = nodes.new("ShaderNodeVectorMath")
    scol.operation = "SCALE"
    links.new(rgb.outputs[0], scol.inputs[0])
    links.new(tv.outputs[0], scol.inputs["Scale"])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(scar, mix.inputs["Factor"])
    links.new(base, mix.inputs["A"])
    links.new(scol.outputs[0], mix.inputs["B"])
    out = mix.outputs[2]
    core = None
    if rng.random() < 0.85:
        # grey-brown, uneven middle of the scar (dried stem attachment)
        core = inside(
            mnode(
                "MULTIPLY",
                size,
                mnode("ADD", mnode("MULTIPLY", rag, vb=0.8), vb=rng.uniform(0.4, 0.65)),
            ),
            0.05,
        )
        cm = nodes.new("ShaderNodeMix")
        cm.data_type = "RGBA"
        links.new(core, cm.inputs["Factor"])
        links.new(out, cm.inputs["A"])
        cm.inputs["B"].default_value = rng.choice(
            [
                (0.30, 0.25, 0.18, 1),
                (0.24, 0.20, 0.15, 1),
                (0.34, 0.30, 0.22, 1),
                (0.22, 0.18, 0.11, 1),
            ]
        )
        out = cm.outputs[2]
    # dip around the scar: wider than it, random width and depth
    dip = nodes.new("ShaderNodeMapRange")
    dip.interpolation_type = "SMOOTHERSTEP"
    links.new(theta, dip.inputs["Value"])
    dip.inputs["From Min"].default_value = 0.0
    links.new(mnode("MULTIPLY", size, vb=rng.uniform(1.6, 2.8)), dip.inputs["From Max"])
    dip.inputs["To Min"].default_value = rng.uniform(0.0, 0.3)
    dip.inputs["To Max"].default_value = 0.0  # the cavity itself is geometry
    height = mnode("ADD", dip.outputs[0], mnode("MULTIPLY", scar, vb=0.25))
    if core is not None:
        height = mnode("ADD", height, mnode("MULTIPLY", core, vb=0.3))
    return out, scar, height


def skin_material(rng, path, idx):
    """Real-photo skin + random hue/brightness per tomato + scuffs (matte, slightly darker patches)."""
    m, nodes, links = new_material(f"tomato_skin_{idx}")
    p = principled(nodes)
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    tex.interpolation = "Cubic"
    info = nodes.new("ShaderNodeObjectInfo")
    hue = nodes.new("ShaderNodeMapRange")
    links.new(info.outputs["Random"], hue.inputs["Value"])
    hue.inputs["To Min"].default_value = 0.497
    hue.inputs["To Max"].default_value = 0.503
    val = nodes.new("ShaderNodeMapRange")
    links.new(info.outputs["Random"], val.inputs["Value"])
    val.inputs["To Min"].default_value = 0.9
    val.inputs["To Max"].default_value = 1.1
    hsv = nodes.new("ShaderNodeHueSaturation")
    links.new(tex.outputs["Color"], hsv.inputs["Color"])
    links.new(hue.outputs[0], hsv.inputs["Hue"])
    links.new(val.outputs[0], hsv.inputs["Value"])
    hsv.inputs["Saturation"].default_value = rng.uniform(0.95, 1.1)
    # scuffs
    tc = nodes.new("ShaderNodeTexCoord")
    nz = nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = rng.uniform(18, 35)
    nz.inputs["Detail"].default_value = 6.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = rng.uniform(0.60, 0.68)
    ramp.color_ramp.elements[1].position = ramp.color_ramp.elements[0].position + 0.06
    links.new(nz.outputs["Fac"], ramp.inputs[0])
    dark = nodes.new("ShaderNodeMix")
    dark.data_type = "RGBA"
    dark.blend_type = "MULTIPLY"
    links.new(ramp.outputs[0], dark.inputs["Factor"])
    links.new(hsv.outputs[0], dark.inputs["A"])
    dark.inputs["B"].default_value = (0.8, 0.75, 0.75, 1)
    col, scar, height = stem_scar(nodes, links, tc, info, rng, dark.outputs[2])
    links.new(col, p.inputs["Base Color"])
    rough = nodes.new("ShaderNodeMapRange")
    mx = nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    links.new(ramp.outputs[0], mx.inputs[0])
    links.new(scar, mx.inputs[1])
    links.new(mx.outputs[0], rough.inputs["Value"])
    rough.inputs["To Min"].default_value = rng.uniform(0.24, 0.34)
    rough.inputs["To Max"].default_value = rng.uniform(0.45, 0.65)
    links.new(rough.outputs[0], p.inputs["Roughness"])
    p.inputs["Subsurface Weight"].default_value = 0.1
    p.inputs["Subsurface Radius"].default_value = (1.0, 0.25, 0.12)
    p.inputs["Subsurface Scale"].default_value = 0.002
    p.inputs["Coat Weight"].default_value = rng.uniform(0.05, 0.15)
    p.inputs["Specular IOR Level"].default_value = rng.uniform(0.4, 0.5)
    p.inputs["Coat Roughness"].default_value = 0.2
    bnz = nodes.new("ShaderNodeTexNoise")
    bnz.inputs["Scale"].default_value = 160.0
    links.new(tc.outputs["Object"], bnz.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    links.new(bnz.outputs["Fac"], bump.inputs["Height"])
    sb = nodes.new("ShaderNodeBump")
    sb.inputs["Strength"].default_value = rng.uniform(0.5, 1.0)
    sb.invert = True
    sb.inputs["Distance"].default_value = 0.02
    links.new(height, sb.inputs["Height"])
    links.new(bump.outputs[0], sb.inputs["Normal"])
    links.new(sb.outputs[0], p.inputs["Normal"])
    return m


def table_material(rng):
    """White marble-like table top with thin grey veins (as in the reference studio)."""
    m, nodes, links = new_material("table")
    p = principled(nodes)
    tc = nodes.new("ShaderNodeTexCoord")
    nz = nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = rng.uniform(1.0, 1.8)
    nz.inputs["Detail"].default_value = 4.0
    nz.inputs["Distortion"].default_value = rng.uniform(3.0, 5.0)
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    base = rng.uniform(0.78, 0.88)
    els = ramp.color_ramp.elements
    els[0].position = 0.0
    els[0].color = (base, base, base * 1.01, 1)
    els[1].position = 1.0
    els[1].color = (base, base, base * 1.01, 1)
    for pos, k in ((0.44, 1.0), (0.5, 0.80), (0.56, 1.0)):  # soft, cloudy veins
        e = els.new(pos)
        e.color = (base * k, base * k, base * k * 1.02, 1)
    links.new(nz.outputs["Fac"], ramp.inputs[0])
    # broad soft clouds
    nz2 = nodes.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 0.8
    links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 0.15
    links.new(ramp.outputs[0], mix.inputs["A"])
    links.new(nz2.outputs["Color"], mix.inputs["B"])
    links.new(mix.outputs[2], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = rng.uniform(0.25, 0.4)
    return m


def cloth_material(rng, color):
    m, nodes, links = new_material("cloth")
    p = principled(nodes)
    tc = nodes.new("ShaderNodeTexCoord")
    nz = nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 4.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 0.5
    mix.inputs["A"].default_value = color
    links.new(nz.outputs["Color"], mix.inputs["B"])
    links.new(mix.outputs[2], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.9
    p.inputs["Sheen Weight"].default_value = 0.3
    return m


def build_crate(rng):
    """Open plastic crate, long side along +Y (away from the camera). Returns (objects, inner half-size, rim height)."""
    L = rng.uniform(0.58, 0.62)  # outer length
    W = rng.uniform(0.38, 0.41)  # outer width
    H = rng.uniform(0.20, 0.23)  # height
    t = 0.008  # wall thickness
    rim = 0.025  # solid rim band height
    mat = crate_material(rng)
    objs = []

    def wall(name, length, rot_z, offset):
        me = box_mesh(name, (length, t, H), (0, 0, H / 2))
        # lattice attribute: holes allowed away from rim, bottom and corners
        attr = me.attributes.new("lattice", "FLOAT", "POINT")
        for i, v in enumerate(me.vertices):
            attr.data[i].value = 0.0
        me.materials.append(mat)
        ob = link(bpy.data.objects.new(name, me))
        ob.rotation_euler = (0, 0, rot_z)
        ob.location = offset
        objs.append(ob)
        return ob

    # walls are simple boxes; the hole lattice is cut in the shader by object coordinates,
    # restricted to a central band via a second, slightly inset "lattice panel" mesh.
    wall("crate_front", W, 0, (0, -L / 2 + t / 2, 0))
    wall("crate_back", W, 0, (0, L / 2 - t / 2, 0))
    wall("crate_left", L, math.pi / 2, (-W / 2 + t / 2, 0, 0))
    wall("crate_right", L, math.pi / 2, (W / 2 - t / 2, 0, 0))
    # perforated panels (visual only): thin boxes slightly outside each wall with lattice=1
    # -> we simply mark the central region of every wall mesh as lattice via subdivision
    for ob in objs:
        me = ob.data
        bm = bmesh.new()
        bm.from_mesh(me)
        length = me.vertices[0].co.x
        # cut the wall faces so the central band has its own vertices
        xs = [-abs(length) + 0.02, abs(length) - 0.02]
        zs = [0.015, H - rim]
        for x in xs:
            bmesh.ops.bisect_plane(
                bm,
                geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                plane_co=(x, 0, 0),
                plane_no=(1, 0, 0),
            )
        for z in zs:
            bmesh.ops.bisect_plane(
                bm,
                geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                plane_co=(0, 0, z),
                plane_no=(0, 0, 1),
            )
        bm.to_mesh(me)
        bm.free()
        attr = me.attributes.get("lattice") or me.attributes.new(
            "lattice", "FLOAT", "POINT"
        )
        # face-corner attribute so the band edges are sharp
        me.attributes.remove(attr)
        attr = me.attributes.new("lattice", "FLOAT", "FACE")
        for poly in me.polygons:
            c = poly.center
            inside = (abs(c.x) < abs(length) - 0.02) and (0.015 < c.z < H - rim)
            attr.data[poly.index].value = 1.0 if inside else 0.0
    # base
    me = box_mesh("crate_base", (W, L, 0.01), (0, 0, 0.005))
    me.materials.append(mat)
    objs.append(link(bpy.data.objects.new("crate_base", me)))
    # rim lip (slightly thicker, outward)
    for name, size, loc in (
        ("rim_front", (W + 0.012, 0.014, rim), (0, -L / 2 + 0.003, H - rim / 2)),
        ("rim_back", (W + 0.012, 0.014, rim), (0, L / 2 - 0.003, H - rim / 2)),
        ("rim_left", (0.014, L + 0.012, rim), (-W / 2 + 0.003, 0, H - rim / 2)),
        ("rim_right", (0.014, L + 0.012, rim), (W / 2 - 0.003, 0, H - rim / 2)),
    ):
        me = box_mesh(name, size, loc)
        me.materials.append(mat)
        objs.append(link(bpy.data.objects.new(name, me)))
    for ob in objs:
        ob.pass_index = CRATE_ID
    # invisible thick colliders: thin plastic walls let falling fruit tunnel through;
    # they are tall so the pile cannot spill while falling (anything settling above the rim is removed later)
    T = 0.05
    for name, size, loc in (
        ("coll_front", (W + 2 * T, T, H + 1.2), (0, -L / 2 - T / 2 + t, (H + 1.2) / 2)),
        ("coll_back", (W + 2 * T, T, H + 1.2), (0, L / 2 + T / 2 - t, (H + 1.2) / 2)),
        ("coll_left", (T, L + 2 * T, H + 1.2), (-W / 2 - T / 2 + t, 0, (H + 1.2) / 2)),
        ("coll_right", (T, L + 2 * T, H + 1.2), (W / 2 + T / 2 - t, 0, (H + 1.2) / 2)),
        ("coll_base", (W + 2 * T, L + 2 * T, 0.08), (0, 0, 0.01 - 0.04)),
    ):
        # Blender's BOX collision shape is centred on the object origin, so the mesh is
        # built around the origin and the object itself is moved into place
        ob = link(bpy.data.objects.new(name, box_mesh(name, size)))
        ob.location = loc
        ob.hide_render = True
        ob.pass_index = CRATE_ID
        objs.append(ob)
    return objs, (W / 2 - t, L / 2 - t), H, (L, W, H)


def tomato_shape(rng, profile=None):
    """Random tomato shape as a function of the direction from the centre (stem end = +Z):
    flattened shoulders, a stem cavity, 5-8 creases running out of it with uneven lobes between them,
    lumps, a slight lean, and the outline of a real tomato (profile). Returns (shape(d) -> point, r, height)."""
    r = rng.uniform(0.036, 0.046)  # radius in metres (7.2 .. 9.2 cm diameter)
    squash = rng.uniform(0.72, 0.86)  # height / width
    top_flat = rng.uniform(0.80, 0.95)  # shoulders flatter than the bottom
    cav_depth = rng.uniform(0.18, 0.32)  # stem cavity: a real pit
    cav_w = rng.uniform(0.20, 0.32)
    n = rng.randint(5, 8)
    phases = [2 * math.pi * (i + rng.uniform(-0.25, 0.25)) / n for i in range(n)]
    groove_d = rng.uniform(0.006, 0.028)
    groove_w = rng.uniform(0.07, 0.14)
    lobe_a = [rng.uniform(0.0, 0.035) for _ in range(n)]
    lump_amp = rng.uniform(0.03, 0.07)
    lean = (rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12))
    prof_gain = rng.uniform(0.2, 0.45)
    seed_off = Vector((rng.uniform(0, 100), rng.uniform(0, 100), rng.uniform(0, 100)))

    def wrap(a):
        return (a + math.pi) % (2 * math.pi) - math.pi

    def shape(d):
        theta = math.acos(max(-1.0, min(1.0, d.z)))
        phi = math.atan2(d.y, d.x)
        sin_t = math.sin(theta)
        shoulder = math.sin(
            math.pi * min(1.0, max(0.0, (theta - 0.05) / 1.5))
        )  # 0 at the pole, peak ~0.8 rad
        side = max(0.0, 1.0 - abs(theta - 1.2) / 1.4)  # lobes reach down the sides
        k = 1.0 + lump_amp * noise.noise(d * 1.4 + seed_off)
        groove = 0.0
        for i, ph in enumerate(phases):
            dist = abs(wrap(phi - ph)) * max(sin_t, 0.15)
            groove += math.exp(-((dist / groove_w) ** 2))
            mid = ph + math.pi / n
            k += (
                lobe_a[i]
                * math.exp(
                    -(
                        (abs(wrap(phi - mid)) * max(sin_t, 0.15) / (0.5 * math.pi / n))
                        ** 2
                    )
                )
                * side
            )
        k -= groove_d * min(groove, 1.0) * shoulder
        if profile is not None:
            f = (phi + math.pi) / (2 * math.pi) * len(profile)
            i0 = int(f) % len(profile)
            i1 = (i0 + 1) % len(profile)
            w = f - int(f)
            k *= (
                1.0
                + prof_gain * (profile[i0] * (1 - w) + profile[i1] * w - 1.0) * sin_t**2
            )
        k *= 1.0 - cav_depth * math.exp(-((theta / cav_w) ** 2))
        z = d.z * squash * (top_flat if d.z > 0 else 1.0)
        x, y = d.x + lean[0] * z, d.y + lean[1] * z
        return Vector((x * k * r, y * k * r, z * k * r))

    return shape, r, r * squash


def produce_mesh(rng, idx, profile=None, produce=None):
    """Build matching collision and render meshes from one sampled shape."""
    kind = produce["produce"] if produce else "tomato"
    if produce is None:
        shape, r, rz = tomato_shape(rng, profile)
    else:
        shape, r, rz = produce_shape(rng, produce)
    meshes = []
    for name, (us, vs) in (
        ("lo", (20, 12)),
        ("hi", (144, 128) if produce else (72, 44)),
    ):
        me = bpy.data.meshes.new(f"{kind}_{name}_{idx}")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=us, v_segments=vs, radius=1.0)
        bm.verts.index_update()
        dirs = {}
        for v in bm.verts:
            d = v.co.normalized()
            dirs[v.index] = d
            v.co = shape(d)
        if name == "hi":
            uv = bm.loops.layers.uv.new("UVMap")
            for f in bm.faces:
                xs = []
                for l in f.loops:
                    d = dirs[l.vert.index]
                    xs.append(
                        [
                            (math.atan2(d.y, d.x) + math.pi) / (2 * math.pi),
                            1.0 - math.acos(max(-1.0, min(1.0, d.z))) / math.pi,
                        ]
                    )
                if (
                    max(x[0] for x in xs) - min(x[0] for x in xs) > 0.5
                ):  # across the seam: keep u continuous
                    for x in xs:
                        if x[0] < 0.5:
                            x[0] += 1.0
                for l, x in zip(f.loops, xs):
                    l[uv].uv = x
        bm.to_mesh(me)
        bm.free()
        if name == "hi":
            if produce:
                weather_skin(me, dirs, produce, r, rng)
            elif not profile:
                scar = me.attributes.new("scar", "FLOAT", "POINT")
                for i, d in dirs.items():
                    theta = math.acos(max(-1.0, min(1.0, d.z)))
                    scar.data[i].value = min(1.0, max(0.0, (0.17 - theta) / 0.05))
            for poly in me.polygons:
                poly.use_smooth = True
        meshes.append(me)
    return meshes[0], meshes[1], r, rz


def produce_shape(rng, profile):
    produce = profile["produce"]
    sizes = {
        "cucumber": (0.019, 0.024),
        "lemon": (0.026, 0.032),
        "pear": (0.029, 0.038),
        "eggplant": (0.031, 0.042),
        "apple": (0.034, 0.042),
        "pepper": (0.032, 0.039),
    }
    r = rng.uniform(*sizes[produce])
    ratios = {"apple": (1.01, 1.13), "pepper": (1.03, 1.19)}
    ratio = (
        rng.uniform(*ratios[produce]) if produce in ratios else profile["aspect_ratio"]
    )
    rz = min(r * ratio * rng.uniform(0.96, 1.04), 0.105)
    phase = rng.uniform(0, math.tau)
    asymmetry = rng.uniform(0.008, 0.033)
    bend = rng.uniform(0.055, 0.24)
    lobes = rng.choice((3, 4))
    # Fit a smooth radius curve to the nine horizontal sections, excluding the poles.
    defaults = {
        "apple": (0.37, 0.085),
        "pepper": (0.31, 0.05),
        "pear": (0.44, -0.16),
        "eggplant": (0.37, -0.12),
        "lemon": (0.46, 0),
        "cucumber": (0.21, 0.10),
    }
    exponent, taper = defaults[produce]
    if "width_profile" in profile:
        widths = np.asarray(profile["width_profile"], dtype=float)
        if widths.shape != (9,) or not np.all((widths > 0) & (widths <= 1)):
            raise ValueError(
                "width_profile must contain nine relative widths in (0, 1]"
            )
        heights = np.linspace(0.8, -0.8, 9)
        basis = np.column_stack((np.log1p(-(heights**2)), heights))
        exponent, taper = np.linalg.lstsq(basis, np.log(widths), rcond=None)[0]
        exponent = min(0.58, max(0.17, exponent))
    taper += rng.uniform(-0.027, 0.027)
    stalks = {
        "apple": (0.035, 0.275, 0),
        "pear": (0.042, 0.15, 0.06),
        "pepper": (0.135, 0.31, 0),
        "eggplant": (0.102, 0.09, bend),
    }
    lean = rng.uniform(-0.11, 0.11)
    length_scale = rng.uniform(0.74, 1.12)

    def shape(d):
        z = max(-1, min(1, d.z))
        angle = math.atan2(d.y, d.x)
        radius = (1 - z * z) ** exponent * math.exp(taper * z)
        radius *= 1 + asymmetry * math.cos(2 * angle + phase)
        height = z
        offset = 0
        if produce == "pepper":
            groove = (0.5 + 0.5 * math.cos(lobes * angle + phase + 0.22 * z)) ** 3
            radius *= 1 - (0.145 + 0.10 * z * z) * groove
            radius *= 1 - 0.14 * z * z
            height -= (0.18 + 0.09 * groove) * z**17
        elif produce == "apple":
            radius *= 1 + 0.013 * math.cos(5 * angle + phase) * z * z
            height -= (0.12 + 0.05 * z) * z**25
        elif produce == "lemon":
            height += (0.082 - 0.025 * z) * z**29
        elif produce == "pear":
            offset = 0.06 * z
        else:
            offset = bend * z * z
        dx = radius * math.cos(angle) + offset
        dy = radius * math.sin(angle)
        if produce in stalks and z > 0.995:
            stem = min(1, (z - 0.995) / 0.00468)
            width, length, base = stalks[produce]
            width *= 1 - 0.18 * stem + 0.06 * math.cos(7 * angle)
            if z > 0.99995:
                width = 0
            dx = base + width * math.cos(angle) + lean * stem**1.5
            dy = width * math.sin(angle)
            height += length * length_scale * stem
        return Vector((r * dx, r * dy, rz * height))

    return shape, r, rz


class SkinMark(NamedTuple):
    center: Vector
    tangent: Vector
    width: float
    depth: float
    bruise: bool

    def strength(self, direction, grain, fleck):
        delta = direction - self.center
        along = delta.dot(self.tangent)
        distance = delta.length_squared + (-0.25 if self.bruise else 17) * along**2
        return math.exp(-distance / self.width**2) * max(
            0, 1 + 0.55 * grain + 0.24 * fleck
        )


def sample_damage(rng):
    roll = rng.random()
    if roll >= 0.28:
        return None
    a, z = rng.uniform(-math.pi, math.pi), rng.uniform(-0.88, 0.88)
    w = math.sqrt(1 - z * z)
    center = Vector((w * math.cos(a), w * math.sin(a), z))
    tangent = Vector((-math.sin(a), math.cos(a), 0))
    tangent = (tangent + center.cross(tangent) * rng.uniform(-2, 2)).normalized()
    return SkinMark(
        center,
        tangent,
        rng.uniform(0.065, 0.125),
        rng.uniform(0.012, 0.034),
        roll < 0.07,
    )


def weather_skin(mesh, dirs, profile, radius, rng):
    """Keep dents, discolouration and loss of gloss aligned in object space."""
    kind = profile["produce"]
    rng = random.Random(f"{kind}-{rng.getrandbits(64)}")
    offset = Vector([rng.uniform(-20, 20) for _ in range(3)])
    mark = sample_damage(rng)
    palettes = {
        "apple": ((199, 125, 61), (152, 20, 21), 0.29),
        "pear": ((151, 150, 68), (216, 193, 91), 0.47),
        "cucumber": ((29, 54, 29), (83, 106, 62), 0.39),
        "pepper": ((132, 4, 9), (186, 12, 19), 0.23),
        "eggplant": ((20, 12, 18), (55, 33, 48), 0.22),
        "lemon": ((211, 156, 15), (255, 224, 64), 0.46),
    }
    base, blush, roughness = palettes[kind]
    base, blush = Vector(base), Vector(blush)
    shade = rng.uniform(-0.23, 0.23)
    photo = Vector(profile["colour_srgb"])
    mesh.color_attributes.new(name="skin", type="FLOAT_COLOR", domain="POINT")
    rough = mesh.attributes.new("matte", "FLOAT", "POINT")
    color = mesh.color_attributes["skin"]
    for index, d in dirs.items():
        z = d.z
        a = math.atan2(d.y, d.x)
        p = d + offset
        cloud = noise.noise(p * 2.7)
        grain = noise.noise(p * 24)
        fleck = noise.noise(p * 61)
        tone = 0.52 + shade + cloud * 0.52 + grain * 0.16
        relief = 0.005 * cloud + 0.0007 * grain
        spot = 0
        if kind == "cucumber":
            # Jittered rows of bumps with pale tips.
            row = (z + 1) * 16 + 0.55 * cloud
            col = a * 15 / math.tau + 0.48 * round(row)
            cell = round(col) % 15 + 15 * round(row)
            jitter = noise.noise(Vector((cell, offset.x, offset.y)))
            u = col - round(col) + 0.4 * jitter
            v = row - round(row) + 0.34 * math.sin(cell * 13)
            bump = math.exp(-30 * u * u - 14 * v * v) * max(0, 1 + jitter)
            relief += (0.043 * bump + 0.019 * math.cos(10 * a + cloud)) * (1 - z * z)
            tone += 0.19 * math.cos(10 * a + cloud) - 0.25 * z - 0.18
            spot = min(0.7, bump**3 * 0.18) * (1 - z * z)
        elif kind == "apple":
            stripe = noise.noise(Vector((d.x * 13, d.y * 13, z * 1.7)) + offset)
            tone += 0.24 + stripe * 0.42 + d.x * 0.29 - 0.28 * z * z - 0.24 * cloud
            spot = max(0, fleck - 0.46) * 1.6
        elif kind == "lemon":
            relief += fleck * 0.006
            tone += fleck * 0.23
        elif kind == "pear":
            tone += d.x * 0.35
            relief += grain * 0.006
        rgb = base.lerp(blush, min(1, max(0, tone))).lerp(photo, 0.15)
        rgb = rgb.lerp(Vector((246, 223, 150)), min(1, spot))
        wear = 0
        if kind == "pear":
            wear = min(1, max(0, grain + fleck * 0.6 - 0.35) * 1.7)
        if mark:
            mask = mark.strength(d, grain, fleck)
            if mark.bruise:
                relief -= mark.depth * mask
                rgb *= 1 - min(0.49, mask * 0.20)
            else:
                relief -= 0.005 * mask
            wear = max(wear, min(1, mask * (0.24 if mark.bruise else 0.40)))
        rgb = rgb.lerp(Vector((145 + grain * 48, 91 + grain * 40, 44)), wear)
        matte = roughness + 0.035 * grain + 0.035 * cloud + 0.21 * wear
        cap = kind in {"eggplant", "pepper"}
        edge = (0.89 if kind == "eggplant" else 0.977) - (
            0.055 if kind == "eggplant" else 0.012
        ) * math.cos(6 * a + cloud)
        if (cap and z > edge) or (kind in {"apple", "pear"} and z > 0.995):
            rgb = Vector((83, 107, 39) if cap else (103, 69, 34)) * (
                1 + 0.48 * grain + 0.25 * cloud
            )
            matte = 0.63
            relief = 0.009 * grain
        mesh.vertices[index].co += d * (radius * relief)
        color.data[index].color = (*(max(0, min(1, c / 255)) ** 2.2 for c in rgb), 1)
        rough.data[index].value = min(1, max(0.14, matte))
    mesh.update()


def produce_material(profile):
    material, nodes, links = new_material(profile["produce"])
    shader = principled(nodes)
    skin = nodes.new("ShaderNodeAttribute")
    skin.attribute_name = "skin"
    matte = nodes.new("ShaderNodeAttribute")
    matte.attribute_name = "matte"
    links.new(matte.outputs["Fac"], shader.inputs["Roughness"])
    kind = profile["produce"]
    pores = nodes.new("ShaderNodeTexVoronoi")
    pores.inputs["Scale"].default_value = 48 if kind == "lemon" else 32
    ramp = nodes.new("ShaderNodeValToRGB")
    inner, outer = ramp.color_ramp.elements
    inner.position = 0.044
    outer.position = 0.16 if kind == "lemon" else 0.11
    links.new(pores.outputs["Distance"], ramp.inputs["Fac"])
    pore_colors = {
        "apple": (0.68, 0.45, 0.19, 1),
        "pear": (0.12, 0.061, 0.018, 1),
        "lemon": (0.68, 0.32, 0.016, 1),
    }
    color = skin.outputs["Color"]
    if kind in pore_colors:
        mix = nodes.new("ShaderNodeMixRGB")
        mix.inputs[1].default_value = pore_colors[kind]
        links.new(ramp.outputs["Color"], mix.inputs[0])
        links.new(color, mix.inputs[2])
        color = mix.outputs[0]
    links.new(color, shader.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.38
    bump.inputs["Distance"].default_value = {
        "lemon": 0.00018,
        "pear": 0.00008,
        "cucumber": 0.00009,
    }.get(kind, 0.000045)
    links.new(ramp.outputs["Color"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return material


def drop_produce(rng, inner, crate_h, n, meshes, mat, produce_name="tomato"):
    scene = bpy.context.scene
    if scene.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    rw = scene.rigidbody_world
    rw.substeps_per_frame = 20
    rw.solver_iterations = 10
    frames = 120
    rw.point_cache.frame_start = 1
    rw.point_cache.frame_end = frames
    scene.frame_start, scene.frame_end = 1, frames
    hx, hy = inner
    toms = []
    spacing = (
        0.11
        if produce_name == "tomato"
        else max(0.11, 2 * max(rz for _, _, _, rz in meshes))
    )
    nx = max(1, int((2 * hx) / spacing))
    ny = max(1, int((2 * hy) / spacing))
    per_layer = nx * ny
    for i in range(n):
        layer, k = divmod(i, per_layer)
        gx, gy = k % nx, k // nx
        x = -hx + (gx + 0.5) * (2 * hx / nx) + rng.uniform(-0.004, 0.004)
        y = -hy + (gy + 0.5) * (2 * hy / ny) + rng.uniform(-0.008, 0.008)
        z = max(0.07, spacing / 2) + layer * spacing + rng.uniform(0, 0.01)
        me, hi, r, rz = meshes[rng.randrange(len(meshes))]
        ob = link(bpy.data.objects.new(f"{produce_name}_{i + 1:03d}", me))
        ob["render_mesh"] = hi.name
        if not ob.data.materials:
            ob.data.materials.append(mat)
        ob.location = (x, y, z)
        ob.rotation_euler = Euler(
            (
                rng.uniform(0, 2 * math.pi),
                rng.uniform(0, 2 * math.pi),
                rng.uniform(0, 2 * math.pi),
            )
        )
        ob.pass_index = i + 1
        toms.append((ob, r, rz))
    for ob, r, rz in toms:
        bpy.context.view_layer.objects.active = ob
        bpy.ops.rigidbody.object_add(type="ACTIVE")
        rb = ob.rigid_body
        rb.collision_shape = "CONVEX_HULL"
        rb.mass = 0.12
        rb.friction = 0.7
        rb.restitution = 0.05
        rb.linear_damping = 0.35
        rb.angular_damping = 0.6
        rb.collision_margin = 0.0005
        rb.mesh_source = "BASE"
    for ob in scene.objects:
        # only the invisible colliders and the table collide; the visible thin crate parts do not
        if ob.name.startswith("coll_") or ob.name == "table":
            bpy.context.view_layer.objects.active = ob
            bpy.ops.rigidbody.object_add(type="PASSIVE")
            ob.rigid_body.collision_shape = "BOX"
            ob.rigid_body.friction = 0.6
            ob.rigid_body.collision_margin = 0.0005
    for f in range(1, frames + 1):
        scene.frame_set(f)
    deps = bpy.context.evaluated_depsgraph_get()
    final = {ob.name: ob.evaluated_get(deps).matrix_world.copy() for ob, _, _ in toms}
    bpy.ops.rigidbody.world_remove()
    kept, dropped = [], {}
    for ob, r, rz in toms:
        ob.matrix_world = final[ob.name]
        ob.data = bpy.data.meshes[
            ob["render_mesh"]
        ]  # settled: swap in the detailed mesh (cavity, creases)
        c = ob.matrix_world.translation
        if abs(c.x) > hx or abs(c.y) > hy or c.z > crate_h + 0.06 or c.z < 0:
            why = (
                "x"
                if abs(c.x) > hx
                else "y"
                if abs(c.y) > hy
                else "high"
                if c.z > crate_h + 0.06
                else "below"
            )
            dropped[why] = dropped.get(why, 0) + 1
            bpy.data.objects.remove(ob)
            continue
        kept.append((ob, r, rz))
    scene.frame_set(1)
    if dropped:
        print(f"[gen] removed outside the crate: {dropped}", flush=True)
    return kept


def folded_cloth(name, width, height, rng):
    """Hanging cloth: a vertical grid with soft vertical folds."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=120, y_segments=30, size=0.5)
    ph = [rng.uniform(0, 6.3) for _ in range(3)]
    fr = [rng.uniform(5, 9), rng.uniform(13, 19), rng.uniform(25, 35)]
    am = [rng.uniform(0.02, 0.04), rng.uniform(0.008, 0.016), rng.uniform(0.003, 0.006)]
    for v in bm.verts:
        x, z = v.co.x * width, (v.co.y + 0.5) * height
        y = sum(a * math.sin(f * x + q + 0.6 * z) for a, f, q in zip(am, fr, ph))
        y *= 0.5 + 0.5 * min(1.0, z / 0.4)  # folds fade where it lies on the table
        v.co = Vector((x, y, z))
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    return me


def build_room(rng):
    table = link(bpy.data.objects.new("table", box_mesh("table", (3.0, 3.0, 0.2))))
    table.location = (
        0,
        0,
        -0.1,
    )  # top surface at z = 0 (mesh centred: BOX collider is origin-centred)
    table.data.materials.append(table_material(rng))
    table.pass_index = 0
    back = link(
        bpy.data.objects.new("backdrop", folded_cloth("backdrop", 3.0, 2.0, rng))
    )
    back.location = (rng.uniform(-0.2, 0.2), rng.uniform(0.31, 0.36), 0.0)
    back.rotation_euler = (
        math.radians(rng.uniform(-6, 2)),
        0,
        math.radians(rng.uniform(-6, 6)),
    )
    back.data.materials.append(
        cloth_material(
            rng,
            (
                rng.uniform(0.006, 0.014),
                rng.uniform(0.006, 0.012),
                rng.uniform(0.006, 0.012),
                1,
            ),
        )
    )
    side = link(
        bpy.data.objects.new(
            "side_wall", box_mesh("side_wall", (0.02, 3.0, 2.0), (0, 0, 1.0))
        )
    )
    side.location = (-rng.uniform(0.9, 1.3), 0, -0.3)
    side.data.materials.append(cloth_material(rng, (0.7, 0.72, 0.75, 1)))
    return table


COOL = (
    0.36,
    0.63,
    1.0,
)  # the reference camera renders white as light blue: cold light + its white balance


def aim(ob, target):
    ob.rotation_euler = (
        (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    )


def build_lights(rng, cam_loc):
    # ceiling / room light above and slightly behind the camera
    key = bpy.data.lights.new("key", "AREA")
    key.shape = "DISK"
    key.size = rng.uniform(0.45, 0.8)
    key.energy = rng.uniform(32, 46)
    key.color = COOL
    ko = link(bpy.data.objects.new("key", key))
    ko.location = cam_loc + Vector(
        (rng.uniform(0.1, 0.5), rng.uniform(-0.3, 0.1), rng.uniform(0.3, 0.6))
    )
    aim(ko, (0, 0.05, 0.1))
    # lamp on the right, low and in front: the bright right half of the table and the glare bottom-right
    lamp = bpy.data.lights.new("lamp", "SPOT")
    lamp.energy = rng.uniform(260, 380)
    lamp.spot_size = math.radians(rng.uniform(70, 100))
    lamp.spot_blend = 0.9
    lamp.shadow_soft_size = rng.uniform(0.3, 0.5)  # broad, weak second highlight
    lamp.color = COOL
    lo = link(bpy.data.objects.new("lamp", lamp))
    lo.location = (
        rng.uniform(1.0, 1.4),
        rng.uniform(-0.8, -0.4),
        rng.uniform(0.45, 0.75),
    )
    aim(lo, (rng.uniform(0.4, 0.65), rng.uniform(-0.5, -0.25), 0))
    world = bpy.data.worlds.new("world")
    if hasattr(world, "use_nodes"):
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.35, 0.47, 0.70, 1)
    bg.inputs["Strength"].default_value = rng.uniform(0.08, 0.16)
    bpy.context.scene.world = world


def build_camera(rng, args, crate_h, crate_corners):
    """Camera around the pose fitted to the reference photos (the crate's corners matched within 3.5 px):
    55 deg field of view, 55 deg down, ~1.08 m; resampled until the whole crate is in the frame the way it is there."""
    cam = bpy.data.cameras.new("cam")
    cam.sensor_fit = "HORIZONTAL"
    co = link(bpy.data.objects.new("cam", cam))
    bpy.context.scene.camera = co
    W, H = args.width, args.height
    if args.view == "top":
        cam.angle = math.radians(args.hfov)
        half_width = max(abs(corner[0]) for corner in crate_corners)
        half_height = max(abs(corner[1]) for corner in crate_corners)
        distance = max(half_width, half_height * W / H) / math.tan(cam.angle / 2)
        co.location = (0, 0, crate_h + 1.15 * distance)
        co.rotation_euler = (0, 0, 0)
        bpy.context.view_layer.update()
        return co
    for attempt in range(80):
        cam.angle = math.radians(args.hfov + rng.uniform(-1.5, 1.5))
        pitch = math.radians(55 + rng.uniform(-3, 3))
        dist = rng.uniform(1.03, 1.15)
        yaw = math.radians(rng.uniform(-3, 3))
        target = Vector(
            (
                -0.055 + rng.uniform(-0.03, 0.03),
                -0.032 + rng.uniform(-0.03, 0.03),
                crate_h * 0.5,
            )
        )
        off = Vector((0, -math.cos(pitch) * dist, math.sin(pitch) * dist))
        off.rotate(Euler((0, 0, yaw)))
        co.location = target + off
        rot = (target - co.location).to_track_quat("-Z", "Y").to_euler()
        rot.rotate_axis("Z", math.radians(rng.uniform(-7, 7)))
        co.rotation_euler = rot
        bpy.context.view_layer.update()
        px = project(co, np.array(crate_corners), W, H)
        x0, x1, y0, y1 = px[:, 0].min(), px[:, 0].max(), px[:, 1].min(), px[:, 1].max()
        # like the reference: crate whole, top rim near the top edge, front wall above the bottom edge
        if (
            0.015 * H <= y0 <= 0.10 * H
            and 0.87 * H <= y1 <= 0.975 * H
            and x0 >= 0.2 * W
            and x1 <= 0.85 * W
        ):
            break
    print(
        f"[gen] camera after {attempt + 1} tries: crate x {x0:.0f}..{x1:.0f}, y {y0:.0f}..{y1:.0f}",
        flush=True,
    )
    return co


def build_top_layer_camera(args, crate_h, crate_corners):
    camera = bpy.data.cameras.new("top_layer")
    camera.type = "ORTHO"
    camera.sensor_fit = "HORIZONTAL"
    half_width = max(abs(corner[0]) for corner in crate_corners)
    half_height = max(abs(corner[1]) for corner in crate_corners)
    camera.ortho_scale = 2.3 * max(half_width, half_height * args.width / args.height)
    ob = link(bpy.data.objects.new("top_layer", camera))
    ob.location = (0, 0, crate_h + 1)
    bpy.context.view_layer.update()
    return ob


def setup_render(args, gpu):
    # args.exposure is set per frame in main()
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.render.resolution_x, s.render.resolution_y = args.width, args.height
    s.render.resolution_percentage = 100
    s.cycles.samples = args.samples
    s.cycles.use_denoising = True
    s.cycles.device = "GPU" if gpu else "CPU"
    s.cycles.max_bounces = 6
    s.cycles.filter_width = 1.5
    try:
        # "Standard" like a plain camera (AgX bleaches bright colours: the blue table turned grey-white)
        s.view_settings.view_transform = "Standard"
        s.view_settings.look = "None"
        s.view_settings.exposure = args.exposure
    except (TypeError, ValueError) as exc:
        print(f"[gen] Could not configure colour management: {exc}")
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_depth = "8"
    s.render.film_transparent = False


def enable_gpu(force_cpu):
    if force_cpu:
        return False
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return False
    for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
        except (RuntimeError, TypeError, ValueError) as exc:
            print(f"[gen] GPU backend {backend} unavailable: {exc}")
            continue
        devs = [d for d in prefs.devices if d.type == backend]
        if devs:
            for d in prefs.devices:
                d.use = d.type == backend
            print(f"[gen] GPU backend {backend}: {[d.name for d in devs]}")
            return True
    print("[gen] no GPU found, rendering on CPU")
    return False


def render_ids(path_exr, args):
    s = bpy.context.scene
    keep = (
        s.cycles.samples,
        s.cycles.use_denoising,
        s.cycles.filter_width,
        s.cycles.max_bounces,
        s.render.image_settings.file_format,
        s.render.image_settings.color_depth,
    )
    m, nodes, links = new_material("id_override")
    out = nodes.get("Material Output")
    for n in list(nodes):
        if n != out:
            nodes.remove(n)
    info = nodes.new("ShaderNodeObjectInfo")
    comb = nodes.new("ShaderNodeCombineXYZ")
    links.new(info.outputs["Object Index"], comb.inputs[0])
    links.new(info.outputs["Object Index"], comb.inputs[1])
    links.new(info.outputs["Object Index"], comb.inputs[2])
    em = nodes.new("ShaderNodeEmission")
    links.new(comb.outputs[0], em.inputs["Color"])
    links.new(em.outputs[0], out.inputs["Surface"])
    w = bpy.data.worlds.new("black")
    w.use_nodes = True if hasattr(w, "use_nodes") else None
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    vl = bpy.context.view_layer
    vl.material_override = m
    vl.world_override = w
    s.cycles.samples = 1
    s.cycles.use_denoising = False
    s.cycles.filter_width = 0.01
    s.cycles.max_bounces = 0
    s.render.image_settings.file_format = "OPEN_EXR"
    s.render.image_settings.color_depth = "32"
    s.render.filepath = str(path_exr)
    bpy.ops.render.render(write_still=True)
    vl.material_override = None
    vl.world_override = None
    (
        s.cycles.samples,
        s.cycles.use_denoising,
        s.cycles.filter_width,
        s.cycles.max_bounces,
        s.render.image_settings.file_format,
        s.render.image_settings.color_depth,
    ) = keep
    img = bpy.data.images.load(str(path_exr))
    W, H = img.size
    px = np.empty(W * H * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    ids = np.rint(px.reshape(H, W, 4)[::-1, :, 0]).astype(np.int32)
    ids[(ids < 0) | (ids > 65535)] = 0
    return ids.astype(np.uint16)


def project(cam_ob, pts_world, W, H):
    deps = bpy.context.evaluated_depsgraph_get()
    P = cam_ob.calc_matrix_camera(deps, x=W, y=H)
    V = cam_ob.matrix_world.inverted()
    M = np.array(P @ V)
    hom = np.c_[pts_world, np.ones(len(pts_world))] @ M.T
    ndc = hom[:, :3] / hom[:, 3:4]
    x = (ndc[:, 0] + 1) * 0.5 * W
    y = (1 - (ndc[:, 1] + 1) * 0.5) * H
    return np.c_[x, y]


def convex_hull(pts):
    pts = sorted(set(map(tuple, np.round(pts, 3))))
    if len(pts) < 3:
        return np.array(pts)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return np.array(lower[:-1] + upper[:-1])


def raster_convex(poly, W, H):
    """Boolean mask (cropped) of pixel centres inside a convex CCW polygon. Returns (mask, x0, y0)."""
    x0 = max(0, int(np.floor(poly[:, 0].min())))
    x1 = min(W, int(np.ceil(poly[:, 0].max())) + 1)
    y0 = max(0, int(np.floor(poly[:, 1].min())))
    y1 = min(H, int(np.ceil(poly[:, 1].max())) + 1)
    if x1 <= x0 or y1 <= y0:
        return np.zeros((0, 0), bool), x0, y0
    xs, ys = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    inside = np.ones_like(xs, bool)
    n = len(poly)
    # orientation-independent: all cross products share the sign of the polygon's area
    area = 0.5 * np.sum(
        poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1]
    )
    sgn = 1 if area > 0 else -1
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        inside &= sgn * ((b[0] - a[0]) * (ys - a[1]) - (b[1] - a[1]) * (xs - a[0])) >= 0
    return inside, x0, y0


def visibility(toms, cam_ob, ids, W, H, shrink_px=2.0):
    """Per tomato: amodal silhouette (convex hull of projected mesh), how much of it is
    hidden by other tomatoes and by the crate."""
    deps = bpy.context.evaluated_depsgraph_get()
    res = {}
    for ob, r, rz in toms:
        me = ob.evaluated_get(deps).data
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        mw = np.array(ob.matrix_world)
        pw = (np.c_[co.reshape(-1, 3), np.ones(len(me.vertices))] @ mw.T)[:, :3]
        hull = convex_hull(project(cam_ob, pw, W, H))
        if len(hull) < 3:
            continue
        if (
            len(hull) > 48
        ):  # a subset of a convex hull's corners is still convex: raster faster
            hull = hull[np.linspace(0, len(hull) - 1, 48).astype(int)]
        c = hull.mean(0)
        rad = np.linalg.norm(hull - c, axis=1).mean()
        inner = c + (hull - c) * max(0.0, (rad - shrink_px) / max(rad, 1e-6))
        m, x0, y0 = raster_convex(inner, W, H)
        if m.size == 0:
            continue
        sub = ids[y0 : y0 + m.shape[0], x0 : x0 + m.shape[1]][m]
        amodal = int(m.sum())
        idx = ob.pass_index
        by_crate = int((sub == CRATE_ID).sum())
        others = sub[(sub != idx) & (sub != CRATE_ID) & (sub != 0)]
        occluders = {
            int(k): int(v) for k, v in zip(*np.unique(others, return_counts=True))
        }
        res[idx] = {
            "name": ob.name,
            "amodal_area_px": amodal,
            "amodal_polygon": [
                [round(float(x), 2), round(float(y), 2)] for x, y in hull
            ],
            "visible_area_px": int((ids == idx).sum()),
            "hidden_by_tomatoes_frac": round(
                sum(occluders.values()) / max(amodal, 1), 4
            ),
            "hidden_by_crate_frac": round(by_crate / max(amodal, 1), 4),
            "occluders": occluders,
            "radius_m": round(r, 4),
            "location_m": [round(v, 4) for v in ob.matrix_world.translation],
            "rotation_quat": [round(v, 5) for v in ob.matrix_world.to_quaternion()],
        }
    return res


def physical_contacts(toms, gap=0.004):
    """Which tomatoes rest on top of which (approximate, from sphere radii)."""
    on_top = {ob.pass_index: [] for ob, _, _ in toms}
    for a, ra, _ in toms:
        for b, rb, _ in toms:
            if a is b:
                continue
            pa, pb = a.matrix_world.translation, b.matrix_world.translation
            if (pa - pb).length < ra + rb + gap and pb.z > pa.z + 0.3 * ra:
                on_top[a.pass_index].append(b.pass_index)
    return on_top


def main():
    args = parse_args()
    produce = None
    if args.produce_profile:
        produce = json.loads(args.produce_profile.read_text(encoding="utf-8"))
    produce_name = produce["produce"] if produce else "tomato"
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    nmin, nmax = (int(v) for v in args.tomatoes.split(","))
    for k in range(args.start_frame, args.start_frame + args.count):
        t0 = time.time()
        seed = args.seed * 100000 + k
        rng = random.Random(seed)
        clear_scene()
        gpu = enable_gpu(args.cpu)
        build_room(rng)
        crate, inner, crate_h, dims = build_crate(rng)
        crate_yaw = math.radians(rng.uniform(-7, 7))
        tmat = produce_material(produce) if produce else tomato_material(rng)
        if args.skins:
            sk = json.loads((Path(args.skins) / "skins.json").read_text())["skins"]
            meshes = []
            for i, entry in enumerate(sk):
                lo, hi, r, rz = produce_mesh(rng, i, entry["profile"])
                hi.materials.append(
                    skin_material(rng, (Path(args.skins) / entry["file"]).resolve(), i)
                )
                meshes.append((lo, hi, r, rz))
        else:
            meshes = []
            for i in range(14):
                lo, hi, r, rz = produce_mesh(rng, i, produce=produce)
                hi.materials.append(tmat)
                meshes.append((lo, hi, r, rz))
        toms = drop_produce(
            rng, inner, crate_h, rng.randint(nmin, nmax), meshes, tmat, produce_name
        )
        rot = Matrix.Rotation(crate_yaw, 4, "Z")
        for ob in crate + [t[0] for t in toms]:
            ob.matrix_world = rot @ ob.matrix_world
        t_phys = time.time() - t0
        L_, W_, H_ = dims
        corners = [
            list(rot @ Vector((sx * W_ / 2, sy * L_ / 2, sz)))
            for sx in (-1, 1)
            for sy in (-1, 1)
            for sz in (0, H_)
        ]
        cam = build_camera(rng, args, crate_h, corners)
        build_lights(rng, cam.location)
        args.exposure = rng.uniform(-0.2, 0.2)
        setup_render(args, gpu)
        name = f"synth_{args.seed:03d}_{k:05d}"
        d = out / name
        d.mkdir(exist_ok=True)
        s = bpy.context.scene
        if args.export_usd:
            bpy.ops.wm.usd_export(
                filepath=str(d / "scene.usdc"), export_animation=False
            )
        s.render.filepath = str(d / "render.png")
        t1 = time.time()
        bpy.ops.render.render(write_still=True)
        t_render = time.time() - t1
        t2 = time.time()
        ids = render_ids(d / "ids.exr", args)
        (d / "ids.exr").unlink(missing_ok=True)
        np.save(d / "ids.npy", ids)
        vis = visibility(toms, cam, ids, args.width, args.height)
        if args.top_layer_pass:
            top_cam = build_top_layer_camera(args, crate_h, corners)
            s.camera = top_cam
            top_ids = render_ids(d / "top_ids.exr", args)
            (d / "top_ids.exr").unlink()
            s.camera = cam
            top_vis = visibility(
                toms, top_cam, top_ids, args.width, args.height, shrink_px=0
            )
            for idx, item in vis.items():
                top = top_vis.get(idx)
                item["top_layer"] = {
                    "visible_area_px": int((top_ids == idx).sum()),
                    "hidden_by_objects_frac": top["hidden_by_tomatoes_frac"]
                    if top
                    else 1.0,
                    "hidden_by_crate_frac": top["hidden_by_crate_frac"] if top else 0.0,
                }
        on_top = physical_contacts(toms)
        for idx, v in vis.items():
            v["tomatoes_resting_on_it"] = on_top.get(idx, [])
        t_ids = time.time() - t2
        meta = {
            "frame": name,
            "produce": produce_name,
            "top_layer_pass": args.top_layer_pass,
            "seed": seed,
            "width": args.width,
            "height": args.height,
            "crate_id": CRATE_ID,
            "crate_outer_size_m": [round(v, 4) for v in dims],
            "tomatoes_in_crate": len(toms),
            "camera": {
                "view": args.view,
                "hfov_deg": round(math.degrees(cam.data.angle), 3),
                "location_m": [round(v, 4) for v in cam.location],
                "rotation_euler_rad": [round(v, 5) for v in cam.rotation_euler],
            },
            "timing_s": {
                "physics": round(t_phys, 2),
                "render": round(t_render, 2),
                "ids_and_visibility": round(t_ids, 2),
            },
            "device": "GPU" if gpu else "CPU",
            "samples": args.samples,
            "tomatoes": vis,
        }
        (d / "meta.json").write_text(json.dumps(meta, indent=1))
        print(
            f"[gen] {name}: {len(toms)} tomatoes, physics {t_phys:.1f}s, render {t_render:.1f}s, ids {t_ids:.1f}s",
            flush=True,
        )


if __name__ == "__main__":
    main()
