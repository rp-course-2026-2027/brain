"""Test a saved map with Nav2 map_server and AMCL. Do not run Cartographer at the same time.

Nav2 is not in our image. Install it in the container first:
apt-get update && apt-get install -y ros-humble-nav2-map-server ros-humble-nav2-amcl ros-humble-nav2-lifecycle-manager
Then: ros2 launch /nav-a-sim/amcl_test/amcl.launch.py
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

SIM_TIME = {'use_sim_time': True}


def generate_launch_description():
    filter_config = os.path.join(
        get_package_share_directory('nav_a_cartographer'), 'config', 'laser_filter.yaml')
    amcl_config = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'amcl.yaml')

    return LaunchDescription([
        DeclareLaunchArgument('map', default_value='/nav-a-sim/maps/nav_a_arena.yaml'),
        Node(
            package='laser_filters',
            executable='scan_to_scan_filter_chain',
            name='front_laser_filter',
            parameters=[filter_config, SIM_TIME],
            remappings=[('scan', 'front_scan'), ('scan_filtered', 'front_scan_filtered')],
        ),
        Node(
            package='nav2_map_server',
            executable='map_server',
            name='map_server',
            output='screen',
            parameters=[SIM_TIME, {'yaml_filename': LaunchConfiguration('map')}],
        ),
        Node(
            package='nav2_amcl',
            executable='amcl',
            name='amcl',
            output='screen',
            parameters=[amcl_config],
        ),
        Node(
            package='nav2_lifecycle_manager',
            executable='lifecycle_manager',
            name='lifecycle_manager',
            output='screen',
            parameters=[SIM_TIME, {'autostart': True, 'node_names': ['map_server', 'amcl']}],
        ),
    ])
