from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    default_params = Path(get_package_share_directory("perception_detection")) / "config" / "detection.yaml"
    robot_id = LaunchConfiguration("robot_id")
    return LaunchDescription(
        [
            DeclareLaunchArgument("robot_id", default_value="robot1"),
            DeclareLaunchArgument("image_topic", default_value="camera1/color/image_raw"),
            DeclareLaunchArgument("params_file", default_value=str(default_params)),
            Node(
                package="perception_detection",
                executable="detection_node",
                name="perception_detection",
                namespace=robot_id,
                parameters=[LaunchConfiguration("params_file")],
                remappings=[
                    ("~/image", LaunchConfiguration("image_topic")),
                    ("/tf", "tf"),
                    ("/tf_static", "tf_static"),
                ],
                output="screen",
            ),
        ]
    )
