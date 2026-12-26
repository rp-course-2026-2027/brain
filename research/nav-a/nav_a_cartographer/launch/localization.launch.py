import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    pkg = get_package_share_directory('nav_a_cartographer')
    namespace = LaunchConfiguration('namespace')
    configuration_directory = LaunchConfiguration('configuration_directory')
    configuration_basename = 'cartographer_localization.lua'

    return LaunchDescription([
        DeclareLaunchArgument('map_file'),
        DeclareLaunchArgument('namespace', default_value=''),
        DeclareLaunchArgument('configuration_directory', default_value=os.path.join(pkg, 'config')),
        DeclareLaunchArgument('start_x', default_value='0.0', description='Start position on the map in m.'),
        DeclareLaunchArgument('start_y', default_value='0.0', description='Start position on the map in m.'),
        DeclareLaunchArgument('start_yaw', default_value='0.0', description='Start heading on the map in rad.'),

        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg, 'launch', 'mapping.launch.py')
            ),
            launch_arguments={
                'namespace': namespace,
                'configuration_directory': configuration_directory,
                'configuration_basename': configuration_basename,
                'load_state_filename': LaunchConfiguration('map_file'),
                'start_trajectory': 'false',
            }.items(),
        ),
        Node(
            package='nav_a_cartographer',
            executable='set_start_pose.py',
            name='set_start_pose',
            namespace=namespace,
            output='screen',
            parameters=[{
                'x': ParameterValue(LaunchConfiguration('start_x'), value_type=float),
                'y': ParameterValue(LaunchConfiguration('start_y'), value_type=float),
                'yaw': ParameterValue(LaunchConfiguration('start_yaw'), value_type=float),
                'configuration_directory': configuration_directory,
                'configuration_basename': configuration_basename,
            }],
        ),
    ])
