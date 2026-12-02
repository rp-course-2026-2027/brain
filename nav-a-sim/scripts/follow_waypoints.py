#!/usr/bin/env python3
"""Drive a fixed route through (x, y, yaw) waypoints using /odom."""

import argparse
import math
import sys
import time
from dataclasses import dataclass
from typing import NamedTuple

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry

PI = math.pi
POS_TOL = 0.03  # m
YAW_TOL = 0.03  # rad
K_POS = 1.5
K_YAW = 2.0
ACC_MAX = 0.6  # m/s^2, rad/s^2


class Pose2D(NamedTuple):
    x: float
    y: float
    yaw: float


@dataclass(frozen=True)
class Route:
    v_max: float
    w_max: float
    points: list[Pose2D]


ROUTES: dict[str, Route] = {
    'loop': Route(
        v_max=0.40,
        w_max=0.7,
        points=[
            Pose2D(1.6, 0.0, 0.0),
            Pose2D(1.6, 0.0, PI / 2),
            Pose2D(1.6, 2.4, PI / 2),
            Pose2D(1.6, 2.4, PI),
            Pose2D(-1.5, 2.4, PI),
            Pose2D(-1.5, 2.4, -PI / 2),
            Pose2D(-1.5, -2.4, -PI / 2),
            Pose2D(-1.5, -2.4, 0.0),
            Pose2D(1.6, -2.4, 0.0),
            Pose2D(1.6, -2.4, PI / 2),
            Pose2D(1.6, 0.0, PI / 2),
            Pose2D(1.6, 0.0, PI),
            Pose2D(0.0, 0.0, PI),
            Pose2D(0.0, 0.0, PI / 2),
            Pose2D(0.0, 0.0, 0.0),
        ],
    ),
    'strafe': Route(
        v_max=0.25,
        w_max=0.6,
        points=[
            Pose2D(0.0, -1.2, 0.0),
            Pose2D(0.0, -1.2, PI / 2),
            Pose2D(-0.9, -1.2, PI / 2),
            Pose2D(0.9, -0.4, PI),
            Pose2D(0.9, 0.2, PI),
            Pose2D(0.9, 0.2, PI / 2),
            Pose2D(0.0, 0.0, 0.0),
            Pose2D(0.0, 0.0, PI / 2),
            Pose2D(0.0, 0.0, PI),
            Pose2D(0.0, 0.0, -PI / 2),
            Pose2D(0.0, 0.0, 0.0),
        ],
    ),
}


def wrap(angle: float) -> float:
    return math.atan2(math.sin(angle), math.cos(angle))


def clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


class Follower:
    def __init__(self) -> None:
        self.node = rclpy.create_node('nav_a_follow_waypoints')
        self.pose: Pose2D | None = None
        self.cmd: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.node.create_subscription(Odometry, '/odom', self._on_odom, 10)
        self.cmd_pub = self.node.create_publisher(Twist, '/cmd_vel', 10)

    def _on_odom(self, msg: Odometry) -> None:
        p = msg.pose.pose
        q = p.orientation
        yaw = math.atan2(
            2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z)
        )
        self.pose = Pose2D(p.position.x, p.position.y, yaw)

    def wait_for_odom(self, timeout: float) -> Pose2D | None:
        end = time.time() + timeout
        while self.pose is None and time.time() < end:
            rclpy.spin_once(self.node, timeout_sec=0.1)
        return self.pose

    def send(self, vx: float, vy: float, wz: float, dt: float) -> None:
        out: list[float] = []
        for old, new in zip(self.cmd, (vx, vy, wz), strict=True):
            # braking is not limited, otherwise the robot overshoots
            if abs(new) <= abs(old) and new * old >= 0:
                out.append(new)
            else:
                out.append(old + clamp(new - old, ACC_MAX * dt))
        self.cmd = (out[0], out[1], out[2])
        msg = Twist()
        msg.linear.x, msg.linear.y, msg.angular.z = self.cmd
        self.cmd_pub.publish(msg)

    def go(
        self, target: Pose2D, v_max: float, w_max: float, timeout: float = 40.0
    ) -> float | None:
        """Drive to target; return the time it took, or None on timeout."""
        t0 = last = time.time()
        while time.time() - t0 < timeout:
            rclpy.spin_once(self.node, timeout_sec=0.05)
            now = time.time()
            dt, last = now - last, now
            assert self.pose is not None
            x, y, yaw = self.pose
            ex, ey = target.x - x, target.y - y
            eyaw = wrap(target.yaw - yaw)
            dist = math.hypot(ex, ey)
            if dist < POS_TOL and abs(eyaw) < YAW_TOL:
                return now - t0
            v = min(v_max, K_POS * dist)
            vx_w, vy_w = (
                (v * ex / dist, v * ey / dist) if dist > 1e-6 else (0.0, 0.0)
            )
            vx = math.cos(yaw) * vx_w + math.sin(yaw) * vy_w
            vy = -math.sin(yaw) * vx_w + math.cos(yaw) * vy_w
            self.send(vx, vy, clamp(K_YAW * eyaw, w_max), dt)
        return None

    def stop(self) -> None:
        for _ in range(20):
            self.send(0.0, 0.0, 0.0, 0.05)
            rclpy.spin_once(self.node, timeout_sec=0.05)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        'route', nargs='?', default='loop', choices=sorted(ROUTES)
    )
    route = ROUTES[parser.parse_args().route]

    rclpy.init()
    follower = Follower()
    try:
        start = follower.wait_for_odom(timeout=10.0)
        if start is None:
            print('no /odom')
            return 1
        print(
            f'start pose: x={start.x:+.3f} y={start.y:+.3f} '
            f'yaw={start.yaw:+.3f}'
        )
        t_start = time.time()
        for i, wp in enumerate(route.points):
            took = follower.go(wp, route.v_max, route.w_max)
            assert follower.pose is not None
            x, y, yaw = follower.pose
            status = f'{took:5.1f} s' if took is not None else 'TIMEOUT'
            print(
                f'wp {i:2d} {wp.x:+5.2f} {wp.y:+5.2f} {wp.yaw:+5.2f} '
                f'-> reached in {status}  '
                f'(pose {x:+.3f} {y:+.3f} {yaw:+.3f})'
            )
        follower.stop()
        end = follower.pose
        assert end is not None
        print(
            f'end pose:   x={end.x:+.3f} y={end.y:+.3f} '
            f'yaw={end.yaw:+.3f}   distance from start '
            f'{math.hypot(end.x - start.x, end.y - start.y):.3f} m, '
            f'yaw diff {wrap(end.yaw - start.yaw):+.3f} rad;  '
            f'total {time.time() - t_start:.1f} s'
        )
        return 0
    finally:
        follower.node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    sys.exit(main())
