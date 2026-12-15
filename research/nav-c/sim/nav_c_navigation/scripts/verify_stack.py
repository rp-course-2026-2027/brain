#!/usr/bin/env python3
"""Runtime smoke-test for the NAV-C simulation + SLAM + Nav2 stack.

Verifies sensors (/front_scan, /odom), occupancy grid (/map), TF chain
(map -> odom -> base_footprint -> base_laser_front_link), and Nav2 lifecycle states.
"""

import argparse
import sys
import time


REQUIRED_TF_PAIRS = [
    ('map', 'odom'),
    ('odom', 'base_footprint'),
    ('base_footprint', 'base_link'),
    ('base_link', 'base_laser_front_link'),
]

REQUIRED_NAV2_NODES = [
    'planner_server',
    'controller_server',
    'behavior_server',
    'bt_navigator',
]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Verify running SLAM + Nav2 stack for KUKA youBot.')
    parser.add_argument('--timeout', type=float, default=20.0, help='Wait timeout in seconds.')
    parser.add_argument('--skip-nav2', action='store_true', help='Only verify sim + SLAM topics and TF.')
    args = parser.parse_args(argv)

    import rclpy
    from lifecycle_msgs.srv import GetState
    from nav_msgs.msg import OccupancyGrid, Odometry
    from rclpy.node import Node
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import LaserScan
    from tf2_ros import Buffer, TransformListener

    rclpy.init()
    node = Node('nav_c_stack_verifier')

    received = {'scan': None, 'odom': None, 'map': None}

    sensor_qos = QoSProfile(
        depth=5,
        reliability=ReliabilityPolicy.BEST_EFFORT,
        durability=DurabilityPolicy.VOLATILE,
    )
    map_qos = QoSProfile(
        depth=1,
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
    )

    node.create_subscription(LaserScan, '/front_scan', lambda m: received.__setitem__('scan', m), sensor_qos)
    node.create_subscription(Odometry, '/odom', lambda m: received.__setitem__('odom', m), 10)
    node.create_subscription(OccupancyGrid, '/map', lambda m: received.__setitem__('map', m), map_qos)

    tf_buffer = Buffer()
    TransformListener(tf_buffer, node)

    deadline = time.monotonic() + args.timeout
    tf_ok = {pair: False for pair in REQUIRED_TF_PAIRS}

    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.2)
        for parent, child in REQUIRED_TF_PAIRS:
            if not tf_ok[(parent, child)]:
                try:
                    if tf_buffer.can_transform(parent, child, rclpy.time.Time()):
                        tf_ok[(parent, child)] = True
                except Exception:
                    pass
        if all(received.values()) and all(tf_ok.values()):
            break

    failures = []

    if received['scan'] is None:
        failures.append('No message received on /front_scan')
    else:
        fid = received['scan'].header.frame_id
        print(f"[OK] /front_scan received (frame_id='{fid}', ranges={len(received['scan'].ranges)})")
        if fid != 'base_laser_front_link':
            failures.append(f"/front_scan frame_id is '{fid}', expected 'base_laser_front_link' (check patch 01)")

    if received['odom'] is None:
        failures.append('No message received on /odom')
    else:
        print(f"[OK] /odom received (frame_id='{received['odom'].header.frame_id}')")

    if received['map'] is None:
        failures.append('No message received on /map')
    else:
        info = received['map'].info
        print(f"[OK] /map received ({info.width}x{info.height} @ {info.resolution:.3f} m/cell)")

    for pair, ok in tf_ok.items():
        if ok:
            print(f"[OK] TF {pair[0]} -> {pair[1]}")
        else:
            failures.append(f"Missing TF transform {pair[0]} -> {pair[1]}")

    if not args.skip_nav2:
        nav_deadline = max(deadline, time.monotonic() + min(args.timeout, 25.0))
        clients = {
            nav_node: node.create_client(GetState, f'/{nav_node}/get_state')
            for nav_node in REQUIRED_NAV2_NODES
        }
        nav_states = {nav_node: None for nav_node in REQUIRED_NAV2_NODES}

        while time.monotonic() < nav_deadline:
            all_active = True
            for nav_node, client in clients.items():
                if nav_states[nav_node] == (3, 'active'):
                    continue
                all_active = False
                if not client.wait_for_service(timeout_sec=0.5):
                    continue
                future = client.call_async(GetState.Request())
                rclpy.spin_until_future_complete(node, future, timeout_sec=2.0)
                if future.result() is not None:
                    st = future.result().current_state
                    nav_states[nav_node] = (st.id, st.label)
            if all_active:
                break
            time.sleep(0.5)

        for nav_node in REQUIRED_NAV2_NODES:
            st = nav_states[nav_node]
            if st is None:
                failures.append(f'Nav2 service /{nav_node}/get_state unavailable')
            elif st[0] == 3:
                print(f'[OK] Nav2 /{nav_node} state={st[1]}')
            else:
                failures.append(f'Nav2 /{nav_node} is {st[1]} (expected active)')

    node.destroy_node()
    rclpy.shutdown()

    if failures:
        print('\nVerification FAILED:')
        for item in failures:
            print(f'  - {item}')
        return 1

    print('\nAll NAV-C stack checks PASSED.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
