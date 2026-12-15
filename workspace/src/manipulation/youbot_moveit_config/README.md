# youbot_moveit_config

MoveIt 2 configuration for the single-arm KUKA youBot (MAN-A, `brain` issue #33).

This package provides a working single-arm MoveIt 2 configuration (`arm` + `gripper`) that loads
`robots/youbot.urdf.xacro` directly from the `youbot_description` package via `.setup_assistant`
(no static URDF copy is committed here). Planning works out of the box; trajectory execution waits
on `ros2_control` hardware tags from PLT (issue #44). Run `scripts/preflight.sh` to verify the
environment and all required files.

## Prerequisites

- ROS 2 with MoveIt 2 (`ros2 pkg prefix moveit_core` must succeed).
- `youbot_description` (PLT, issue #36) installed in the workspace, providing `robots/youbot.urdf.xacro`.
- For trajectory execution only: `ros2_control` interfaces from PLT (issue #44).

## Regenerate or edit the configuration

```bash
ros2 run moveit_setup_assistant moveit_setup_assistant --config_pkg \
  "$(ros2 pkg prefix youbot_moveit_config)/share/youbot_moveit_config"
```

Robot name `youbot` and package name `youbot_moveit_config` are assumed by the launch files.
`.setup_assistant` points `MoveItConfigsBuilder` to `youbot_description/robots/youbot.urdf.xacro`
and `config/youbot.srdf`. See `config/README.md` for what each config file does and how to
regenerate the self-collision matrix.

## Run

| Command | Needs controllers | Use |
|---|---|---|
| `ros2 launch youbot_moveit_config planning_demo.launch.py` | no | RViz + `joint_state_publisher_gui` + `move_group` (plan-only) |
| `ros2 launch youbot_moveit_config move_group.launch.py` | no | headless planning for integration and tests |
| `ros2 launch youbot_moveit_config demo.launch.py` | yes (PLT #44) | full RViz + `move_group` + `ros2_control_node` + controller spawners |

Useful arguments:

```bash
ros2 launch youbot_moveit_config planning_demo.launch.py use_rviz:=false use_joint_state_gui:=false
ros2 launch youbot_moveit_config move_group.launch.py robot_id:=youbot_1
ros2 launch youbot_moveit_config move_group.launch.py allow_trajectory_execution:=true
ros2 launch youbot_moveit_config move_group.launch.py virtual_joint_child:=base_link
ros2 launch youbot_moveit_config move_group.launch.py publish_virtual_joint_tf:=false
```

### Robot namespace and TF (`docs/architecture.md` section 6)

Pass `robot_id:=<id>` (for example `robot_id:=youbot_1`) to any launch file to run all nodes,
topics, services, and actions under `/<robot_id>/`. `/tf`, `/tf_static`, `/planning_scene`, and
`/attached_collision_object` are remapped to relative names inside `/<robot_id>/`, while TF frame
names stay unprefixed (`world`, `base_footprint`, `base_link`, etc.). Leave `robot_id` empty
(default) to launch in the root namespace `/`.

`virtual_joint_parent` / `virtual_joint_child` must match the virtual joint in `config/youbot.srdf`
(`world -> base_footprint`).

## Execution

`allow_trajectory_execution` stays `false` in `move_group.launch.py` and `planning_demo.launch.py`
until PLT (#44) adds `<ros2_control>` tags to `youbot_description`. `demo.launch.py` enables
execution and starts `ros2_control_node` + spawners (`joint_state_broadcaster`, `arm_controller`,
`gripper_controller`), which currently report `no 'ros2_control' tag found in the URDF` until #44
lands. Do not add a fake controller inside this package to work around that.

## Verification

```bash
scripts/preflight.sh
pytest tests/unit/test_youbot_moveit_config.py   # from brain repo root
```

## Troubleshooting

| Symptom | Cause |
|---|---|
| `youbot_description` not found | Build and source `youbot_description` in the workspace before launching |
| `No planning group named ...` | SRDF groups differ from the ones in `config/moveit.rviz` (`arm`, `gripper`) |
| robot floats or TF errors at `base_footprint` | virtual joint frame mismatch, or a second publisher of `world -> base_footprint` |
| `planning_demo` starts but links do not appear | `use_joint_state_gui:=false` without `ros2_control` or another `/joint_states` publisher |
| start state rejected by `CheckStartStateBounds` | URDF soft limits exclude exact `0.0` on arm/finger joints; initialize to `config/initial_positions.yaml` (`home`) |
| pose goal fails with "no IK solution" | The youBot arm has 5 DOF; `config/kinematics.yaml` enables `position_only_ik: true` for KDL. Switch to TRAC-IK if tighter orientation IK is needed |
