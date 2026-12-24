"""Measure visibility from an instance image and fitted ellipsoid proxies."""

import cv2
import numpy as np


def camera_occlusion(points, camera, ids, object_id, crate_id):
    height, width = ids.shape
    homogeneous = np.column_stack((points, np.ones(len(points))))
    clip = homogeneous @ camera
    image = (clip[:, :2] / clip[:, 3:4] * [0.5, -0.5] + 0.5) * [width, height]
    hull = cv2.convexHull(image.astype(np.float32)).reshape(-1, 2)
    mask = np.zeros_like(ids, dtype=np.uint8)
    cv2.fillConvexPoly(mask, np.rint(hull * 256).astype(np.int32), 1, shift=8)
    covered = ids[mask != 0]
    area = max(len(covered), 1)
    return {
        "amodal_polygon": hull.round(2).tolist(),
        "hidden_by_tomatoes_frac": float(
            np.count_nonzero(
                (covered != 0) & (covered != crate_id) & (covered != object_id)
            )
            / area
        ),
        "hidden_by_crate_frac": float(np.count_nonzero(covered == crate_id) / area),
    }


def vertical_occlusion(ellipsoids, bounds, resolution=384):
    """Compare upper surfaces on a grid of vertical rays."""
    domain = np.linspace(-1, 1, resolution)
    x, y = np.meshgrid(domain * bounds[0], domain * bounds[1])
    top_height = np.full(x.shape, -np.inf)
    top_id = np.zeros(x.shape, dtype=np.uint16)
    footprints = {}
    for object_id, centre, axes in ellipsoids:
        inverse = np.linalg.inv(axes.T @ axes)
        dx, dy = x - centre[0], y - centre[1]
        a = inverse[2, 2]
        b = dx * inverse[0, 2] + dy * inverse[1, 2]
        c = (
            dx**2 * inverse[0, 0]
            + 2 * dx * dy * inverse[0, 1]
            + dy**2 * inverse[1, 1]
            - 1
        )
        discriminant = b**2 - a * c
        footprint = discriminant >= 0
        height = centre[2] + (np.sqrt(np.maximum(discriminant, 0)) - b) / a
        higher = footprint & (height > top_height)
        top_height[higher] = height[higher]
        top_id[higher] = object_id
        footprints[object_id] = np.count_nonzero(footprint)

    visible = np.bincount(top_id.ravel(), minlength=max(footprints, default=0) + 1)
    return {
        object_id: {
            "visible_area_px": int(visible[object_id]),
            "hidden_by_objects_frac": 1 - int(visible[object_id]) / max(area, 1),
            "hidden_by_crate_frac": 0.0,
        }
        for object_id, area in footprints.items()
    }
