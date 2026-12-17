from tf_testbed.contracts import SHARED_ROOT_FRAME, prefix_frame_for_viz


def rewrite_transform_frames(
    robot_id: str,
    parent_frame: str,
    child_frame: str,
    shared_root: str = SHARED_ROOT_FRAME,
) -> tuple[str, str]:
    new_parent = prefix_frame_for_viz(robot_id, parent_frame, shared_root=shared_root)
    new_child = prefix_frame_for_viz(robot_id, child_frame, shared_root=shared_root)
    return new_parent, new_child
