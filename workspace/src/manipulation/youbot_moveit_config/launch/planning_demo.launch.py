"""Planning-only demo: move_group plus RViz, no controllers required."""

from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder

LAUNCH_DIR = Path(__file__).resolve().parent
CONFIG_DIR = LAUNCH_DIR.parent / "config"


def generate_launch_description():
    moveit_config = MoveItConfigsBuilder(
        "youbot", package_name="youbot_moveit_config"
    ).to_moveit_configs()

    use_rviz = LaunchConfiguration("use_rviz")
    use_sim_time = LaunchConfiguration("use_sim_time")
    rviz_config = CONFIG_DIR / "moveit.rviz"

    return LaunchDescription(
        [
            DeclareLaunchArgument("use_rviz", default_value="true"),
            DeclareLaunchArgument(
                "use_joint_state_gui",
                default_value="true",
                description="Publish fake joint states so links appear without ros2_control.",
            ),
            DeclareLaunchArgument("use_sim_time", default_value="false"),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(LAUNCH_DIR / "move_group.launch.py")),
                launch_arguments={
                    "use_sim_time": use_sim_time,
                    "allow_trajectory_execution": "false",
                }.items(),
            ),
            Node(
                package="joint_state_publisher_gui",
                executable="joint_state_publisher_gui",
                condition=IfCondition(LaunchConfiguration("use_joint_state_gui")),
                output="screen",
            ),
            Node(
                package="rviz2",
                executable="rviz2",
                arguments=["-d", str(rviz_config)] if rviz_config.exists() else [],
                parameters=[
                    moveit_config.planning_pipelines,
                    moveit_config.robot_description_kinematics,
                    moveit_config.joint_limits,
                    {"use_sim_time": use_sim_time},
                ],
                condition=IfCondition(use_rviz),
                output="log",
            ),
        ]
    )
