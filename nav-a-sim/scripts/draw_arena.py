#!/usr/bin/env python3
"""Draw a top view of a Gazebo world at lidar height."""

import argparse
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.axes import Axes  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

Point = tuple[float, float]

LIDAR_Z = 0.051  # m above the floor
LABELLED = ('table', 'bin', 'box', 'pillar')
ROBOT_BOX = [
    (-0.286, -0.178),
    (0.284, -0.178),
    (0.284, 0.178),
    (-0.286, 0.178),
]


def pose_of(element: ET.Element) -> list[float]:
    pose = element.find('pose')
    if pose is None or pose.text is None:
        return [0.0] * 6
    return [float(v) for v in pose.text.split()]


def rotate(x: float, y: float, yaw: float) -> Point:
    c, s = math.cos(yaw), math.sin(yaw)
    return c * x - s * y, s * x + c * y


def box_corners(
    link_pose: list[float], model_pose: list[float], sx: float, sy: float
) -> list[Point]:
    lx, ly, _, _, _, lyaw = link_pose
    mx, my, _, _, _, myaw = model_pose
    corners = []
    for cx, cy in [
        (-sx / 2, -sy / 2),
        (sx / 2, -sy / 2),
        (sx / 2, sy / 2),
        (-sx / 2, sy / 2),
    ]:
        dx, dy = rotate(cx, cy, lyaw)
        wx, wy = rotate(lx + dx, ly + dy, myaw)
        corners.append((mx + wx, my + wy))
    return corners


def draw_model(ax: Axes, model: ET.Element) -> None:
    model_pose = pose_of(model)
    for link in model.findall('link'):
        size = link.find('collision/geometry/box/size')
        if size is None or size.text is None:
            continue
        sx, sy, sz = (float(v) for v in size.text.split())
        link_pose = pose_of(link)
        lz = link_pose[2]
        visible = lz - sz / 2 <= LIDAR_Z <= lz + sz / 2
        ax.add_patch(
            Polygon(
                box_corners(link_pose, model_pose, sx, sy),
                closed=True,
                facecolor='black' if visible else 'none',
                edgecolor='black' if visible else '0.6',
                linestyle='-' if visible else '--',
                lw=0.8,
            )
        )

    name = model.get('name', '')
    has_box = model.find('link/collision/geometry/box') is not None
    if has_box and name.startswith(LABELLED):
        ax.annotate(
            name,
            (model_pose[0], model_pose[1]),
            fontsize=7,
            ha='center',
            va='center',
            xytext=(0, -14),
            textcoords='offset points',
            color='tab:blue',
        )


def draw_path(ax: Axes, csv: Path) -> None:
    xs: list[float] = []
    ys: list[float] = []
    for line in csv.read_text().splitlines():
        x, y = line.split(',')[:2]
        xs.append(float(x))
        ys.append(float(y))
    ax.plot(xs, ys, '-', color='tab:red', lw=1.2, label='robot path (odom)')
    ax.plot(xs[0], ys[0], 'o', color='tab:green', label='start')
    ax.plot(xs[-1], ys[-1], 'x', color='tab:red', label='end')
    ax.legend(loc='upper left', fontsize=8)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('world', type=Path, help='SDF .world file')
    parser.add_argument('out', type=Path, help='output .png')
    parser.add_argument(
        'path_csv', nargs='?', type=Path, help='robot path, lines "x,y[,yaw]"'
    )
    args = parser.parse_args()

    root = ET.parse(args.world).getroot()
    fig, ax = plt.subplots(figsize=(7, 8.5))
    for model in root.iter('model'):
        draw_model(ax, model)
    if args.path_csv:
        draw_path(ax, args.path_csv)

    ax.add_patch(
        Polygon(ROBOT_BOX, closed=True, facecolor='tab:orange', alpha=0.5)
    )
    ax.annotate(
        'robot\n(spawn 0,0)', (0, 0), fontsize=7, ha='center', va='center'
    )
    ax.set_aspect('equal')
    ax.set_xlim(-3.6, 4.6)
    ax.set_ylim(-4.6, 4.6)
    ax.grid(True, lw=0.3)
    ax.set_xlabel('x [m]')
    ax.set_ylabel('y [m]')
    ax.set_title(
        f'Top view at lidar height (z = {LIDAR_Z} m)\n'
        'filled = seen by the lidars, dashed = above the scan plane'
    )
    fig.tight_layout()
    fig.savefig(args.out, dpi=110)
    print('wrote', args.out)


if __name__ == '__main__':
    main()
