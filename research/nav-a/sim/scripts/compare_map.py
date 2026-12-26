#!/usr/bin/env python3
"""Measure how far the walls of a saved map are from the real walls in the world file.

Only for a map that starts at the spawn point (0, 0, 0). The world must consist
of boxes, like nav_a_arena.world.
"""
import argparse
import math
import os
import xml.etree.ElementTree as ET

import numpy as np
import yaml

LIDAR_HEIGHT = 0.051  # m above the floor


def pose_of(element):
    return [float(v) for v in (element.findtext('pose') or '0 0 0 0 0 0').split()]


def read_boxes(world_file):
    """Return (x, y, yaw, size_x, size_y) of all boxes at the height of the lidars."""
    boxes = []
    for model in ET.parse(world_file).getroot().iter('model'):
        mx, my, mz, _, _, yaw = pose_of(model)
        for link in model.findall('link'):
            lx, ly, lz, *_ = pose_of(link)
            for size in link.findall('collision/geometry/box/size'):
                sx, sy, sz = (float(v) for v in size.text.split())
                if abs(LIDAR_HEIGHT - mz - lz) <= sz / 2:
                    boxes.append((mx + math.cos(yaw) * lx - math.sin(yaw) * ly,
                                  my + math.sin(yaw) * lx + math.cos(yaw) * ly, yaw, sx, sy))
    return boxes


def read_map(yaml_file):
    """Return the centers of the occupied cells as an (n, 2) array in m."""
    with open(yaml_file) as f:
        info = yaml.safe_load(f)
    with open(os.path.join(os.path.dirname(yaml_file), os.path.basename(info['image'])), 'rb') as f:
        data = f.read()
    fields, pos = [], 0
    while len(fields) < 4:
        end = data.index(b'\n', pos)
        fields += data[pos:end].split(b'#')[0].split()
        pos = end + 1
    width, height = int(fields[1]), int(fields[2])
    image = np.frombuffer(data, np.uint8, width * height, pos).reshape(height, width)
    row, col = np.nonzero((255 - image) / 255 > info['occupied_thresh'])
    x0, y0, _ = info['origin']
    return np.column_stack([x0 + (col + 0.5) * info['resolution'],
                            y0 + (height - row - 0.5) * info['resolution']])


def distance_to_side(points, box):
    x, y, yaw, sx, sy = box
    dx, dy = points[:, 0] - x, points[:, 1] - y
    qx = np.abs(math.cos(yaw) * dx + math.sin(yaw) * dy) - sx / 2
    qy = np.abs(-math.sin(yaw) * dx + math.cos(yaw) * dy) - sy / 2
    outside = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
    return np.where((qx < 0) & (qy < 0), np.minimum(-qx, -qy), outside)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('map', help='.yaml file of the map')
    parser.add_argument('world', help='.world file')
    args = parser.parse_args()

    boxes, points = read_boxes(args.world), read_map(args.map)
    error = 100 * np.min([distance_to_side(points, box) for box in boxes], axis=0)
    print(f'{len(points)} occupied cells, {len(boxes)} boxes at lidar height')
    print(f'wall error: median {np.median(error):.1f} cm, mean {error.mean():.1f} cm, '
          f'95 % below {np.percentile(error, 95):.1f} cm, worst {error.max():.1f} cm')


if __name__ == '__main__':
    main()
