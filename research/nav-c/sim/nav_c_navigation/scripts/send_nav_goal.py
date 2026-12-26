#!/usr/bin/env python3
"""Send single-goal or multi-waypoint navigation requests to Nav2.

Follows the L2 skill outcome contract in docs/architecture.md
(returns exit status mapped to success, failure, timeout, or cancelled).
"""

import argparse
import math
import sys
import time
from typing import List, Tuple

DEFAULT_DEMO_WAYPOINTS: List[Tuple[float, float, float]] = [
    (2.0, 0.0, 0.0),
    (2.0, 2.2, math.pi / 2.0),
    (-1.5, 2.5, math.pi),
    (1.5, 2.2, -math.pi / 2.0),
    (0.0, 0.0, 0.0),
]


def yaw_to_quaternion(yaw_rad: float) -> Tuple[float, float, float, float]:
    half = 0.5 * yaw_rad
    return (0.0, 0.0, math.sin(half), math.cos(half))


def parse_waypoint(spec: str) -> Tuple[float, float, float]:
    parts = [p.strip() for p in spec.split(',')]
    if len(parts) not in (2, 3):
        raise ValueError(f"Expected 'x,y' or 'x,y,yaw', got: {spec!r}")
    x = float(parts[0])
    y = float(parts[1])
    yaw = float(parts[2]) if len(parts) == 3 else 0.0
    return (x, y, yaw)


def build_pose_stamped(navigator, x: float, y: float, yaw_rad: float, frame_id: str = 'map'):
    from geometry_msgs.msg import PoseStamped

    pose = PoseStamped()
    pose.header.frame_id = frame_id
    pose.header.stamp = navigator.get_clock().now().to_msg()
    pose.pose.position.x = x
    pose.pose.position.y = y
    pose.pose.position.z = 0.0
    qx, qy, qz, qw = yaw_to_quaternion(yaw_rad)
    pose.pose.orientation.x = qx
    pose.pose.orientation.y = qy
    pose.pose.orientation.z = qz
    pose.pose.orientation.w = qw
    return pose


def run_navigation(args: argparse.Namespace) -> str:
    import rclpy
    from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult

    rclpy.init()
    navigator = BasicNavigator()

    try:
        if args.set_initial_pose:
            init_pose = build_pose_stamped(
                navigator, args.init_x, args.init_y, args.init_yaw, args.frame_id
            )
            navigator.setInitialPose(init_pose)

        if args.wait_for_amcl:
            navigator.waitUntilNav2Active(localizer='amcl')
        else:
            navigator.waitUntilNav2Active(localizer='bt_navigator')

        if args.demo_route:
            waypoints = DEFAULT_DEMO_WAYPOINTS
        elif args.waypoint:
            waypoints = [parse_waypoint(w) for w in args.waypoint]
        else:
            waypoints = [(args.x, args.y, args.yaw)]

        poses = [
            build_pose_stamped(navigator, x, y, yaw, args.frame_id)
            for (x, y, yaw) in waypoints
        ]

        start_time = time.monotonic()
        if len(poses) == 1:
            navigator.goToPose(poses[0])
        else:
            navigator.followWaypoints(poses)

        while not navigator.isTaskComplete():
            if args.timeout > 0.0 and (time.monotonic() - start_time) > args.timeout:
                navigator.cancelTask()
                print(f'RESULT: timeout (exceeded {args.timeout:.1f}s)')
                return 'timeout'
            feedback = navigator.getFeedback()
            if feedback is not None and hasattr(feedback, 'distance_remaining'):
                print(f'Distance remaining: {feedback.distance_remaining:.2f} m', flush=True)
            time.sleep(0.5)

        result = navigator.getResult()
        if result == TaskResult.SUCCEEDED:
            print('RESULT: success')
            return 'success'
        if result == TaskResult.CANCELED:
            print('RESULT: cancelled')
            return 'cancelled'
        print(f'RESULT: failure ({result})')
        return 'failure'
    except KeyboardInterrupt:
        navigator.cancelTask()
        print('RESULT: cancelled')
        return 'cancelled'
    finally:
        navigator.destroyNode()
        rclpy.shutdown()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='Send Nav2 navigation goals to the KUKA youBot.')
    parser.add_argument('--x', type=float, default=1.5, help='Target X position in map frame (m).')
    parser.add_argument('--y', type=float, default=0.0, help='Target Y position in map frame (m).')
    parser.add_argument('--yaw', type=float, default=0.0, help='Target yaw in radians.')
    parser.add_argument(
        '--waypoint',
        action='append',
        help="Add waypoint as 'x,y' or 'x,y,yaw' (may be specified multiple times).",
    )
    parser.add_argument(
        '--demo-route',
        action='store_true',
        help='Execute a 4-point square demo loop in the arena.',
    )
    parser.add_argument('--frame-id', default='map', help='Goal reference frame (default: map).')
    parser.add_argument('--timeout', type=float, default=120.0, help='Goal timeout in seconds.')
    parser.add_argument(
        '--wait-for-amcl',
        action='store_true',
        help='Wait for AMCL lifecycle node to become active (use when slam:=false).',
    )
    parser.add_argument(
        '--set-initial-pose',
        action='store_true',
        help='Publish initial pose before navigating (AMCL mode).',
    )
    parser.add_argument('--init-x', type=float, default=0.0, help='Initial X pose (m).')
    parser.add_argument('--init-y', type=float, default=0.0, help='Initial Y pose (m).')
    parser.add_argument('--init-yaw', type=float, default=0.0, help='Initial yaw (rad).')
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    outcome = run_navigation(args)
    return 0 if outcome == 'success' else 1


if __name__ == '__main__':
    sys.exit(main())
