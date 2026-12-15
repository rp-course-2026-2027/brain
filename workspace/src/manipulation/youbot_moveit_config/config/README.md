# config

MoveIt 2 configuration files for the single-arm KUKA youBot. The URDF is **not** copied here:
`../.setup_assistant` points `MoveItConfigsBuilder` directly at
`youbot_description/robots/youbot.urdf.xacro` so this package stays decoupled from upstream URDF
updates.

Files in this directory:

| File | Purpose | Notes |
|---|---|---|
| `youbot.srdf` | groups (`arm`, `gripper`), virtual joint (`world -> base_footprint`), named states (`home`, `open`, `closed`), end effector, self-collision matrix | 83 `disable_collisions` pairs generated with `collisions_updater` and reviewed against the 21-link URDF |
| `kinematics.yaml` | IK solver per group | `arm` uses KDL with `position_only_ik: true` (5-DOF arm); `gripper` is omitted because two fingers form a tree, not a chain |
| `joint_limits.yaml` | velocity/acceleration limits and default scaling (`0.1`) | velocities match URDF; accelerations are conservative initial values |
| `moveit.rviz` | RViz layout for `planning_demo.launch.py` and `demo.launch.py` | uses relative topic names and `world` fixed frame |
| `ompl_planning.yaml` | OMPL planner configs for `arm` and `gripper` | defaults to `RRTConnectkConfigDefault` |
| `pilz_cartesian_limits.yaml` | Cartesian limits for Pilz Industrial Motion Planner | required because `MoveItConfigsBuilder` auto-loads the Pilz pipeline |
| `ros2_controllers.yaml` | proposed `controller_manager` + controller parameters | execution only; pending PLT #44 |
| `moveit_controllers.yaml` | MoveIt SimpleControllerManager mapping | proposed `arm_controller` / `gripper_controller`; pending PLT #44 |
| `initial_positions.yaml` | default valid joint positions (`home`) | passed as `zeros` to `joint_state_publisher_gui` so start states stay inside URDF soft limits |
| `../.setup_assistant` | Setup Assistant metadata | references `youbot_description/robots/youbot.urdf.xacro` and `config/youbot.srdf` |

## Regenerating the self-collision matrix

Whenever link meshes or joint limits change in `youbot_description`, expand the xacro to a
temporary URDF and re-run MoveIt's `collisions_updater`:

```bash
xacro "$(ros2 pkg prefix youbot_description)/share/youbot_description/robots/youbot.urdf.xacro" \
  > /tmp/youbot_resolved.urdf
ros2 run moveit_setup_assistant collisions_updater \
  --urdf /tmp/youbot_resolved.urdf \
  --srdf "$(pwd)/config/youbot.srdf" \
  --output "$(pwd)/config/youbot.srdf" \
  --default --always --trials 100000
rm -f /tmp/youbot_resolved.urdf
```

Review the diff in `config/youbot.srdf` afterward to confirm that all adjacent links are disabled
and no reachable self-collision pair is disabled by mistake.
