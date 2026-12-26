"""Contract tests for youbot_moveit_config based on docs/architecture.md and docs/manipulation/moveit-setup.md."""

from __future__ import annotations

import ast
import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = REPO_ROOT / "workspace" / "src" / "manipulation" / "youbot_moveit_config"
CONFIG_DIR = PKG_DIR / "config"
LAUNCH_DIR = PKG_DIR / "launch"

EXPECTED_ARM_JOINTS = [f"arm_joint_{i}" for i in range(1, 6)]
EXPECTED_GRIPPER_JOINTS = ["gripper_finger_joint_l", "gripper_finger_joint_r"]
REQUIRED_CONFIG_FILES = [
    "youbot.srdf",
    "kinematics.yaml",
    "joint_limits.yaml",
    "ompl_planning.yaml",
    "moveit.rviz",
    "moveit_controllers.yaml",
    "ros2_controllers.yaml",
    "initial_positions.yaml",
    "pilz_cartesian_limits.yaml",
]
LAUNCH_FILES = [
    "move_group.launch.py",
    "planning_demo.launch.py",
    "demo.launch.py",
]

HAS_MOVEIT_CONFIGS_UTILS = importlib.util.find_spec("moveit_configs_utils") is not None


def _load_yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{path.name} must parse to a YAML mapping"
    return data


def test_package_uses_universal_urdf_reference():
    assert not (CONFIG_DIR / "youbot.urdf").exists()
    assert not (CONFIG_DIR / "youbot.urdf.xacro").exists()

    setup_assistant = _load_yaml(PKG_DIR / ".setup_assistant")
    cfg = setup_assistant["moveit_setup_assistant_config"]
    assert cfg["URDF"]["package"] == "youbot_description"
    assert cfg["URDF"]["relative_path"] == "robots/youbot.urdf.xacro"
    assert cfg["SRDF"]["relative_path"] == "config/youbot.srdf"

    pkg_xml = ET.parse(PKG_DIR / "package.xml").getroot()
    exec_deps = {el.text.strip() for el in pkg_xml.findall("exec_depend") if el.text}
    assert "youbot_description" in exec_deps
    assert "moveit_configs_utils" in exec_deps
    assert "xacro" in exec_deps


def test_required_config_files_exist():
    for filename in REQUIRED_CONFIG_FILES:
        assert (CONFIG_DIR / filename).is_file(), f"Missing config/{filename}"


def test_srdf_groups_states_virtual_joint_and_eef_contract():
    srdf = ET.parse(CONFIG_DIR / "youbot.srdf").getroot()
    assert srdf.attrib["name"] == "youbot"

    groups = {g.attrib["name"]: g for g in srdf.findall("group")}
    assert {"arm", "gripper"} <= set(groups)

    arm_chain = groups["arm"].find("chain")
    assert arm_chain is not None
    assert arm_chain.attrib["base_link"] == "base_link"
    assert arm_chain.attrib["tip_link"] == "arm_link_5"

    gripper_joints = {j.attrib["name"] for j in groups["gripper"].findall("joint")}
    assert gripper_joints == set(EXPECTED_GRIPPER_JOINTS)

    states = {
        (s.attrib["group"], s.attrib["name"]): {
            j.attrib["name"]: float(j.attrib["value"]) for j in s.findall("joint")
        }
        for s in srdf.findall("group_state")
    }
    assert ("arm", "home") in states
    assert set(states[("arm", "home")]) == set(EXPECTED_ARM_JOINTS)
    assert ("gripper", "open") in states
    assert ("gripper", "closed") in states

    vj = srdf.find("virtual_joint")
    assert vj is not None
    assert vj.attrib["parent_frame"] == "world"
    assert vj.attrib["child_link"] == "base_footprint"

    eef = srdf.find("end_effector")
    assert eef is not None
    assert eef.attrib["parent_link"] == "arm_link_5"
    assert eef.attrib["group"] == "gripper"
    assert eef.attrib["parent_group"] == "arm"

    disabled_pairs = srdf.findall("disable_collisions")
    assert len(disabled_pairs) > 0


