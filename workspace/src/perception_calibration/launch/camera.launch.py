"""A camera with its calibration: driver -> image_raw + camera_info -> image_proc -> image_rect.

  ros2 launch perception_calibration camera.launch.py camera:=webcam
  ros2 launch perception_calibration camera.launch.py driver:=synthetic camera:=synthetic check:=true

Topics under /<robot_id>/<camera>/: image_raw and camera_info from the driver, image_rect from image_proc.
check:=true also starts cameracheck, which logs the error of the loaded calibration on every board view.
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import EqualsSubstitution, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    """Camera driver, image_proc rectify node and, with check:=true, cameracheck."""
    config = Path(get_package_share_directory("perception_calibration")) / "config"
    robot_id = LaunchConfiguration("robot_id")
    camera = LaunchConfiguration("camera")
    driver = LaunchConfiguration("driver")
    size = LaunchConfiguration("size")
    square = LaunchConfiguration("square")
    namespace = [robot_id, "/", camera]
    calibration = {"camera_info_url": ParameterValue(LaunchConfiguration("camera_info_url"), value_type=str)}

    return LaunchDescription(
        [
            DeclareLaunchArgument("robot_id", default_value="robot1"),
            DeclareLaunchArgument(
                "camera", default_value="camera1", description="topic namespace and calibration file name"
            ),
            DeclareLaunchArgument(
                "driver",
                default_value="v4l2_camera",
                choices=["v4l2_camera", "synthetic", "none"],
                description="none: the camera driver is started elsewhere, e.g. realsense2_camera",
            ),
            DeclareLaunchArgument(
                "camera_info_url",
                default_value=["package://perception_calibration/config/camera_info/", camera, ".yaml"],
                description="calibration the driver loads and publishes on camera_info",
            ),
            DeclareLaunchArgument("v4l2_camera_params", default_value=str(config / "v4l2_camera.yaml")),
            DeclareLaunchArgument("image", default_value="image_raw", description="raw image topic"),
            DeclareLaunchArgument(
                "camera_info", default_value="camera_info", description="camera_info topic"
            ),
            DeclareLaunchArgument(
                "size", default_value="8x6", description="board inner corners, cols x rows"
            ),
            DeclareLaunchArgument("square", default_value="0.025", description="board square side, metres"),
            DeclareLaunchArgument("check", default_value="false", description="also start cameracheck"),
            Node(
                package="v4l2_camera",
                executable="v4l2_camera_node",
                name="v4l2_camera",
                namespace=namespace,
                parameters=[LaunchConfiguration("v4l2_camera_params"), calibration],
                condition=IfCondition(EqualsSubstitution(driver, "v4l2_camera")),
                output="screen",
            ),
            Node(
                package="perception_calibration",
                executable="synthetic_camera",
                name="synthetic_camera",
                namespace=namespace,
                parameters=[
                    calibration,
                    {
                        "camera_name": ParameterValue(camera, value_type=str),
                        "board_size": ParameterValue(size, value_type=str),
                        "square": ParameterValue(square, value_type=float),
                    },
                ],
                condition=IfCondition(EqualsSubstitution(driver, "synthetic")),
                output="screen",
            ),
            Node(
                package="image_proc",
                executable="rectify_node",
                name="rectify",
                namespace=namespace,
                remappings=[("image", LaunchConfiguration("image"))],
                output="screen",
            ),
            Node(
                package="perception_calibration",  # camera_calibration's tool + upstream_fixes
                executable="cameracheck",
                name="cameracheck",
                namespace=namespace,
                arguments=["--size", size, "--square", square],
                remappings=[
                    ("monocular/image_rect", "image_rect"),
                    ("monocular/camera_info", LaunchConfiguration("camera_info")),
                ],
                condition=IfCondition(LaunchConfiguration("check")),
                output="screen",
            ),
        ]
    )
