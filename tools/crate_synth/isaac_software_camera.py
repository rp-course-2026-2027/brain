"""Render an RGB image and matching object IDs from the settled Isaac scene."""

import numpy as np


def render_camera(width, height, camera_to_world, intrinsics, boxes, objects):
    x = (2 * (np.arange(width) + 0.5) / width - 1) / intrinsics[0]
    y = (1 - 2 * (np.arange(height) + 0.5) / height) / intrinsics[1]
    xx, yy = np.meshgrid(x, y)
    directions = np.stack((xx, yy, -np.ones_like(xx)), axis=-1)
    directions = directions @ camera_to_world[:3, :3]
    origin = camera_to_world[3, :3]
    depth = np.full((height, width), np.inf)
    ids = np.zeros((height, width), dtype=np.uint16)
    rgb = np.broadcast_to([0.24, 0.27, 0.29], (height, width, 3)).copy()
    light = np.array([-0.42, -0.51, 0.75])
    light /= np.linalg.norm(light)
    fill = np.array([0.72, 0.12, 0.68])
    fill /= np.linalg.norm(fill)

    def paint(hit, distance, normals, colour, object_id):
        depth[hit] = distance[hit]
        ids[hit] = object_id
        normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
        light_strength = (
            0.31
            + 0.60 * np.maximum(normals @ light, 0)
            + 0.22 * np.maximum(normals @ fill, 0)
        )
        rgb[hit] = light_strength[:, None] * colour

    safe_directions = np.where(np.abs(directions) < 1e-12, 1e-12, directions)
    for centre, size, colour, object_id in boxes:
        half = np.asarray(size) / 2
        a = (centre - half - origin) / safe_directions
        b = (centre + half - origin) / safe_directions
        near = np.minimum(a, b)
        distance = near.max(axis=-1)
        far = np.maximum(a, b).min(axis=-1)
        hit = (distance >= 0.01) & (distance <= far) & (distance < depth)
        faces = near[hit].argmax(axis=-1)
        normals = -np.eye(3)[faces] * np.sign(directions[hit])
        paint(hit, distance, normals, colour, object_id)

    for centre, axes, colour, object_id in objects:
        inverse = np.linalg.inv(axes)
        local_direction = directions @ inverse
        local_origin = (origin - centre) @ inverse
        a = np.sum(local_direction**2, axis=-1)
        b = local_direction @ local_origin
        c = local_origin @ local_origin - 1
        discriminant = b**2 - a * c
        distance = (-b - np.sqrt(np.maximum(discriminant, 0))) / a
        hit = (discriminant >= 0) & (distance >= 0.01) & (distance < depth)
        normals = (
            local_origin + distance[hit, None] * local_direction[hit]
        ) @ inverse.T
        paint(hit, distance, normals, colour, object_id)

    srgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)
    return np.rint(srgb.clip(0, 1) * 255).astype(np.uint8), ids
