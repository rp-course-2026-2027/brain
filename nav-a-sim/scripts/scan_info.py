#!/usr/bin/env python3
"""Print the key fields of one LaserScan message."""

import argparse
import math
import sys
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan


def wait_for_scan(node: Node, topic: str, timeout: float) -> LaserScan | None:
    received: list[LaserScan] = []
    node.create_subscription(
        LaserScan, topic, received.append, qos_profile_sensor_data
    )
    end = time.time() + timeout
    while not received and time.time() < end:
        rclpy.spin_once(node, timeout_sec=0.1)
    return received[0] if received else None


def print_scan(topic: str, m: LaserScan) -> None:
    finite = [r for r in m.ranges if math.isfinite(r)]
    extent = ''
    if finite:
        extent = f'  (min {min(finite):.3f}, max {max(finite):.3f})'
    print(f'topic            : {topic}')
    print(f'header.frame_id  : {m.header.frame_id!r}')
    for name in ('angle_min', 'angle_max'):
        value = getattr(m, name)
        print(f'{name:17s}: {value:.4f} rad ({math.degrees(value):.1f} deg)')
    print(
        f'angle_increment  : {m.angle_increment:.6f} rad '
        f'({math.degrees(m.angle_increment):.3f} deg)'
    )
    print(f'range_min        : {m.range_min}')
    print(f'range_max        : {m.range_max}')
    print(f'len(ranges)      : {len(m.ranges)}')
    print(f'finite ranges    : {len(finite)}{extent}')
    print(f'scan_time / time_increment : {m.scan_time} / {m.time_increment}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('topic', nargs='?', default='/scan_front')
    topic: str = parser.parse_args().topic

    rclpy.init()
    node = rclpy.create_node('nav_a_scan_info')
    try:
        scan = wait_for_scan(node, topic, timeout=10.0)
        if scan is None:
            print(f'{topic}: no message within 10 s')
            return 1
        print_scan(topic, scan)
        return 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    sys.exit(main())
