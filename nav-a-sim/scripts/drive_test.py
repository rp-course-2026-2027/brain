#!/usr/bin/env python3
"""Drive with a constant cmd_vel, then report the change of /odom."""

import argparse
import math
import sys
import time
from typing import NamedTuple

import rclpy
from geometry_msgs.msg import Quaternion, Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock


class Pose2D(NamedTuple):
    x: float
    y: float
    yaw: float


def yaw_of(q: Quaternion) -> float:
    return math.atan2(
        2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
    )


class DriveTest(Node):
    def __init__(self) -> None:
        super().__init__('nav_a_drive_test')
        self.odom: Odometry | None = None
        self.odom_count = 0
        self.sim_time: float | None = None
        self.create_subscription(Odometry, '/odom', self._on_odom, 10)
        self.create_subscription(
            Clock, '/clock', self._on_clock, qos_profile_sensor_data
        )
        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)

    def _on_odom(self, msg: Odometry) -> None:
        self.odom = msg
        self.odom_count += 1

    def _on_clock(self, msg: Clock) -> None:
        self.sim_time = msg.clock.sec + msg.clock.nanosec * 1e-9

    def spin_for(self, wall_seconds: float) -> None:
        end = time.time() + wall_seconds
        while time.time() < end:
            rclpy.spin_once(self, timeout_sec=0.02)

    def wait_for_data(self, timeout: float) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            self.spin_for(0.5)
            if self.sim_time is not None and self.odom is not None:
                return True
        return False

    def pose(self) -> Pose2D | None:
        if self.odom is None:
            return None
        p = self.odom.pose.pose
        return Pose2D(p.position.x, p.position.y, yaw_of(p.orientation))


def drive(
    node: DriveTest, cmd: Twist, duration: float, label: str
) -> tuple[float, float]:
    """Publish cmd for duration s of sim time; return (sim, wall) elapsed."""
    assert node.sim_time is not None
    t0_sim, t0_wall = node.sim_time, time.time()
    while node.sim_time - t0_sim < duration:
        node.cmd_pub.publish(cmd)
        node.spin_for(0.05)
        if time.time() - t0_wall > duration * 20:
            print(f'[{label}] ERROR: sim time is not advancing fast enough')
            break
    elapsed = (node.sim_time - t0_sim, time.time() - t0_wall)
    for _ in range(10):
        node.cmd_pub.publish(Twist())
        node.spin_for(0.05)
    node.spin_for(1.0)
    return elapsed


def report(
    label: str, p0: Pose2D, p1: Pose2D, expected: tuple[float, float, float]
) -> None:
    dx, dy = p1.x - p0.x, p1.y - p0.y
    dyaw = math.atan2(math.sin(p1.yaw - p0.yaw), math.cos(p1.yaw - p0.yaw))
    c, s = math.cos(-p0.yaw), math.sin(-p0.yaw)
    forward, left = c * dx - s * dy, s * dx + c * dy
    ex, ey, eyaw = expected
    print(
        f'[{label}] RESULT: d_odom(world) x={dx:+.3f} y={dy:+.3f} | '
        f'd(robot frame) fwd={forward:+.3f} left={left:+.3f} | '
        f'dyaw={dyaw:+.3f} rad ({math.degrees(dyaw):+.1f} deg) | '
        f'expected ~{ex:+.2f}/{ey:+.2f}/{eyaw:+.2f}'
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vx', type=float, help='m/s')
    parser.add_argument('vy', type=float, help='m/s')
    parser.add_argument('wz', type=float, help='rad/s')
    parser.add_argument(
        'duration',
        nargs='?',
        type=float,
        default=3.0,
        help='s of sim time (default 3.0)',
    )
    parser.add_argument('label', nargs='?', default='drive')
    args = parser.parse_args()
    label: str = args.label

    rclpy.init()
    node = DriveTest()
    try:
        node.wait_for_data(timeout=10.0)
        if node.sim_time is None:
            print(f'[{label}] ERROR: no /clock received')
            return 2
        p0 = node.pose()
        print(
            f'[{label}] odom before: {p0}  '
            f'(odom msgs so far: {node.odom_count})'
        )

        cmd = Twist()
        cmd.linear.x, cmd.linear.y, cmd.angular.z = args.vx, args.vy, args.wz
        sim_s, wall_s = drive(node, cmd, args.duration, label)
        p1 = node.pose()
        print(
            f'[{label}] cmd: vx={args.vx} vy={args.vy} wz={args.wz} '
            f'for {sim_s:.2f} s sim / {wall_s:.2f} s wall'
        )
        print(f'[{label}] odom after:  {p1}')
        if p0 is None or p1 is None:
            print(f'[{label}] RESULT: no /odom -> cannot evaluate')
            return 1
        expected = (
            args.vx * args.duration,
            args.vy * args.duration,
            args.wz * args.duration,
        )
        report(label, p0, p1, expected)
        return 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    sys.exit(main())
