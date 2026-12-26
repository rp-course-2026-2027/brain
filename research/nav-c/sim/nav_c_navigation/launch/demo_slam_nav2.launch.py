import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch.conditions import IfCondition
from launch_ros.actions import Node


def generate_launch_description():
    pkg_nav_c = get_package_share_directory('nav_c_navigation')

    gui = LaunchConfiguration('gui')
    use_rviz = LaunchConfiguration('use_rviz')
    slam = LaunchConfiguration('slam')
    slam_backend = LaunchConfiguration('slam_backend')
    map_yaml = LaunchConfiguration('map')
    nav2_params_file = LaunchConfiguration('nav2_params_file')
    nav_start_delay = LaunchConfiguration('nav_start_delay')

    sim_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav_c, 'launch', 'sim.launch.py')
        ),
        launch_arguments={'gui': gui}.items(),
    )

    nav_launch = TimerAction(
        period=nav_start_delay,
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    os.path.join(pkg_nav_c, 'launch', 'nav2_bringup.launch.py')
                ),
                launch_arguments={
                    'use_sim_time': 'true',
                    'slam': slam,
                    'slam_backend': slam_backend,
                    'map': map_yaml,
                    'params_file': nav2_params_file,
                    'use_rviz': 'false',
                }.items(),
            )
        ],
    )

    rviz_node = Node(
        condition=IfCondition(use_rviz),
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        parameters=[{'use_sim_time': True}],
        arguments=[
            '-d',
            os.path.join(pkg_nav_c, 'config', 'nav2_view.rviz')
        ],
    )

    return LaunchDescription([
        DeclareLaunchArgument('gui', default_value='false', description='Start Gazebo GUI.'),
        DeclareLaunchArgument('use_rviz', default_value='false', description='Start RViz2.'),
        DeclareLaunchArgument('slam', default_value='true', description='Run live SLAM (true) or AMCL+map (false).'),
        DeclareLaunchArgument('slam_backend', default_value='cartographer', description='cartographer or slam_toolbox.'),
        DeclareLaunchArgument('map', default_value='', description='Map YAML path when slam:=false.'),
        DeclareLaunchArgument(
            'nav2_params_file',
            default_value=os.path.join(pkg_nav_c, 'config', 'nav2_params_mppi_corridor.yaml'),
            description='Nav2 parameters YAML (kept separate from gazebo params_file).',
        ),
        DeclareLaunchArgument(
            'nav_start_delay',
            default_value='20.0',
            description='Seconds to wait for Gazebo and youBot spawn before starting SLAM/Nav2.',
        ),
        rviz_node,
        sim_launch,
        nav_launch,
    ])
