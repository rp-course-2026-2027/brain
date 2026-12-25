import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    pkg = get_package_share_directory('nav_a_cartographer')

    return LaunchDescription([
        DeclareLaunchArgument('map_file'),

        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg, 'launch', 'mapping.launch.py')
            ),
            launch_arguments={
                'configuration_basename': 'cartographer_localization.lua',
                'load_state_filename': LaunchConfiguration('map_file'),
            }.items(),
        ),
    ])
