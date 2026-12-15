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
| 2 | When the KUKA youBot model is ready: set up MoveIt for it | Single-arm done (plan-only, B1/B2/B5 verified against both `youbot_description` PR #1 and PR #2); B3 dual-arm (#11) and B4 execution (PLT #44) remain |
| 3 | Work in the `brain` repository | In progress: single-arm `youbot_moveit_config` and Stage B notes ready on local branch |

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
| URDF (`base + 2 arms`) | PLT [#36](https://github.com/rp-course-2026-2027/brain/issues/36) / `youbot_description` repo | Referenced directly via `.setup_assistant` (`youbot_description/robots/youbot.urdf.xacro`); validated identically against both `fork-grigorii/main` (PR #1) and `origin/ros2-compatibility-ci` (PR #2). Dual-arm (`youbot_dual_arm.urdf.xacro`) is not configured yet (#11). |
| Camera and lidar links | PLT [#37](https://github.com/rp-course-2026-2027/brain/issues/37) | optional for MoveIt |
| `ros2_control` tags + controllers | PLT [#44](https://github.com/rp-course-2026-2027/brain/issues/44) | needed for execution only |
| Joint names, limits, TCP frame | read from the URDF, do not invent them | From URDF: `arm_joint_1..5` revolute (soft limits 0.01..limit-0.01 rad), `gripper_finger_joint_l/r` prismatic 0..0.0115 m (soft 0.001..0.011 m), root `base_footprint`, flange `arm_link_5` |

### 4.2 Generate the config

```bash
ros2 run moveit_setup_assistant moveit_setup_assistant --config_pkg \
  $(ros2 pkg prefix youbot_moveit_config)/share/youbot_moveit_config
```

Robot name `youbot` and package name `youbot_moveit_config` are assumed by the launch files. Keep them.

Order of work in the Setup Assistant:

1. **Load URDF** — point at `youbot_description/robots/youbot.urdf.xacro` (referenced via `.setup_assistant`, no static copy in `config/`).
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
ros2 launch youbot_moveit_config demo.launch.py              # with ros2_control (requires PLT #44)
ros2 launch youbot_moveit_config move_group.launch.py        # headless, for integration
```

Planning works before `ros2_control` exists; execution does not. Do not work around that with a fake
controller inside this package — wire it to PLT's interface instead.

### 4.4 Validation

| # | Check | Result |
|---|---|---|
| B1 | `planning_demo` starts, robot in RViz matches the URDF | OK (2026-12-15): MotionPlanning status Ok, planning group `arm`, youBot model + meshes show |
| B2 | Plan to `home`, plan to a pose goal, no self-collision false positives | OK (2026-12-15): verified `home` named state (62 pts, 0.015 s), 6-DOF pose goal (262 pts, 0.066 s, pos err 4.5 mm), position-only pose goal (62 pts, 0.003 s, pos err 2.5 mm), gripper `open`/`closed`, `/check_state_validity` (`home` valid; folded arm detects `arm_link_0` vs `arm_link_4/5/gripper_palm_link`), and full 83-pair SRDF collision matrix audit. Requires `position_only_ik: true` in `kinematics.yaml` for the 5-DOF arm. |
| B3 | Both arms (if the model has two) can be planned independently | TODO (#11): config covers single-arm `youbot.urdf.xacro`; `youbot_dual_arm.urdf.xacro` has `arm_*` + `arm_2_*` |
| B4 | `demo.launch.py` executes a trajectory end to end | Blocked on PLT #44 (`ros2_control`): `demo.launch.py` starts `move_group` and `ros2_control_node` cleanly, and `controller_manager` reports `no 'ros2_control' tag found in the URDF` |
| B5 | Namespace/TF rules from `architecture.md` section 6 hold when launched under `/<robot_id>/` | OK (2026-12-15): `robot_id:=youbot_1` puts all nodes/topics/actions under `/youbot_1/`, remaps `/tf`, `/tf_static`, `/planning_scene`, and `/attached_collision_object` with 0 global topic leaks and unprefixed frames (`world -> base_footprint`), and passes the full B2 planning suite under `/youbot_1` on both `youbot_description` PR branches |


### 4.5 Stage B progress — 2026-12-15 (local)

- Decoupled `youbot_moveit_config` from any static URDF copy: removed `config/youbot.urdf`, updated
  `.setup_assistant` to reference `package: youbot_description`, `relative_path: robots/youbot.urdf.xacro`,
  added `<exec_depend>youbot_description</exec_depend>` to `package.xml`, and updated `scripts/preflight.sh`
  to check `youbot_description/robots/youbot.urdf.xacro`.
- Config files in `youbot_moveit_config/config/`:
  `youbot.srdf` (groups `arm`, `gripper`; states `home`, `open`, `closed`; end effector `gripper`;
  virtual joint `world -> base_footprint`; 83 `disable_collisions` entries from
  `collisions_updater --default --always --trials 100000`),
  `kinematics.yaml` (`arm`: KDL with `position_only_ik: true`), `joint_limits.yaml` (URDF velocities;
  acceleration values are conservative guesses), `ompl_planning.yaml`, `moveit.rviz`,
  `moveit_controllers.yaml`, `ros2_controllers.yaml`, `initial_positions.yaml`,
  `pilz_cartesian_limits.yaml`, `.setup_assistant`.
- Self-collision matrix review: audited all 21 URDF links (17 with collision geometry, 136 pairs).
  All 83 disabled pairs (16 Adjacent + 67 Never) reference valid URDF links, 0 adjacent colliding
  pairs are left enabled, and all 53 reachable collision pairs (`arm_link_3/4/5` and `gripper_*`
  against `base_link`, `plate_link`, front wheels, front laser, and proximal arm links) remain
  actively checked. Confirmed `/check_state_validity` flags a folded arm colliding with `arm_link_0`.
- 5-DOF IK note: with default 6-DOF KDL (`position_only_ik: false`), `/move_action` pose goals
  failed with `Unable to sample any valid states for goal tree` because OMPL samples perturbed 6-DOF
  poses off the 5-DOF reachable manifold. Enabling `position_only_ik: true` in `kinematics.yaml`
  made both 6-DOF pose goals (`PositionConstraint` + `OrientationConstraint`) and position-only
  goals succeed in <0.08 s. Caveat: direct `/compute_ik` calls now solve 3D position only; for
  orientation-constrained goals in L2 skills (#10), pass an `OrientationConstraint` to `/move_action`
  or evaluate TRAC-IK / analytical 5-DOF IK.
- `home` = `arm_joint_1..5 = 0.5, 0.5, -1.0, 0.5, 0.5`, fingers `0.005`; valid per
  `/check_state_validity`. Note: URDF `safety_controller` soft limits exclude exact 0, so zero-pose
  is out of bounds for MoveIt (`CheckStartStateBounds`).
- Kinematics YAML must not list `gripper` for KDL: the gripper group is a tree (two fingers), not a
  chain -> `Group 'gripper' is not a chain`. Only `arm` is listed.
- Launch updates:
  - `move_group.launch.py`, `planning_demo.launch.py`, and `demo.launch.py` all accept `robot_id`
    (empty by default) and remap `/tf`, `/tf_static`, `/planning_scene`, and
    `/attached_collision_object` into relative names under `/<robot_id>/` (B5).
  - `move_group.launch.py` sets `publish_robot_description(_semantic): true`; `planning_demo.launch.py`
    passes robot description + semantic parameters to RViz and feeds `initial_positions.yaml` as
    `zeros` to `joint_state_publisher_gui`.
  - `demo.launch.py` replaced the broken `generate_demo_launch()` call (which failed with missing
    `rsp.launch.py`) with a self-contained launch of `move_group.launch.py`
    (`allow_trajectory_execution:=true`), `ros2_control_node`, controller spawners, and RViz.
    Smoke-tested headless: `move_group` starts cleanly and `controller_manager` reports the exact
    PLT #44 blocker (`no 'ros2_control' tag found in the URDF`).
- Dual-branch verification: built isolated workspaces in `/tmp/youbot_val/{fork,ci}` from both
  `fork-grigorii/main` (PR #1) and `origin/ros2-compatibility-ci` (PR #2). Both passed `colcon build`,
  `preflight.sh`, `pytest tests/unit/test_youbot_moveit_config.py` (7 passed), SRDF link/pair audit,
  and the full B2 + B5 (`/youbot_1`) planning suite with 0 failures.
- Controllers in `moveit_controllers.yaml` / `ros2_controllers.yaml` (`arm_controller`,
  `gripper_controller`, `joint_state_broadcaster`) are our proposed names pending PLT #44, not tested.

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
| When is `youbot_description` usable, and does it include `ros2_control` tags? | PLT | For now using `fork-grigorii/main` (PR #1, unmerged, description-only, no `ros2_control` tags). PR #2 is the CI variant. |
| Is referencing `youbot_description/robots/youbot.urdf.xacro` via `.setup_assistant` (no static `config/youbot.urdf` copy, adding `exec_depend` on `youbot_description`) acceptable? | course lead / MAN lead | Proposed in this commit; validated on both `youbot_description` PR #1 and PR #2 |
| Does the MoveIt package live in `brain/workspace/src` directly, or in a sibling `moveit_*` repo added as a submodule (see #1)? | INF | TODO |
| Is a Python MoveIt interface required for MAN-A as in #52? | course lead | TODO |
| Which demo robot does the course accept for "try MoveIt with any robot"? | course lead | TODO |

## 7. Definition of done

- [x] Stage A done: Panda demo planned and executed, notes in section 3.
- [x] Stage B done (single-arm): `youbot_moveit_config` references `youbot_description` xacro, B1/B2/B5 planning validated across both `youbot_description` PR branches (dual-arm B3 tracked in #11).
- [x] `planning_demo.launch.py` and `move_group.launch.py` start cleanly (local ROS 2 Lyrical workspace).
- [x] Self-collision matrix generated and reviewed.
- [x] `demo.launch.py` execution blocker documented (PLT #44: no `<ros2_control>` tags in URDF yet).
- [ ] `docs/architecture.md` updated if any interface or package path changed (no contradictions found).
- [ ] PR updated with Stage B single-arm changes, linked to the issue, description has what/why/how verified.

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
| 2026-12-15 | Stage B single-arm config, universal URDF template, B2/B5 validation across both `youbot_description` PR branches |
