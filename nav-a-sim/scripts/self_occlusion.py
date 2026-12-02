#!/usr/bin/env python3
"""Find lidar rays that hit the robot itself (run in an empty world)."""

import argparse
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

TOPICS = ('/scan_front', '/scan_rear')
LASER_POSE = {  # in base_link: x, y, yaw
    '/scan_front': (0.30, 0.0, 0.0),
    '/scan_rear': (-0.30, 0.0, math.pi),
}
COLORS = {'/scan_front': 'tab:red', '/scan_rear': 'tab:green'}
HIT_SHARE = 0.9
TIMEOUT = 60.0  # s


@dataclass
class Occlusion:
    angle_from: float  # rad
    angle_to: float  # rad
    range_min: float  # m
    range_max: float  # m
    rays: int


@dataclass
class Result:
    occlusions: list[Occlusion]
    last_scan: LaserScan


def intervals(mask: list[bool]) -> list[tuple[int, int]]:
    """Return (first, last) index of every run of True values."""
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for i, value in enumerate([*mask, False]):
        if value and start is None:
            start = i
        elif not value and start is not None:
            runs.append((start, i - 1))
            start = None
    return runs


def collect(node: Node, n: int) -> dict[str, list[LaserScan]]:
    scans: dict[str, list[LaserScan]] = {t: [] for t in TOPICS}
    for topic in TOPICS:
        node.create_subscription(
            LaserScan, topic, scans[topic].append, qos_profile_sensor_data
        )
    end = time.time() + TIMEOUT
    while time.time() < end and any(len(v) < n for v in scans.values()):
        rclpy.spin_once(node, timeout_sec=0.1)
    return {t: v[:n] for t, v in scans.items()}


def analyse(topic: str, msgs: list[LaserScan]) -> Result:
    first = msgs[0]
    n_rays = len(first.ranges)
    hits = [0] * n_rays
    r_min = [math.inf] * n_rays
    r_max = [0.0] * n_rays
    for m in msgs:
        for i, r in enumerate(m.ranges):
            if math.isfinite(r) and m.range_min <= r <= m.range_max:
                hits[i] += 1
                r_min[i] = min(r_min[i], r)
                r_max[i] = max(r_max[i], r)

    threshold = HIT_SHARE * len(msgs)
    mask = [h >= threshold for h in hits]
    flaky = sum(1 for h in hits if 0 < h < threshold)
    occluded = sum(mask)
    print(
        f'\n{topic}  ({len(msgs)} scans, {n_rays} rays, '
        f'frame {first.header.frame_id})'
    )
    print(
        f'  occluded rays: {occluded} of {n_rays} '
        f'({100.0 * occluded / n_rays:.1f} %), '
        f'rays hit only sometimes: {flaky}'
    )

    occlusions = []
    for a, b in intervals(mask):
        occ = Occlusion(
            angle_from=first.angle_min + a * first.angle_increment,
            angle_to=first.angle_min + b * first.angle_increment,
            range_min=min(r_min[a : b + 1]),
            range_max=max(r_max[a : b + 1]),
            rays=b - a + 1,
        )
        occlusions.append(occ)
        print(
            f'  {math.degrees(occ.angle_from):+7.1f} .. '
            f'{math.degrees(occ.angle_to):+7.1f} deg  '
            f'({occ.angle_from:+.3f} .. {occ.angle_to:+.3f} rad)  '
            f'{occ.rays:3d} rays  '
            f'range {occ.range_min:.3f} .. {occ.range_max:.3f} m'
        )
    return Result(occlusions, msgs[-1])


def plot(results: dict[str, Result], out_png: Path) -> None:
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Rectangle, Wedge

    fig, ax = plt.subplots(figsize=(7, 5))
    ax.add_patch(
        Rectangle(
            (-0.286, -0.178),
            0.570,
            0.356,
            facecolor='0.85',
            edgecolor='0.4',
            label='base collision box',
        )
    )
    for wx in (0.228, -0.228):
        for wy in (0.158, -0.158):
            ax.add_patch(
                Polygon(
                    [
                        (wx - 0.0475, wy - 0.024),
                        (wx + 0.0475, wy - 0.024),
                        (wx + 0.0475, wy + 0.024),
                        (wx - 0.0475, wy + 0.024),
                    ],
                    closed=True,
                    facecolor='0.6',
                )
            )

    for topic, result in results.items():
        lx, ly, lyaw = LASER_POSE[topic]
        color = COLORS[topic]
        for occ in result.occlusions:
            ax.add_patch(
                Wedge(
                    (lx, ly),
                    0.6,
                    math.degrees(lyaw + occ.angle_from),
                    math.degrees(lyaw + occ.angle_to),
                    facecolor=color,
                    alpha=0.15,
                )
            )
        scan = result.last_scan
        xs: list[float] = []
        ys: list[float] = []
        for i, r in enumerate(scan.ranges):
            if math.isfinite(r):
                angle = lyaw + scan.angle_min + i * scan.angle_increment
                xs.append(lx + r * math.cos(angle))
                ys.append(ly + r * math.sin(angle))
        ax.plot(xs, ys, '.', ms=3, color=color, label=f'{topic} self-hits')
        ax.plot(lx, ly, 'o', color=color)

    ax.set_aspect('equal')
    ax.set_xlim(-0.75, 0.75)
    ax.set_ylim(-0.5, 0.5)
    ax.grid(True, lw=0.3)
    ax.legend(fontsize=8, loc='upper right')
    ax.set_xlabel('x in base_link [m]')
    ax.set_ylabel('y in base_link [m]')
    ax.set_title(
        'Self-occlusion in an empty world (shaded = occluded angle ranges)'
    )
    fig.tight_layout()
    fig.savefig(out_png, dpi=110)
    print('\nwrote', out_png)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n_scans', nargs='?', type=int, default=50)
    parser.add_argument('out_png', nargs='?', type=Path)
    args = parser.parse_args()

    rclpy.init()
    node = rclpy.create_node('nav_a_self_occlusion')
    try:
        scans = collect(node, args.n_scans)
    finally:
        node.destroy_node()
        rclpy.shutdown()

    results: dict[str, Result] = {}
    for topic, msgs in scans.items():
        if not msgs:
            print(f'{topic}: no data')
            continue
        results[topic] = analyse(topic, msgs)
    if args.out_png and results:
        plot(results, args.out_png)
    return 0 if results else 1


if __name__ == '__main__':
    sys.exit(main())
