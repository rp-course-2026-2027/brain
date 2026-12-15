"""Planning-only demo: move_group plus RViz, no controllers required."""

from pathlib import Path

import yaml
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node, PushRosNamespace, SetRemap
from moveit_configs_utils import MoveItConfigsBuilder

LAUNCH_DIR = Path(__file__).resolve().parent
CONFIG_DIR = LAUNCH_DIR.parent / "config"


def load_initial_positions():
    path = CONFIG_DIR / "initial_positions.yaml"
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text()) or {}
    return data.get("initial_positions", {})


def generate_launch_description():
    moveit_config = MoveItConfigsBuilder(
        "youbot", package_name="youbot_moveit_config"
    ).to_moveit_configs()

    robot_id = LaunchConfiguration("robot_id")
    use_rviz = LaunchConfiguration("use_rviz")
    use_sim_time = LaunchConfiguration("use_sim_time")
    rviz_config = CONFIG_DIR / "moveit.rviz"

    has_robot_id = IfCondition(PythonExpression(["'", robot_id, "' != ''"]))

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "robot_id",
                default_value="",
                description=(
                    "Robot namespace per docs/architecture.md section 6 "
                    "(empty for root namespace; e.g. youbot_1 -> /youbot_1/...)."
                ),
            ),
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
                    "robot_id": robot_id,
                    "use_sim_time": use_sim_time,
                    "allow_trajectory_execution": "false",
                }.items(),
            ),
            GroupAction(
                [
                    PushRosNamespace(robot_id, condition=has_robot_id),
                    SetRemap(src="/tf", dst="tf"),
                    SetRemap(src="/tf_static", dst="tf_static"),
                    SetRemap(src="/planning_scene", dst="planning_scene"),
                    SetRemap(
                        src="/attached_collision_object",
                        dst="attached_collision_object",
                    ),
                    Node(
                        package="joint_state_publisher_gui",
                        executable="joint_state_publisher_gui",
                        parameters=[{"zeros": load_initial_positions()}],
                        condition=IfCondition(
                            LaunchConfiguration("use_joint_state_gui")
                        ),
                        output="screen",
                    ),
                    Node(
                        package="rviz2",
                        executable="rviz2",
                        arguments=["-d", str(rviz_config)]
                        if rviz_config.exists()
                        else [],
                        parameters=[
                            moveit_config.robot_description,
                            moveit_config.robot_description_semantic,
                            moveit_config.planning_pipelines,
                            moveit_config.robot_description_kinematics,
                            moveit_config.joint_limits,
                            {"use_sim_time": use_sim_time},
                        ],
                        condition=IfCondition(use_rviz),
                        output="log",
                    ),
                ]
            ),
        ]
    )
