#!/usr/bin/env python3
"""Start localization at a given pose on the saved map, then exit."""
import math
import sys

import rclpy
from cartographer_ros_msgs.srv import StartTrajectory


def main():
    rclpy.init()
    node = rclpy.create_node('set_start_pose')
    x = node.declare_parameter('x', 0.0).value
    y = node.declare_parameter('y', 0.0).value
    yaw = node.declare_parameter('yaw', 0.0).value
    request = StartTrajectory.Request(
        configuration_directory=node.declare_parameter('configuration_directory', '').value,
        configuration_basename=node.declare_parameter('configuration_basename', '').value,
        use_initial_pose=True,
        relative_to_trajectory_id=0,  # the saved map
    )
    request.initial_pose.position.x = x
    request.initial_pose.position.y = y
    request.initial_pose.orientation.z = math.sin(yaw / 2)
    request.initial_pose.orientation.w = math.cos(yaw / 2)

    client = node.create_client(StartTrajectory, 'start_trajectory')
    if not client.wait_for_service(timeout_sec=60.0):
        node.get_logger().error('No service start_trajectory. Is cartographer_node running?')
        return 1
    future = client.call_async(request)
    rclpy.spin_until_future_complete(node, future, timeout_sec=30.0)
    if future.result() is None:
        node.get_logger().error('No answer from start_trajectory.')
        return 1
    status = future.result().status
    if status.code != 0:
        node.get_logger().error(f'Localization did not start: {status.message}')
        return 1
    node.get_logger().info(f'Start pose x={x:.2f} y={y:.2f} yaw={yaw:.2f}: {status.message}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
