#!/usr/bin/env python3
"""Publish /odom_noisy: the perfect /odom of the simulation plus wheel slip.

Frames and time stamps stay the same. The default errors are guesses, not
measurements of the real robot.
"""
import math
import random

import rclpy
from nav_msgs.msg import Odometry


def main():
    rclpy.init()
    node = rclpy.create_node('noisy_odom')
    scale_x = node.declare_parameter('scale_x', 1.03).value  # forward
    scale_y = node.declare_parameter('scale_y', 1.10).value  # sideways, wheels slip more
    scale_yaw = node.declare_parameter('scale_yaw', 1.03).value
    noise = node.declare_parameter('noise', 0.05).value  # random part of every step
    rng = random.Random(1)
    pub = node.create_publisher(Odometry, 'odom_noisy', 50)
    state = {'last': None, 'x': 0.0, 'y': 0.0, 'yaw': 0.0, 'path': 0.0}

    def slip(step, scale):
        return step * scale + rng.gauss(0.0, noise * abs(step))

    def on_odom(msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        now = (p.x, p.y, 2 * math.atan2(q.z, q.w))
        if state['last'] is None:
            state.update(x=now[0], y=now[1], yaw=now[2])
        else:
            x0, y0, yaw0 = state['last']
            dx, dy = now[0] - x0, now[1] - y0
            turn = math.remainder(now[2] - yaw0, 2 * math.pi)
            c, s = math.cos(yaw0), math.sin(yaw0)
            forward, left = slip(c * dx + s * dy, scale_x), slip(-s * dx + c * dy, scale_y)
            c, s = math.cos(state['yaw']), math.sin(state['yaw'])
            state['x'] += c * forward - s * left
            state['y'] += s * forward + c * left
            state['yaw'] += slip(turn, scale_yaw)
            state['path'] += math.hypot(dx, dy)
        state['last'] = now
        p.x, p.y = state['x'], state['y']
        q.z, q.w = math.sin(state['yaw'] / 2), math.cos(state['yaw'] / 2)
        pub.publish(msg)

    def report():
        if state['last']:
            x, y, yaw = state['last']
            drift = math.hypot(state['x'] - x, state['y'] - y)
            turn = math.degrees(math.remainder(state['yaw'] - yaw, 2 * math.pi))
            node.get_logger().info(f"after {state['path']:.1f} m: odometry is wrong by {drift:.2f} m, {turn:+.1f} deg")

    node.create_subscription(Odometry, 'odom', on_odom, 50)
    node.create_timer(5.0, report)
    rclpy.spin(node)


if __name__ == '__main__':
    main()
