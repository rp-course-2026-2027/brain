import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node


def generate_launch_description():
    pkg_nav_c = get_package_share_directory('nav_c_navigation')
    pkg_nav2_bringup = get_package_share_directory('nav2_bringup')

    namespace = LaunchConfiguration('namespace')
    use_sim_time = LaunchConfiguration('use_sim_time')
    autostart = LaunchConfiguration('autostart')
    slam = LaunchConfiguration('slam')
    slam_backend = LaunchConfiguration('slam_backend')
    map_yaml = LaunchConfiguration('map')
    params_file = LaunchConfiguration('params_file')
    use_rviz = LaunchConfiguration('use_rviz')
    rviz_config = LaunchConfiguration('rviz_config')

    use_cartographer = IfCondition(
        PythonExpression([
            "'", slam, "'.lower() == 'true' and '", slam_backend, "'.lower() == 'cartographer'"
        ])
    )
    use_slam_toolbox = IfCondition(
        PythonExpression([
            "'", slam, "'.lower() == 'true' and '", slam_backend, "'.lower() == 'slam_toolbox'"
        ])
    )
    use_localization = IfCondition(
        PythonExpression(["'", slam, "'.lower() == 'false'"])
    )

    cartographer_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav_c, 'launch', 'slam_cartographer.launch.py')
        ),
        condition=use_cartographer,
        launch_arguments={
            'namespace': namespace,
            'use_sim_time': use_sim_time,
            'use_rviz': 'false',
        }.items(),
    )

    slam_toolbox_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav_c, 'launch', 'slam_toolbox.launch.py')
        ),
        condition=use_slam_toolbox,
        launch_arguments={
            'namespace': namespace,
            'use_sim_time': use_sim_time,
            'use_rviz': 'false',
        }.items(),
    )

    localization_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav2_bringup, 'launch', 'localization_launch.py')
        ),
        condition=use_localization,
        launch_arguments={
            'namespace': namespace,
            'map': map_yaml,
            'use_sim_time': use_sim_time,
            'autostart': autostart,
            'params_file': params_file,
        }.items(),
    )

    navigation_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav_c, 'launch', 'navigation_collision_monitor.launch.py')
        ),
        launch_arguments={
            'namespace': namespace,
            'use_sim_time': use_sim_time,
            'autostart': autostart,
            'params_file': params_file,
            'use_composition': 'False',
        }.items(),
    )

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
        DeclareLaunchArgument('namespace', default_value='', description='Robot namespace.'),
        DeclareLaunchArgument('use_sim_time', default_value='true', description='Use simulation clock.'),
        DeclareLaunchArgument('autostart', default_value='true', description='Automatically activate Nav2 nodes.'),
        DeclareLaunchArgument(
            'slam',
            default_value='true',
            description='If true, run live SLAM + Nav2; if false, run map_server + AMCL + Nav2.',
        ),
        DeclareLaunchArgument(
            'slam_backend',
            default_value='cartographer',
            description='SLAM backend when slam:=true: cartographer or slam_toolbox.',
        ),
        DeclareLaunchArgument(
            'map',
            default_value='',
            description='Full path to saved map .yaml file (required when slam:=false).',
        ),
        DeclareLaunchArgument(
            'params_file',
            default_value=os.path.join(pkg_nav_c, 'config', 'nav2_params_mppi_corridor.yaml'),
            description='Full path to Nav2 parameters YAML file.',
        ),
        DeclareLaunchArgument('use_rviz', default_value='false', description='Launch RViz2.'),
        DeclareLaunchArgument(
            'rviz_config',
            default_value=os.path.join(pkg_nav_c, 'config', 'nav2_view.rviz'),
            description='RViz2 configuration file.',
        ),
        cartographer_launch,
        slam_toolbox_launch,
        localization_launch,
        navigation_launch,
        rviz_node,
    ])
