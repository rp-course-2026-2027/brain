# youbot_moveit_config

MoveIt 2 configuration for the KUKA youBot (MAN-A, `brain` issue #33).

**This package is a skeleton until the Setup Assistant has run.** `config/` holds only a README, so
`demo.launch.py` and `planning_demo.launch.py` fail until `youbot.srdf` and the rest of the generated
files exist. `scripts/preflight.sh` tells you exactly what is missing.

## Prerequisites

- ROS 2 with MoveIt 2 (`ros2 pkg prefix moveit_core` must succeed).
- `youbot_description` (PLT, issue #36) providing the URDF, or a URDF copied into `config/youbot.urdf`.
- For trajectory execution only: `ros2_control` interfaces from PLT (issue #44).

## Generate the configuration

```bash
ros2 run moveit_setup_assistant moveit_setup_assistant --config_pkg \
  "$(ros2 pkg prefix youbot_moveit_config)/share/youbot_moveit_config"
```

Robot name `youbot`, package name `youbot_moveit_config`. The launch files here assume both, and
assume the URDF/SRDF are named `config/youbot.urdf` (or `.urdf.xacro`) and `config/youbot.srdf`.
What each generated file is for: see `config/README.md`.

## Run

| Command | Needs controllers | Use |
|---|---|---|
| `ros2 launch youbot_moveit_config planning_demo.launch.py` | no | first milestone: plan, inspect, no execution |
| `ros2 launch youbot_moveit_config move_group.launch.py` | no | headless planning for integration and tests |
| `ros2 launch youbot_moveit_config demo.launch.py` | yes (fake or real) | full RViz demo, available after Setup Assistant save |

Useful arguments:

```bash
ros2 launch youbot_moveit_config planning_demo.launch.py use_rviz:=false use_joint_state_gui:=false
ros2 launch youbot_moveit_config move_group.launch.py allow_trajectory_execution:=true
ros2 launch youbot_moveit_config move_group.launch.py virtual_joint_child:=base_link
ros2 launch youbot_moveit_config move_group.launch.py publish_virtual_joint_tf:=false
```

`virtual_joint_parent` / `virtual_joint_child` must match the virtual joint in the generated SRDF;
`base_footprint` is only the default guess for the youBot model.

## Execution

`allow_trajectory_execution` stays `false` until `ros2_control` controllers exist and MoveIt has a
controller list (`config/moveit_controllers.yaml`). Do not add a fake controller inside this package to
"make execution work": that hides the integration problem instead of solving it.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `FileNotFoundError: .../kinematics.yaml` | Setup Assistant has not run, or it saved to another package |
| `No planning group named ...` | SRDF groups differ from the ones in the RViz config |
| robot floats or TF errors at `base_footprint` | virtual joint frame mismatch, or a second publisher of `world -> base_footprint` |
| `planning_demo` starts but links do not appear | `use_joint_state_gui:=false` without `ros2_control` running |
| plan fails with "no IK solution" | KDL struggles on this arm; switch the group's IK plugin to TRAC-IK in `kinematics.yaml` |
