"""Headless MoveIt move_group for the KUKA youBot."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node, PushRosNamespace, SetRemap
from launch_ros.parameter_descriptions import ParameterValue
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    moveit_config = MoveItConfigsBuilder(
        "youbot", package_name="youbot_moveit_config"
    ).to_moveit_configs()

    robot_id = LaunchConfiguration("robot_id")
    use_sim_time = LaunchConfiguration("use_sim_time")
    virtual_joint_parent = LaunchConfiguration("virtual_joint_parent")
    virtual_joint_child = LaunchConfiguration("virtual_joint_child")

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
            DeclareLaunchArgument("use_sim_time", default_value="false"),
            DeclareLaunchArgument(
                "virtual_joint_parent",
                default_value="world",
                description="Parent frame of the SRDF virtual joint.",
            ),
            DeclareLaunchArgument(
                "virtual_joint_child",
                default_value="base_footprint",
                description="Child link of the SRDF virtual joint (model root).",
            ),
            DeclareLaunchArgument(
                "allow_trajectory_execution",
                default_value="false",
                description="Set to true once ros2_control controllers are available.",
            ),
            DeclareLaunchArgument(
                "publish_virtual_joint_tf",
                default_value="true",
                description="Disable when another launch file already publishes world -> model root.",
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
                        package="tf2_ros",
                        executable="static_transform_publisher",
                        arguments=[
                            "--frame-id",
                            virtual_joint_parent,
                            "--child-frame-id",
                            virtual_joint_child,
                        ],
                        parameters=[{"use_sim_time": use_sim_time}],
                        condition=IfCondition(
                            LaunchConfiguration("publish_virtual_joint_tf")
                        ),
                        output="log",
                    ),
                    Node(
                        package="robot_state_publisher",
                        executable="robot_state_publisher",
                        parameters=[
                            moveit_config.robot_description,
                            {"use_sim_time": use_sim_time},
                        ],
                        output="screen",
                    ),
                    Node(
                        package="moveit_ros_move_group",
                        executable="move_group",
                        output="screen",
                        parameters=[
                            moveit_config.to_dict(),
                            {
                                "use_sim_time": use_sim_time,
                                "publish_robot_description": True,
                                "publish_robot_description_semantic": True,
                                "allow_trajectory_execution": ParameterValue(
                                    LaunchConfiguration("allow_trajectory_execution"),
                                    value_type=bool,
                                ),
                            },
                        ],
                    ),
                ]
            ),
        ]
    )
