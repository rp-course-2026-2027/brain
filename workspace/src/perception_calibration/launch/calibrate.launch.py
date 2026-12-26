"""Intrinsics calibration of one camera: camera.launch.py + the cameracalibrator window of camera_calibration.

  ros2 launch perception_calibration calibrate.launch.py camera:=webcam size:=8x6 square:=0.025
  ros2 launch perception_calibration calibrate.launch.py driver:=synthetic camera:=synthetic

In the window, CALIBRATE computes the result and COMMIT makes the driver save it to camera_info_url
(default ~/.ros/camera_info/<camera>.yaml). SAVE writes the views and ost.yaml to /tmp/calibrationdata.tar.gz,
which also works for drivers without the set_camera_info service, such as realsense2_camera.
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

PASSED_ON = ("robot_id", "camera", "driver", "image", "size", "square")


def generate_launch_description():
    """camera.launch.py saving to camera_info_url, plus the cameracalibrator window."""
    launch_dir = Path(get_package_share_directory("perception_calibration")) / "launch"
    camera = LaunchConfiguration("camera")
    size = LaunchConfiguration("size")
    square = LaunchConfiguration("square")
    passed_on = {name: LaunchConfiguration(name) for name in PASSED_ON}

    return LaunchDescription(
        [
            DeclareLaunchArgument("robot_id", default_value="robot1"),
            DeclareLaunchArgument("camera", default_value="camera1"),
            DeclareLaunchArgument(
                "driver", default_value="v4l2_camera", choices=["v4l2_camera", "synthetic", "none"]
            ),
            DeclareLaunchArgument("image", default_value="image_raw"),
            DeclareLaunchArgument(
                "size", default_value="8x6", description="board inner corners, cols x rows"
            ),
            DeclareLaunchArgument("square", default_value="0.025", description="board square side, metres"),
            DeclareLaunchArgument(
                "camera_info_url",
                # ${ROS_HOME} is expanded by the driver's camera_info_manager, not by launch.
                default_value=["file://${ROS_HOME}/camera_info/", camera, ".yaml"],
                description="where COMMIT saves the result",
            ),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(launch_dir / "camera.launch.py")),
                launch_arguments={
                    **passed_on,
                    "camera_info_url": LaunchConfiguration("camera_info_url"),
                }.items(),
            ),
            Node(
                package="perception_calibration",  # camera_calibration's tool + upstream_fixes
                executable="cameracalibrator",
                name="cameracalibrator",
                namespace=[LaunchConfiguration("robot_id"), "/", camera],
                # No start-up wait for set_camera_info: the driver may still be starting, and some have none.
                arguments=["--size", size, "--square", square, "--camera_name", camera, "--no-service-check"],
                remappings=[
                    ("image", LaunchConfiguration("image")),
                    ("camera/set_camera_info", "set_camera_info"),
                ],
                output="screen",
            ),
        ]
    )
