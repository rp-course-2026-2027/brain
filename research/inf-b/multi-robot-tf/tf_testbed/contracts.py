import math
import re
from collections.abc import Iterable

ROBOT_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
SHARED_ROOT_FRAME = "map"

CANONICAL_ROBOT_FRAMES: tuple[str, ...] = (
    "map",
    "odom",
    "base_link",
    "arm1_base_link",
    "arm1_ee_link",
    "arm2_base_link",
    "arm2_ee_link",
    "camera1_link",
    "camera2_link",
    "lidar1_link",
    "lidar2_link",
)

EXPECTED_YOUBOT_KINEMATIC_TARGETS: tuple[str, ...] = (
    "odom",
    "base_link",
    "arm1_ee_link",
    "arm2_ee_link",
    "camera1_link",
    "camera2_link",
    "lidar1_link",
    "lidar2_link",
)


def validate_robot_id(robot_id: str) -> str:
    if not isinstance(robot_id, str):
        raise TypeError(f"Expected str robot_id, got {robot_id!r}")
    if not ROBOT_ID_RE.fullmatch(robot_id):
        raise ValueError(f"Invalid snake_case robot_id: {robot_id!r}")
    return robot_id


def robot_map_y(robot_id: str) -> float:
    validate_robot_id(robot_id)
    suffix = robot_id.rsplit("_", 1)[-1]
    if suffix.isdigit() and int(suffix) > 0:
        return float(int(suffix))
    return float(sum(ord(ch) for ch in robot_id) % 50 + 10)


def find_frame_prefix_violations(
    frame_ids: Iterable[str], robot_ids: Iterable[str]
) -> list[str]:
    clean_ids = [validate_robot_id(rid) for rid in robot_ids]
    bad: set[str] = set()
    for frame in frame_ids:
        if not frame or "/" in frame or any(ch.isspace() for ch in frame):
            bad.add(frame)
            continue
        for rid in clean_ids:
            if frame == rid or frame.startswith((f"{rid}_", f"{rid}-", f"{rid}.")):
                bad.add(frame)
    return sorted(bad)


def prefix_frame_for_viz(
    robot_id: str, frame_id: str, shared_root: str = SHARED_ROOT_FRAME
) -> str:
    rid = validate_robot_id(robot_id)
    clean = frame_id.lstrip("/")
    if not clean:
        raise ValueError("frame_id must be non-empty")
    if clean == shared_root:
        return shared_root
    if clean.startswith(f"{rid}/"):
        return clean
    return f"{rid}/{clean}"


def evaluate_tf_scenario(scenario: str, result: dict) -> list[str]:
    errors: list[str] = []
    if scenario == "global-tf-collision":
        if result.get("global_tf_publishers", 0) < 2:
            errors.append("expected >=2 competing publishers on global /tf")
        if result.get("distinct_base_link_y_buckets", 0) < 2:
            errors.append(
                "expected conflicting map->base_link y-positions on global /tf"
            )
        return errors

    if scenario != "namespaced-tf-zenoh":
        raise KeyError(f"Unknown TF scenario: {scenario!r}")

    if result.get("global_tf_publishers", -1) != 0:
        errors.append(
            f"expected 0 publishers on global /tf, got {result.get('global_tf_publishers')}"
        )
    if result.get("global_tf_static_publishers", -1) != 0:
        errors.append(
            "expected 0 publishers on global /tf_static, "
            f"got {result.get('global_tf_static_publishers')}"
        )
    if result.get("frame_prefix_violations"):
        errors.append(
            f"unprefixed frame violation: {result['frame_prefix_violations']}"
        )

    robots = result.get("robots", {})
    for rid in ("robot_1", "robot_2", "robot_3"):
        r = robots.get(rid)
        if not isinstance(r, dict):
            errors.append(f"missing robot result for {rid}")
            continue
        if not r.get("all_targets_resolved", False):
            errors.append(f"{rid} failed to resolve all URDF kinematic targets")
        expected_y = robot_map_y(rid)
        actual_y = r.get("base_link_map_y")
        if actual_y is None or not math.isclose(actual_y, expected_y, abs_tol=0.05):
            errors.append(f"{rid} base_link_map_y={actual_y}, expected {expected_y}")

    fleet_viz = result.get("fleet_viz", {})
    if not fleet_viz.get("all_robots_resolved", False):
        errors.append("operator-side /fleet/tf relay failed to resolve all 3 robots")
    for rid in ("robot_1", "robot_2", "robot_3"):
        viz_y = fleet_viz.get("robot_arm1_ee_y", {}).get(rid)
        expected_y = robot_map_y(rid) + 0.08
        if viz_y is None or not math.isclose(viz_y, expected_y, abs_tol=0.05):
            errors.append(
                f"fleet_viz {rid}/arm1_ee_link y={viz_y}, expected {expected_y}"
            )
    return errors
