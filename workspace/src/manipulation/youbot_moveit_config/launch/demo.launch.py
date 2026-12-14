"""Full demo for a generated config: RViz, move_group, fake controllers.

Replaced by the MoveIt Setup Assistant output once the configuration is generated.
"""

from pathlib import Path

from moveit_configs_utils import MoveItConfigsBuilder
from moveit_configs_utils.launches import generate_demo_launch

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


def generate_launch_description():
    if not (CONFIG_DIR / "youbot.srdf").exists():
        raise RuntimeError(
            "youbot.srdf is missing: this package is a skeleton. Run\n"
            "  ros2 run moveit_setup_assistant moveit_setup_assistant\n"
            "and save the configuration into this package, or use "
            "planning_demo.launch.py for planning without controllers. "
            "See README.md."
        )

    moveit_config = MoveItConfigsBuilder(
        "youbot", package_name="youbot_moveit_config"
    ).to_moveit_configs()
    return generate_demo_launch(moveit_config)
