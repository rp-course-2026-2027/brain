from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, PushRosNamespace, SetRemap


def _build_robot_group(context) -> list[GroupAction]:
    robot_id = LaunchConfiguration("robot_id").perform(context)
    map_y = LaunchConfiguration("map_y").perform(context)
    urdf_path = Path(LaunchConfiguration("urdf_path").perform(context))
    use_tf_remapping = (
        LaunchConfiguration("use_tf_remapping").perform(context).lower() == "true"
    )
    robot_description = urdf_path.read_text(encoding="utf-8")

    actions: list[object] = [PushRosNamespace(robot_id)]
    if use_tf_remapping:
        actions.extend(
            [
                SetRemap(src="/tf", dst="tf"),
                SetRemap(src="/tf_static", dst="tf_static"),
            ]
        )

    actions.extend(
        [
            Node(
                package="robot_state_publisher",
                executable="robot_state_publisher",
                name="robot_state_publisher",
                parameters=[{"robot_description": robot_description}],
                output="screen",
            ),
            Node(
                package="tf2_ros",
                executable="static_transform_publisher",
                name="map_to_odom_broadcaster",
                arguments=[
                    "--x",
                    "0.0",
                    "--y",
                    map_y,
                    "--z",
                    "0.0",
                    "--frame-id",
                    "map",
                    "--child-frame-id",
                    "odom",
                ],
                output="screen",
            ),
            Node(
                executable="python3",
                arguments=[
                    "/testbed/scripts/robot_tf_driver.py",
                    "--robot-id",
                    robot_id,
                ],
                name="robot_tf_driver",
                output="screen",
            ),
        ]
    )
    return [GroupAction(actions=actions)]


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription(
        [
            DeclareLaunchArgument("robot_id", default_value="robot_1"),
            DeclareLaunchArgument("map_y", default_value="1.0"),
            DeclareLaunchArgument(
                "urdf_path", default_value="/testbed/urdf/youbot_minimal.urdf"
            ),
            DeclareLaunchArgument("use_tf_remapping", default_value="true"),
            OpaqueFunction(function=_build_robot_group),
        ]
    )
