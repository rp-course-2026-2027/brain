import re
from collections.abc import Iterable

ROBOT_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
MAX_ROS_DOMAIN_ID = 232

PUBLIC_TELEMETRY_TOPICS: tuple[str, ...] = (
    "heartbeat",
    "diagnostics",
    "tf",
    "tf_static",
)
PUBLIC_RPC_SERVICES: tuple[str, ...] = ("mission_cmd",)
LOCAL_ONLY_SENSOR_TOPICS: tuple[str, ...] = (
    "camera1/image_raw",
    "camera2/image_raw",
    "lidar1/scan",
    "lidar2/scan",
)
REQUIRED_TF_LINKS: tuple[tuple[str, str], ...] = (
    ("map", "odom"),
    ("odom", "base_link"),
    ("base_link", "camera1_link"),
    ("base_link", "lidar1_link"),
)


def validate_robot_id(robot_id: str) -> str:
    if not isinstance(robot_id, str):
        raise TypeError(f"Invalid robot_id {robot_id!r}: expected str")
    if not ROBOT_ID_PATTERN.fullmatch(robot_id):
        raise ValueError(
            f"Invalid robot_id {robot_id!r}: expected snake_case identifier matching "
            f"{ROBOT_ID_PATTERN.pattern}"
        )
    return robot_id


def validate_domain_id(domain_id: int) -> int:
    if isinstance(domain_id, bool) or not isinstance(domain_id, int):
        raise TypeError(f"Invalid domain_id {domain_id!r}: expected integer")
    if not (0 <= domain_id <= MAX_ROS_DOMAIN_ID):
        raise ValueError(
            f"Invalid domain_id {domain_id}: must be in 0..{MAX_ROS_DOMAIN_ID}"
        )
    return domain_id


def robot_map_y_offset(robot_id: str) -> float:
    validate_robot_id(robot_id)
    suffix = robot_id.rsplit("_", 1)[-1]
    if suffix.isdigit() and int(suffix) > 0:
        return float(int(suffix))
    checksum = sum(ord(ch) for ch in robot_id) % 50 + 10
    return float(checksum)


def find_prefixed_frames(
    frame_ids: Iterable[str], robot_ids: Iterable[str]
) -> list[str]:
    clean_rids = [validate_robot_id(rid) for rid in robot_ids]
    violations: set[str] = set()
    for raw_frame in frame_ids:
        if not raw_frame or "/" in raw_frame or any(ch.isspace() for ch in raw_frame):
            violations.add(raw_frame)
            continue
        for rid in clean_rids:
            if frame_has_robot_prefix(raw_frame, rid):
                violations.add(raw_frame)
    return sorted(violations)


def frame_has_robot_prefix(frame: str, robot_id: str) -> bool:
    if frame == robot_id:
        return True
    return frame.startswith((f"{robot_id}_", f"{robot_id}-", f"{robot_id}."))


def find_cross_robot_topics(
    visible_topics: Iterable[str],
    own_robot_id: str,
    peer_robot_ids: Iterable[str],
) -> list[str]:
    validate_robot_id(own_robot_id)
    peer_prefixes = tuple(f"/{validate_robot_id(pid)}/" for pid in peer_robot_ids)
    if not peer_prefixes:
        return []
    return sorted(topic for topic in visible_topics if topic.startswith(peer_prefixes))