def test_kinematics_and_planning_contracts():
    kinematics = _load_yaml(CONFIG_DIR / "kinematics.yaml")
    assert "arm" in kinematics
    assert "gripper" not in kinematics
    assert kinematics["arm"]["position_only_ik"] is True

    ompl = _load_yaml(CONFIG_DIR / "ompl_planning.yaml")
    assert "arm" in ompl
    assert "gripper" in ompl

    limits = _load_yaml(CONFIG_DIR / "joint_limits.yaml")
    joint_limits = limits["joint_limits"]
    for joint in EXPECTED_ARM_JOINTS + EXPECTED_GRIPPER_JOINTS:
        assert joint in joint_limits
        assert joint_limits[joint]["has_velocity_limits"] is True
        assert joint_limits[joint]["max_velocity"] > 0

    initial = _load_yaml(CONFIG_DIR / "initial_positions.yaml")["initial_positions"]
    assert set(initial) == set(EXPECTED_ARM_JOINTS + EXPECTED_GRIPPER_JOINTS)


def test_l1b_controller_contract():
    moveit_ctrl = _load_yaml(CONFIG_DIR / "moveit_controllers.yaml")
    mgr = moveit_ctrl["moveit_simple_controller_manager"]
    assert set(mgr["controller_names"]) == {"arm_controller", "gripper_controller"}
    assert mgr["arm_controller"]["action_ns"] == "follow_joint_trajectory"
    assert mgr["arm_controller"]["joints"] == EXPECTED_ARM_JOINTS
    assert mgr["gripper_controller"]["action_ns"] == "follow_joint_trajectory"
    assert mgr["gripper_controller"]["joints"] == EXPECTED_GRIPPER_JOINTS

    ros2_ctrl = _load_yaml(CONFIG_DIR / "ros2_controllers.yaml")
    cm_params = ros2_ctrl["controller_manager"]["ros__parameters"]
    assert {"arm_controller", "gripper_controller", "joint_state_broadcaster"} <= set(
        cm_params
    )
    assert (
        ros2_ctrl["arm_controller"]["ros__parameters"]["joints"] == EXPECTED_ARM_JOINTS
    )
    assert (
        ros2_ctrl["gripper_controller"]["ros__parameters"]["joints"]
        == EXPECTED_GRIPPER_JOINTS
    )


def test_rviz_and_launch_namespace_tf_contract():
    rviz = _load_yaml(CONFIG_DIR / "moveit.rviz")
    vis = rviz["Visualization Manager"]
    assert vis["Global Options"]["Fixed Frame"] == "world"
    mp = next(
        d for d in vis["Displays"] if d["Class"] == "moveit_rviz_plugin/MotionPlanning"
    )
    for topic_key in ("Planning Scene Topic", "Robot Description"):
        assert not mp[topic_key].startswith("/")
    assert not mp["Planned Path"]["Trajectory Topic"].startswith("/")

    for name in LAUNCH_FILES:
        source = (LAUNCH_DIR / name).read_text(encoding="utf-8")
        ast.parse(source, filename=name)
        assert '"robot_id"' in source
        assert 'src="/tf", dst="tf"' in source
        assert 'src="/tf_static", dst="tf_static"' in source
        assert 'src="/planning_scene", dst="planning_scene"' in source
        assert (
            'src="/attached_collision_object"' in source
            and 'dst="attached_collision_object"' in source
        )


@pytest.mark.skipif(
    not HAS_MOVEIT_CONFIGS_UTILS,
    reason="ROS 2 MoveIt environment not sourced",
)
def test_moveit_configs_builder_matches_youbot_description_urdf():
    from moveit_configs_utils import MoveItConfigsBuilder

    configs = MoveItConfigsBuilder(
        "youbot", package_name="youbot_moveit_config"
    ).to_moveit_configs()
    urdf = ET.fromstring(configs.robot_description["robot_description"])
    srdf = ET.fromstring(
        configs.robot_description_semantic["robot_description_semantic"]
    )

    urdf_links = {el.attrib["name"] for el in urdf.findall("link")}
    urdf_joints = {el.attrib["name"]: el for el in urdf.findall("joint")}

    for dc in srdf.findall("disable_collisions"):
        assert dc.attrib["link1"] in urdf_links
        assert dc.attrib["link2"] in urdf_links

    initial = _load_yaml(CONFIG_DIR / "initial_positions.yaml")["initial_positions"]
    for joint_name, value in initial.items():
        joint_el = urdf_joints[joint_name]
        safety = joint_el.find("safety_controller")
        assert safety is not None
        soft_lo = float(safety.attrib["soft_lower_limit"])
        soft_hi = float(safety.attrib["soft_upper_limit"])
        assert soft_lo <= value <= soft_hi, (
            f"initial position {joint_name}={value} outside soft limits [{soft_lo}, {soft_hi}]"
        )
