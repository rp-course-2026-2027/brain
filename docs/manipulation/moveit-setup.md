# MoveIt setup for the KUKA youBot

Owner: MAN-A ([#33](https://github.com/rp-course-2026-2027/brain/issues/33) /
[#47](https://github.com/rp-course-2026-2027/brain/issues/47)).
Scope: L1A only (see `docs/architecture.md`, section 3). Skills (`ArmSendGoal`, `GripperSendGoal`) are
[#10](https://github.com/rp-course-2026-2027/brain/issues/10); dual-arm is
[#11](https://github.com/rp-course-2026-2027/brain/issues/11).

> This file is a living log: fill in the tables as you go, and keep every command that worked.

## 1. Task as written

| # | Item | Status |
|---|---|---|
| 1 | Try MoveIt with any robot | Done: Panda demo, checkpoints A1-A6 (2026-12-14) |
| 2 | When the KUKA youBot model is ready: set up MoveIt for it | blocked on `youbot_description` |
| 3 | Work in the `brain` repository | In progress: PR with these notes and the package skeleton |

`#33` and `#47` have identical text, label (`team-MAN-A`) and assignees. Treat them as one task and
record which one is closed.

## 2. Environment

| Item | Value |
|---|---|
| ROS 2 distro | Lyrical Luth (per [#1](https://github.com/rp-course-2026-2027/brain/issues/1)) |
| Base image / devcontainer | Ubuntu 26.04.1 (resolute), local install; devcontainer not used yet (INF [#3](https://github.com/rp-course-2026-2027/brain/issues/3), [#50](https://github.com/rp-course-2026-2027/brain/issues/50)) |
| MoveIt version | 2.15.2 (`ros-lyrical-moveit` 2.15.2-1resolute) |
| Machine / GPU | Lenovo Legion R7000 2021, RTX 3050 Mobile, 14 GB RAM, Ubuntu 26.04 (Wayland) |
| Date | 2026-12-13 |

Run `workspace/src/manipulation/youbot_moveit_config/scripts/preflight.sh` before blaming your own code:
it checks the distro, the MoveIt packages, and the config files this package expects.

## 3. Stage A: MoveIt on a stock robot

Robot: Franka Panda from `moveit_resources_panda_moveit_config` (works out of the box, nothing to build).

```bash
sudo apt install ros-$ROS_DISTRO-moveit ros-$ROS_DISTRO-moveit-resources-panda-moveit-config
ros2 launch moveit_resources_panda_moveit_config demo.launch.py
```

If the package name differs on this distro, look it up: `ros2 pkg list | grep moveit_resources`.

Checkpoints to hit, in order:

| # | Checkpoint | How you know it worked | Result |
|---|---|---|---|
| A1 | MotionPlanning display loads in RViz | robot visible, Planning tab present, no "no planning group" error | OK: panel shows tabs Context / Planning / Joints / Scene Objects / Stored Scenes / Stored States / Status; Displays -> MotionPlanning -> Planning Request is present |
| A2 | Drag the goal marker (Displays -> MotionPlanning -> Planning Request -> Query Goal State, toolbar tool `Interact`) and press Plan | a ghost trajectory appears, Planned Path panel lists waypoints | OK: 20 successful plans in one session, 0.012-0.024 s each (`~/.ros/log/latest/launch.log`) |
| A3 | Plan to a joint goal (Joints tab sliders) and to `<random valid>` | plan succeeds, or fails with a real reason (unreachable, collision) | OK: `<random valid>` plans succeed; setting `panda_joint6` to -1 deg fails: goal state self-collision `panda_hand` - `panda_link5` (`Goal state colliding links`, OMPL: `Unable to sample any valid states for goal tree`) |
| A4 | Execute (fake controllers) | robot moves in RViz, Execution tab reports success | OK: 1x `Execute request success`, 3x `Plan and Execute request complete`; replaying a finished plan aborts with `Invalid Trajectory: start point deviates from current robot state` |
| A5 | Collision behaviour | plan through a table/box in the scene, see it route around | OK: Box added in Scene Objects; plans route around it; forcing the goal inside the box makes Plan fail (6 aborted requests in the 2026-12-14 session) |
| A6 | Inspect the interfaces | `ros2 action list \| grep move_action`, `ros2 topic list \| grep planning_scene` | OK: `/joint_states` ~100 Hz; nodes /move_group /robot_state_publisher /controller_manager; actions /move_action /execute_trajectory; controllers joint_state_broadcaster + panda_arm_controller + panda_hand_controller active (`ros2 control list_controllers`) |

Notes to write down here (distro quirks, missing packages, headless/no-GPU workarounds, RViz plugin errors):

```
- RViz output goes to ~/.ros/log/latest/launch.log (the launch file uses output="log"), not to the terminal.
  Planning time: grep "time taken to generate plan" ~/.ros/log/latest/launch.log
- MoveIt 2 has no "Interactive Marker" entry in the Goal State combo box; the goal is set by dragging
  the orange marker (Displays -> MotionPlanning -> Planning Request -> Query Goal State).
- Replaying an old plan after a successful execution aborts with
  "Invalid Trajectory: start point deviates from current robot state"; plan again before executing.
- `ros2 topic hz` runs until Ctrl+C; for a bounded check use `timeout 5 ros2 topic hz /joint_states`.
- Failure reasons are not shown in the RViz status label (`Failed`); they are in the tab hidden behind `>>`
  (Status: `Goal state colliding links: ...`) and in the move_group log (`~/.ros/log/move_group_*.log`).
- Setting panda_joint6 to -1 deg (its lower limit is -1.0027 deg) folds the hand onto link5: the goal state
  is in self-collision and OMPL fails with `Unable to sample any valid states for goal tree`.
- Harmless on start-up: "Action server: /recognize_objects not available" (perception is not running),
  "Could not open file: ~/.rviz2/persistent_settings" (first run only).
```

## 4. Stage B: youBot configuration

### 4.1 Inputs

| Input | Source | Status |
|---|---|---|
| URDF (`base + 2 arms`) | PLT [#36](https://github.com/rp-course-2026-2027/brain/issues/36) / `youbot_description` repo | TODO |
| Camera and lidar links | PLT [#37](https://github.com/rp-course-2026-2027/brain/issues/37) | optional for MoveIt |
| `ros2_control` tags + controllers | PLT [#44](https://github.com/rp-course-2026-2027/brain/issues/44) | needed for execution only |
| Joint names, limits, TCP frame | read from the URDF, do not invent them | TODO |

### 4.2 Generate the config

```bash
ros2 run moveit_setup_assistant moveit_setup_assistant --config_pkg \
  $(ros2 pkg prefix youbot_moveit_config)/share/youbot_moveit_config
```

Robot name `youbot` and package name `youbot_moveit_config` are assumed by the launch files. Keep them.

Order of work in the Setup Assistant:

1. **Load URDF** — point at `youbot_description`, save the copy into `config/`.
2. **Self-collisions** — generate the matrix (this is the "ready to use tool" from
   [#9](https://github.com/rp-course-2026-2027/brain/issues/9)). Check that adjacent-link pairs are
   disabled and that the two arms do not disable each other.
3. **Virtual joints** — `world` -> `base_footprint` (matches the launch default; change the launch
   arguments if the model root link differs).
4. **Planning groups** — `arm` (chain `base_link` -> last arm link, IK: KDL first, then TRAC-IK if KDL
   is too slow), `gripper` (the two finger joints). Add a `home` named pose.
5. **Robot poses** — `home`, `folded`, and one pose per task you can already foresee.
6. **End effectors** — attach `gripper` to `arm`.
7. **Passive joints** — none expected; verify.
8. **ros2_control URDF** — add only if PLT's controller interface is ready.
9. **Controllers** — `arm_controller` (`joint_trajectory_controller`), `gripper_controller`
   (`joint_trajectory_controller` or `gripper_action_controller`), `joint_state_broadcaster`.
10. **Launch files** — let it generate them; it writes `demo.launch.py` and friends into `launch/`.
11. **Save** — into the package. The package is then "generated": `.setup_assistant` exists.

### 4.3 Run it

```bash
ros2 launch youbot_moveit_config planning_demo.launch.py     # no controllers, planning only
ros2 launch youbot_moveit_config demo.launch.py              # after Setup Assistant save
ros2 launch youbot_moveit_config move_group.launch.py        # headless, for integration
```

Planning works before `ros2_control` exists; execution does not. Do not work around that with a fake
controller inside this package — wire it to PLT's interface instead.

### 4.4 Validation

| # | Check | Result |
|---|---|---|
| B1 | `planning_demo` starts, robot in RViz matches the URDF | TODO |
| B2 | Plan to `home`, plan to a pose goal, no self-collision false positives | TODO |
| B3 | Both arms (if the model has two) can be planned independently | TODO |
| B4 | `demo.launch.py` executes a trajectory end to end | TODO |
| B5 | Namespace/TF rules from `architecture.md` section 6 hold when launched under `/<robot_id>/` | TODO |

## 5. Contract with the rest of `brain`

MoveIt is internal to L1A: it is reached through the skills layer, not directly by the mission executor.

| Interface | Direction | Notes |
|---|---|---|
| `/move_action` (`moveit_msgs/action/MoveGroup`) | skill -> MoveIt | what `ArmSendGoal` / `GripperSendGoal` will call |
| `/compute_ik`, `/compute_fk` | skill -> MoveIt | for gripper pose targets |
| `/monitored_planning_scene` | MoveIt -> RViz, world model | keep published |
| `/<robot_id>/joint_states`, `/<robot_id>/tf` | PLT -> MoveIt | remap, no frame prefixes inside the robot |
| `arm_controller/follow_joint_trajectory` | MoveIt -> ros2_control | execution path |

If any of this differs from `docs/architecture.md`, update that document in the same PR.

## 6. Open questions

| Question | Who | Answer |
|---|---|---|
| `#33` vs `#47`: close one as duplicate | MAN lead | TODO |
| Does `#53` (Integrate youBot to MoveIt) belong to MAN-A, or is it the same deliverable? | MAN lead | TODO |
| When is `youbot_description` usable, and does it include `ros2_control` tags? | PLT | TODO |
| Does the MoveIt package live in `brain/workspace/src` directly, or in a sibling `moveit_*` repo added as a submodule (see #1)? | INF | TODO |
| Is a Python MoveIt interface required for MAN-A as in #52? | course lead | TODO |
| Which demo robot does the course accept for "try MoveIt with any robot"? | course lead | TODO |

## 7. Definition of done

- [ ] Stage A done: Panda demo planned and executed, notes in section 3.
- [ ] Stage B done: `youbot_moveit_config` generated from the real URDF, planning validated.
- [ ] `planning_demo.launch.py` and `move_group.launch.py` start cleanly on a fresh container.
- [ ] Self-collision matrix generated and reviewed.
- [ ] `demo.launch.py` executes a trajectory on PLT's controllers (or the blocker is documented).
- [ ] `docs/architecture.md` updated if any interface or package path changed.
- [ ] PR open, linked to the issue, description has what/why/how verified.

## 8. References

- MoveIt 2 tutorials: <https://moveit.picknik.ai/main/index.html>
- MoveIt Setup Assistant: <https://moveit.picknik.ai/main/doc/examples/setup_assistant/setup_assistant_tutorial.html>
- Setup Assistant generated packages: <https://moveit.picknik.ai/main/doc/examples/setup_assistant/setup_assistant_tutorial.html#generating-the-moveit-configuration>
- Planning with RViz: <https://moveit.picknik.ai/main/doc/tutorials/quickstart_in_rviz/quickstart_in_rviz_tutorial.html>
- `moveit_configs_utils`: <https://github.com/moveit/moveit2/tree/main/moveit_configs_utils>
- ROS 1 youBot description (porting reference): <https://github.com/youbot/youbot_description>

## Document revisions

| Date | Description |
|---|---|
| 2026-12-07 | Initial skeleton: stage plan, contract, open questions |
