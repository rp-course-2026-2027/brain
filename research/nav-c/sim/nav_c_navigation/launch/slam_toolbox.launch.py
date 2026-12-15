import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, PushRosNamespace


def generate_launch_description():
    pkg_nav_c = get_package_share_directory('nav_c_navigation')

    namespace = LaunchConfiguration('namespace')
    use_sim_time = LaunchConfiguration('use_sim_time')
    use_rviz = LaunchConfiguration('use_rviz')
    slam_params_file = LaunchConfiguration('slam_params_file')
    rviz_config = LaunchConfiguration('rviz_config')

    slam_group = GroupAction([
        PushRosNamespace(namespace),
        Node(
            package='slam_toolbox',
            executable='async_slam_toolbox_node',
            name='slam_toolbox',
            output='screen',
            parameters=[
                slam_params_file,
                {'use_sim_time': use_sim_time},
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
        DeclareLaunchArgument(
            'slam_params_file',
            default_value=os.path.join(pkg_nav_c, 'config', 'slam_toolbox_online_async.yaml'),
            description='Full path to slam_toolbox parameters YAML file.',
        ),
        DeclareLaunchArgument(
            'rviz_config',
            default_value=os.path.join(pkg_nav_c, 'config', 'nav2_view.rviz'),
            description='RViz2 configuration file.',
        ),
        slam_group,
        rviz_node,
    ])
