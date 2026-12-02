#!/usr/bin/env python3
"""Summarise a recorded bag and optionally write the odometry path."""

import argparse
import math
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


class Pose2D(NamedTuple):
    x: float
    y: float
    yaw: float


def yaw_from_quaternion(x: float, y: float, z: float, w: float) -> float:
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def wrap_angle(angle: float) -> float:
    return math.atan2(math.sin(angle), math.cos(angle))


def open_bag(uri: str) -> rosbag2_py.SequentialReader:
    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(uri=uri, storage_id='sqlite3'),
        rosbag2_py.ConverterOptions('cdr', 'cdr'),
    )
    return reader


def print_path_stats(path: list[Pose2D]) -> None:
    steps = list(zip(path, path[1:], strict=False))
    length = sum(math.hypot(b.x - a.x, b.y - a.y) for a, b in steps)
    rotation = sum(abs(wrap_angle(b.yaw - a.yaw)) for a, b in steps)
    start, end = path[0], path[-1]
    gap = math.hypot(end.x - start.x, end.y - start.y)
    xs = [p.x for p in path]
    ys = [p.y for p in path]
    print(
        f'  odom: path length {length:.2f} m, '
        f'total rotation {math.degrees(rotation):.0f} deg'
    )
    print(
        f'  odom: start ({start.x:+.3f}, {start.y:+.3f}, {start.yaw:+.3f})'
        f'  end ({end.x:+.3f}, {end.y:+.3f}, {end.yaw:+.3f})'
        f'  start-end distance {gap:.3f} m'
    )
    print(
        f'  odom: x range {min(xs):+.2f} .. {max(xs):+.2f}, '
        f'y range {min(ys):+.2f} .. {max(ys):+.2f}'
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bag', help='bag directory')
    parser.add_argument(
        'path_csv',
        nargs='?',
        type=Path,
        help='write the /odom path as "x,y,yaw" lines',
    )
    args = parser.parse_args()

    reader = open_bag(args.bag)
    types = {t.name: t.type for t in reader.get_all_topics_and_types()}
    count: defaultdict[str, int] = defaultdict(int)
    first: dict[str, int] = {}
    last: dict[str, int] = {}
    path: list[Pose2D] = []
    valid_rays: defaultdict[str, list[int]] = defaultdict(list)

    while reader.has_next():
        topic, data, stamp = reader.read_next()
        count[topic] += 1
        first.setdefault(topic, stamp)
        last[topic] = stamp
        if topic == '/odom':
            msg = deserialize_message(data, get_message(types[topic]))
            p, q = msg.pose.pose.position, msg.pose.pose.orientation
            path.append(
                Pose2D(p.x, p.y, yaw_from_quaternion(q.x, q.y, q.z, q.w))
            )
        elif topic.startswith('/scan'):
            msg = deserialize_message(data, get_message(types[topic]))
            valid_rays[topic].append(
                sum(1 for r in msg.ranges if math.isfinite(r))
            )

    print(f'bag: {args.bag}')
    for topic in sorted(count):
        duration = (last[topic] - first[topic]) * 1e-9
        rate = (count[topic] - 1) / duration if duration > 0 else 0.0
        print(
            f'  {topic:12s} {types[topic]:28s} '
            f'{count[topic]:6d} msgs  {rate:6.2f} Hz'
        )
    for topic, hits in sorted(valid_rays.items()):
        sparse = sum(1 for h in hits if h < 100)
        print(
            f'  {topic}: valid rays per scan min {min(hits)} / '
            f'mean {sum(hits) / len(hits):.0f} / max {max(hits)}, '
            f'scans with < 100 valid rays: {sparse}'
        )

    if not path:
        return
    print_path_stats(path)
    if args.path_csv:
        with args.path_csv.open('w') as f:
            for p in path:
                f.write(f'{p.x:.4f},{p.y:.4f},{p.yaw:.4f}\n')
        print(f'  path written to {args.path_csv}')


if __name__ == '__main__':
    main()
