#!/usr/bin/env python3
"""Measure per-ray range noise while the robot stands still."""

import argparse
import math
import statistics
import sys
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

MIN_RANGE = 0.3  # m, excludes hits on the robot itself
TIMEOUT = 30.0  # s


def collect(node: Node, topic: str, n: int) -> list[LaserScan]:
    scans: list[LaserScan] = []
    node.create_subscription(
        LaserScan, topic, scans.append, qos_profile_sensor_data
    )
    end = time.time() + TIMEOUT
    while len(scans) < n and time.time() < end:
        rclpy.spin_once(node, timeout_sec=0.1)
    return scans


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('topic', nargs='?', default='/scan_front')
    parser.add_argument(
        'n',
        nargs='?',
        type=int,
        default=50,
        help='number of scans (default 50)',
    )
    args = parser.parse_args()

    rclpy.init()
    node = rclpy.create_node('nav_a_scan_noise')
    try:
        scans = collect(node, args.topic, args.n)
    finally:
        node.destroy_node()
        rclpy.shutdown()
    if not scans:
        print(f'{args.topic}: no messages within {TIMEOUT:.0f} s')
        return 1

    stds: list[float] = []
    means: list[float] = []
    for i in range(len(scans[0].ranges)):
        values = [s.ranges[i] for s in scans]
        if all(math.isfinite(v) and v > MIN_RANGE for v in values):
            stds.append(statistics.pstdev(values))
            means.append(statistics.mean(values))
    if not stds:
        print(f'{args.topic}: no ray saw a target in every scan')
        return 1

    stds.sort()
    p5, p95 = stds[len(stds) // 20], stds[len(stds) * 19 // 20]
    print(
        f'{args.topic}: {len(scans)} scans, {len(stds)} rays used, '
        f'range {min(means):.2f}..{max(means):.2f} m'
    )
    print(
        f'  per-ray std dev: median {statistics.median(stds):.4f} m, '
        f'5%..95% {p5:.4f}..{p95:.4f} m'
    )
    return 0


if __name__ == '__main__':
    sys.exit(main())
