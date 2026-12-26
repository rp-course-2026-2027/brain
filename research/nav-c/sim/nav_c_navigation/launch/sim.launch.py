import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import AnyLaunchDescriptionSource, PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    pkg_youbot_gazebo = get_package_share_directory('youbot_gazebo')

    gui = LaunchConfiguration('gui')
    world = LaunchConfiguration('world')
    spawn_delay = LaunchConfiguration('spawn_delay')

    declare_gui = DeclareLaunchArgument(
        'gui',
        default_value='false',
        description='Start Gazebo client GUI if true (headless by default).',
    )
    declare_world = DeclareLaunchArgument(
        'world',
        default_value=os.path.join(pkg_youbot_gazebo, 'worlds', 'youbot_empty.world'),
        description='Full path to the Gazebo SDF world file.',
    )
    declare_spawn_delay = DeclareLaunchArgument(
        'spawn_delay',
        default_value='3.0',
        description='Seconds to wait after starting Gazebo before spawning the youBot.',
    )

    start_world = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_youbot_gazebo, 'launch', 'start_world.launch.py')
        ),
        launch_arguments={
            'gui': gui,
            'world': world,
        }.items(),
    )

    spawn_youbot = TimerAction(
        period=spawn_delay,
        actions=[
            IncludeLaunchDescription(
                AnyLaunchDescriptionSource(
                    os.path.join(pkg_youbot_gazebo, 'launch', 'spawn_youbot_ros2.launch.xml')
                )
            )
        ],
    )

    return LaunchDescription([
        declare_gui,
        declare_world,
        declare_spawn_delay,
        start_world,
        spawn_youbot,
    ])
