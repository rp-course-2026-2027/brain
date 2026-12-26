#!/usr/bin/env python3
"""Compare the robot pose on the map with the true pose while the robot moves.

Only for this simulation: /odom is the true pose, and the map must start at the
spawn point (0, 0, 0). Then a perfect map->odom transform is always zero.
"""
import argparse
import math

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.qos import QoSProfile
from tf2_msgs.msg import TFMessage

STAND = ('standing', 0.0, 0.0, 0.0, 4.0)
FULL = [  # name, vx, vy, wz, seconds
    STAND, ('turn left', 0.0, 0.0, 1.0, 9.0),
    STAND, ('turn right', 0.0, 0.0, -1.0, 9.0),
    STAND, ('forward', 0.5, 0.0, 0.0, 3.0),
    STAND, ('backward', -0.5, 0.0, 0.0, 3.0),
    STAND, ('sideways left', 0.0, 0.3, 0.0, 3.0),
    STAND, ('sideways right', 0.0, -0.3, 0.0, 3.0),
    STAND,
]
START_ONLY = [('slow turn', 0.0, 0.0, 0.6, 12.0), STAND]


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y**2 + q.z**2))


def stamp(header):
    return header.stamp.sec + header.stamp.nanosec * 1e-9


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-only', action='store_true',
                        help='short test: did localization find the right place?')
    parser.add_argument('--listen', type=float, metavar='SECONDS',
                        help='only measure while something else drives the robot')
    args = parser.parse_args()
    phases = START_ONLY if args.start_only else FULL
    if args.listen:
        phases = [('listening', 0.0, 0.0, 0.0, args.listen)]

    rclpy.init()
    node = rclpy.create_node('measure_localization')
    map_odom, odom = [], []

    def on_tf(msg):
        for t in msg.transforms:
            if t.header.frame_id == 'map' and t.child_frame_id == 'odom':
                p = t.transform.translation
                map_odom.append((stamp(t.header), p.x, p.y, yaw_of(t.transform.rotation)))

    def on_odom(msg):
        p = msg.pose.pose.position
        odom.append((stamp(msg.header), p.x, p.y))

    node.create_subscription(TFMessage, '/tf', on_tf, QoSProfile(depth=1000))
    node.create_subscription(Odometry, '/odom', on_odom, 50)
    pub = node.create_publisher(Twist, '/cmd_vel', 10)

    for _ in range(300):
        rclpy.spin_once(node, timeout_sec=0.1)
        if map_odom and odom:
            break
    if not map_odom or not odom:
        print('No map->odom or no /odom. Is localization running? Does /front_scan have data?')
        return

    windows = []
    for name, vx, vy, wz, seconds in phases:
        begin = odom[-1][0]
        cmd = Twist()
        cmd.linear.x, cmd.linear.y, cmd.angular.z = vx, vy, wz
        while odom[-1][0] - begin < seconds:
            if not args.listen:
                pub.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.02)
        windows.append((name, begin, odom[-1][0]))
    if not args.listen:
        pub.publish(Twist())

    def error(t):  # (heading error in deg, position error in cm) of one transform
        _, x, y = min(odom, key=lambda o: abs(o[0] - t[0]))
        c, s = math.cos(t[3]), math.sin(t[3])
        dx, dy = t[1] + c * x - s * y - x, t[2] + s * x + c * y - y
        return math.degrees(t[3]), 100 * math.hypot(dx, dy)

    print(f'{"phase":15s} {"heading error, deg":>24s} {"position error, cm":>24s}')
    everything = []
    for name, begin, end in windows:
        errors = [error(t) for t in map_odom if begin + 1.0 < t[0] < end - 0.3]
        if not errors:
            continue
        everything += errors
        heading = [e[0] for e in errors]
        position = [e[1] for e in errors]
        print(f'{name:15s} mean {sum(heading) / len(heading):+6.1f} worst {max(heading, key=abs):+6.1f}'
              f'   mean {sum(position) / len(position):6.1f} worst {max(position):6.1f}')
    far = sum(e[1] > 20 for e in everything) / len(everything)
    print(f'time with position error above 20 cm: {100 * far:.0f} %')
    _, x, y, yaw = map_odom[-1]
    print(f'position error at the end: {everything[-1][1]:.0f} cm'
          f'   (map->odom: x={x:+.2f} m, y={y:+.2f} m, {math.degrees(yaw):+.1f} deg)')
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
