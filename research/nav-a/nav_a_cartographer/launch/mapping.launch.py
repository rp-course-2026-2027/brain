import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, PushRosNamespace


def generate_launch_description():
    pkg_nav_a = get_package_share_directory('nav_a_cartographer')
    filter_config = os.path.join(
        pkg_nav_a, 'config', 'laser_filter.yaml'
    )
    namespace = LaunchConfiguration('namespace')
    use_sim_time = LaunchConfiguration('use_sim_time')
    use_rviz = LaunchConfiguration('use_rviz')
    resolution = LaunchConfiguration('resolution')
    publish_period_sec = LaunchConfiguration('publish_period_sec')
    configuration_directory = LaunchConfiguration('configuration_directory')
    configuration_basename = LaunchConfiguration('configuration_basename')
    load_state_filename = LaunchConfiguration('load_state_filename')
    start_trajectory = LaunchConfiguration('start_trajectory')
    scan_topic = LaunchConfiguration('scan_topic')
    rear_scan_topic = LaunchConfiguration('rear_scan_topic')
    odom_topic = LaunchConfiguration('odom_topic')
    rviz_config = LaunchConfiguration('rviz_config')

    remappings = [
        ('/tf', 'tf'),
        ('/tf_static', 'tf_static'),
        ('scan_1', 'front_scan_filtered'),
        ('scan_2', 'rear_scan_filtered'),
        ('odom', odom_topic),
    ]

    cartographer_group = GroupAction([
        PushRosNamespace(namespace),
	        # Front LiDAR angular filter
        Node(
            package='laser_filters',
            executable='scan_to_scan_filter_chain',
            name='front_laser_filter',
            output='screen',
            parameters=[
                filter_config,
                {'use_sim_time': use_sim_time},
            ],
            remappings=[
                ('scan', scan_topic),
                ('scan_filtered', 'front_scan_filtered'),
            ],
        ),

        # Rear LiDAR angular filter
        Node(
            package='laser_filters',
            executable='scan_to_scan_filter_chain',
            name='rear_laser_filter',
            output='screen',
            parameters=[
                filter_config,
                {'use_sim_time': use_sim_time},
            ],
            remappings=[
                ('scan', rear_scan_topic),
                ('scan_filtered', 'rear_scan_filtered'),
            ],
        ),
        Node(
            package='cartographer_ros',
            executable='cartographer_node',
            name='cartographer_node',
            output='screen',
            parameters=[{'use_sim_time': use_sim_time}],
            arguments=[
                '-configuration_directory', configuration_directory,
                '-configuration_basename', configuration_basename,
                ['-load_state_filename=', load_state_filename],
                '-load_frozen_state=true',
                ['-start_trajectory_with_default_topics=', start_trajectory],
            ],
            remappings=remappings,
        ),
        Node(
            package='cartographer_ros',
            executable='cartographer_occupancy_grid_node',
            name='cartographer_occupancy_grid_node',
            output='screen',
            parameters=[{'use_sim_time': use_sim_time}],
            arguments=[
                '-resolution', resolution,
                '-publish_period_sec', publish_period_sec,
            ],
            remappings=[('/tf', 'tf'), ('/tf_static', 'tf_static')],
        ),
    ])

    rviz_node = Node(
        condition=IfCondition(use_rviz),
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        parameters=[{'use_sim_time': use_sim_time}],
        arguments=['-d', rviz_config],
    )

    return LaunchDescription([
        DeclareLaunchArgument('namespace', default_value='', description='Robot namespace (empty for single robot).'),
        DeclareLaunchArgument('use_sim_time', default_value='true', description='Use simulation clock.'),
        DeclareLaunchArgument('use_rviz', default_value='false', description='Launch RViz2.'),
        DeclareLaunchArgument('resolution', default_value='0.05', description='Occupancy grid resolution in meters.'),
        DeclareLaunchArgument('publish_period_sec', default_value='1.0', description='Occupancy grid publish period.'),
        DeclareLaunchArgument(
            'configuration_directory',
            default_value=os.path.join(pkg_nav_a, 'config'),
            description='Directory containing Cartographer Lua config.',
        ),
        DeclareLaunchArgument(
            'configuration_basename',
            default_value='cartographer_2d.lua',
            description='Cartographer Lua config filename.',
        ),
        DeclareLaunchArgument('load_state_filename', default_value=''),
        DeclareLaunchArgument('start_trajectory', default_value='true', description='Start SLAM immediately.'),
        DeclareLaunchArgument('scan_topic', default_value='front_scan', description='2D LaserScan input topic.'),
        DeclareLaunchArgument('rear_scan_topic', default_value='rear_scan', description='Rear LaserScan input topic.'),
        DeclareLaunchArgument('odom_topic', default_value='odom', description='Odometry input topic.'),
        DeclareLaunchArgument(
            'rviz_config',
            default_value=os.path.join(pkg_nav_a, 'config', 'nav2_view.rviz'),
            description='RViz2 configuration file.',
        ),
        cartographer_group,
        rviz_node,
    ])
