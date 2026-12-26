from glob import glob

from setuptools import find_packages, setup

package_name = "perception_calibration"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["tests", "tests.*"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
        (f"share/{package_name}/config", glob("config/*.yaml")),
        (f"share/{package_name}/config/camera_info", glob("config/camera_info/*.yaml")),
        (f"share/{package_name}/launch", glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="team-PER",
    maintainer_email="todo@example.com",
    description="Camera intrinsics calibration on standard ROS 2 camera topics, for any camera driver.",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "synthetic_camera = perception_calibration.synthetic_camera:main",
            "compare_calibration = perception_calibration.compare:main",
            "make_board = perception_calibration.board:main",
            "cameracalibrator = perception_calibration.upstream_fixes:cameracalibrator",
            "cameracheck = perception_calibration.upstream_fixes:cameracheck",
        ],
    },
)
