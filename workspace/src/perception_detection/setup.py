from glob import glob

from setuptools import find_packages, setup

package_name = "perception_detection"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["tests", "tests.*"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
        (f"share/{package_name}/config", glob("config/*.yaml")),
        (f"share/{package_name}/launch", glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="team-PER",
    maintainer_email="todo@example.com",
    description="Batch object detection (cubes and general objects) for the perception pipeline.",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "detection_node = perception_detection.detection_node:main",
        ],
    },
)
