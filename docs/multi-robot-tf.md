# Multi-Robot `/tf` and `/tf_static` Architecture (Issue #45)

> **Status:** Proposed architecture & live-verified reference pattern (Track `INF`, Team `INF-B`).
> **Target stack:** Ubuntu 26.04 + ROS 2 Lyrical Luth (`rmw_zenoh_cpp`, `robot_state_publisher`, `ros2_control`, `Nav2`, `MoveIt 2`).
> **Related docs:** [architecture.md](architecture.md), [hardware-spec.md](hardware-spec.md), [network-isolation.md](network-isolation.md).

## 1. Decision Summary

To support multiple KUKA youBot instances on a shared network without frame collisions or per-robot config forks, this project uses **per-robot TF topic remapping with unprefixed frame names**:

1. Every robot launches inside its own ROS namespace `/<robot_id>/` and remaps `/tf -> /<robot_id>/tf` and `/tf_static -> /<robot_id>/tf_static` for **all** nodes, including third-party nodes (`robot_state_publisher`, `static_transform_publisher`, `ros2_control`, `Nav2`, `MoveIt 2`).
2. Frame names inside a robot's TF tree carry **no robot prefix**: `map -> odom -> base_link -> arm1_* / arm2_* / camera1_link / camera2_link / lidar1_link / lidar2_link`.
3. Zero nodes publish to global `/tf` or `/tf_static`.
4. Poses exchanged outside a robot (e.g. L4 Robot API, World Model, fleet coordination) are expressed in the shared `map` frame.
5. When an operator needs a **combined 3D fleet view** of multiple robots in one RViz2/Foxglove scene, an **operator-side visualization-only relay** subscribes to `/<robot_id>/tf` and `/<robot_id>/tf_static`, keeps `map` as the single shared root, prefixes non-root frames with `<robot_id>/` solely for rendering, and publishes to `/fleet/tf` and `/fleet/tf_static`. Onboard robot stacks never see prefixed frames.

This matches the convention defined in [architecture.md §6](architecture.md#6-conventions-for-agents) and integrates directly with the Zenoh transport isolation model in [network-isolation.md](network-isolation.md).

---

## 2. Trade-off Comparison: Frame Prefixes vs. Topic Remapping

| Criterion | Approach A: Global `/tf` + Frame Prefixes (`robot_1/base_link`) | Approach B (Recommended): Namespaced `/<robot_id>/tf` + Unprefixed Frames (`base_link`) |
|---|---|---|
| **URDF / SRDF reuse** | Requires templated xacro prefixes or `frame_prefix` injection everywhere; SRDF planning groups and MoveIt configs often need per-robot overrides. | 100% identical URDF, SRDF, `ros2_control`, Nav2, and MoveIt configs across all robots. |
| **Collision risk** | High: any third-party node or static broadcaster that forgets `frame_prefix` immediately collides on global `/tf`. | Low: `PushRosNamespace` + `SetRemap('/tf', 'tf')` + `SetRemap('/tf_static', 'tf_static')` isolates the entire launch group. |
| **Network & Zenoh scoping** | All robots share two global topics (`/tf`, `/tf_static`); filtering or rate-limiting per robot at the router requires payload inspection. | Clean per-robot key expressions (`/<robot_id>/tf`, `/<robot_id>/tf_static`); Zenoh router ACLs and downsampling work natively per robot. |
| **Single-robot debugging** | Standard CLI works on `/tf`, but every frame lookup requires `<robot_id>/...` names. | Standard unprefixed frame names (`map`, `base_link`), with explicit topic remap on CLI (`-r /tf:=/<robot_id>/tf -r /tf_static:=/<robot_id>/tf_static`). |
| **Multi-robot 3D visualization** | Works natively in one RViz2 window. | Single-robot view uses remapped RViz2 or Foxglove `${robot_id}` variable; combined fleet view uses the operator-side `/fleet/tf` relay. |

**Why Approach B wins for this project:** our KUKA youBot has two arms (`arm1`, `arm2`), two RGB-D cameras (`camera1`, `camera2`), two LiDARs (`lidar1`, `lidar2`), Nav2, and MoveIt 2. Keeping every onboard package unaware of `robot_id` eliminates an entire class of config drift bugs while keeping Zenoh telemetry filtering simple.

---

## 3. Third-Party Package Compatibility Matrix

| Component | Compatibility with `/<robot_id>/tf` & `/<robot_id>/tf_static` | Required Launch / Config Pattern | Known Gotchas |
|---|---|---|---|
| `robot_state_publisher` | Full (live-verified) | Launch inside `GroupAction` with `PushRosNamespace(robot_id)`, `SetRemap('/tf', 'tf')`, `SetRemap('/tf_static', 'tf_static')`. Leave `frame_prefix` empty. | Remapping only `/tf` leaks static links onto global `/tf_static`; always remap both. |
| `tf2_ros` (`static_transform_publisher`, `TransformListener`) | Full (live-verified) | Same `GroupAction` remapping. `TransformListener(buffer, node)` inherits the node's remappings automatically. | CLI tools (`tf2_echo`, `view_frames`) default to global `/tf`; pass `-r /tf:=/<robot_id>/tf -r /tf_static:=/<robot_id>/tf_static`. |
| `ros2_control` (`controller_manager`, odometry broadcasters) | Full | Run `controller_manager` inside `/<robot_id>/` with both TF remaps; configure odometry broadcaster with unprefixed `odom` and `base_link`. | Verify `enable_odom_tf: true` publishes to `/<robot_id>/tf`, not `/tf`. |
| `Nav2` (`amcl`, `costmap_2d`, `controller_server`, `bt_navigator`) | Full | Use `use_namespace:=True`, `namespace:=<robot_id>`, and remappings `[('/tf', 'tf'), ('/tf_static', 'tf_static')]` in `nav2_bringup` / custom launch. | Keep `global_frame: map`, `robot_base_frame: base_link`, `odom_frame_id: odom` unprefixed in Nav2 YAML params. |
| `MoveIt 2` (`move_group`, `planning_scene_monitor`) | Full | Launch `move_group` inside the same `GroupAction` (`PushRosNamespace` + both `SetRemap` actions). | Do not prefix link names in SRDF (`arm1`, `arm2`, `base_link`). |
| `RViz2` | Full (per-robot or fleet) | Per-robot: `rviz2 --ros-args -r /tf:=/<robot_id>/tf -r /tf_static:=/<robot_id>/tf_static`. Fleet: remap to `/fleet/tf` and `/fleet/tf_static`. | Without `-r`, RViz2 listens to global `/tf` and shows an empty TF tree. |
| `Foxglove Studio` | Full | Per-robot: bind layout panels to `/${robot_id}/tf` and `/${robot_id}/tf_static` using a Foxglove layout variable. Fleet: subscribe to `/fleet/tf` and `/fleet/tf_static`. | Ensure the Zenoh bridge / Foxglove bridge forwards `TRANSIENT_LOCAL` QoS for `/<robot_id>/tf_static`. |

---

## 4. Reference Launch & Visualization Pattern

### 4.1 Per-Robot Launch Group (`GroupAction` + `PushRosNamespace` + `SetRemap`)

All nodes belonging to a robot must be wrapped in a single `GroupAction` so that `SetRemap` applies uniformly to both custom and third-party nodes (including nested `IncludeLaunchDescription` calls for `Nav2` and `MoveIt 2`):

```python
from launch.actions import GroupAction
from launch_ros.actions import Node, PushRosNamespace, SetRemap

robot_group = GroupAction(
    actions=[
        PushRosNamespace(robot_id),
        SetRemap(src="/tf", dst="tf"),
        SetRemap(src="/tf_static", dst="tf_static"),
        Node(
            package="robot_state_publisher",
            executable="robot_state_publisher",
            name="robot_state_publisher",
            parameters=[{"robot_description": robot_description}],
        ),
        # Include Nav2, MoveIt 2, ros2_control, and L0–L3 robot nodes here
    ]
)
```

Because `SetRemap` resolves relative targets (`tf`, `tf_static`) against the active `PushRosNamespace(robot_id)`, every node in the group publishes and subscribes strictly to `/<robot_id>/tf` and `/<robot_id>/tf_static`.

### 4.2 Operator-Side Fleet Visualization Relay (`/fleet/tf`)

```mermaid
flowchart LR
    R1["robot_1\n/<robot_1>/tf & tf_static\n(map -> odom -> base_link -> ...)"] --> RELAY["Operator PC\nfleet_tf_relay\n(visualization only)"]
    R2["robot_2\n/<robot_2>/tf & tf_static\n(map -> odom -> base_link -> ...)"] --> RELAY
    R3["robot_3\n/<robot_3>/tf & tf_static\n(map -> odom -> base_link -> ...)"] --> RELAY
    RELAY -->|"/fleet/tf & /fleet/tf_static\n(shared map -> robot_N/odom -> robot_N/base_link)"| VIZ["RViz2 / Foxglove\nMulti-Robot 3D View"]
```

Transformation rule applied by `fleet_tf_relay` (purely on the Operator PC):
- If `frame_id == "map"` (shared world root), keep `frame_id = "map"`.
- For every other `frame_id` and `child_frame_id`, rewrite to `<robot_id>/<frame_name>`.
- Preserve `TRANSIENT_LOCAL` + `RELIABLE` QoS when republishing `/<robot_id>/tf_static` to `/fleet/tf_static`.

### 4.3 Operator CLI Debugging Cheat Sheet

```bash
# Inspect transform for robot_2 without touching global /tf
ros2 run tf2_ros tf2_echo map arm1_ee_link \
  --ros-args -r /tf:=/robot_2/tf -r /tf_static:=/robot_2/tf_static

# Export TF tree PDF for robot_1
ros2 run tf2_tools view_frames \
  --ros-args -r /tf:=/robot_1/tf -r /tf_static:=/robot_1/tf_static

# Verify zero publishers on global /tf and /tf_static
ros2 topic info /tf
ros2 topic info /tf_static
```

---

## 5. Experimental Verification (`ROS 2 Lyrical Luth` + Docker Compose)

The architecture was live-verified in a reproducible multi-container Docker Compose testbed running `ros:lyrical-ros-base` (`Ubuntu 26.04` + `ROS 2 Lyrical Luth`), `rmw_zenoh_cpp` + `rmw_zenohd`, real `robot_state_publisher` with a prefix-free KUKA youBot URDF (`base_link`, `arm1_*`, `arm2_*`, `camera1_link`, `camera2_link`, `lidar1_link`, `lidar2_link`), `static_transform_publisher` (`map -> odom`), dynamic joint/odometry broadcaster (`robot_tf_driver.py`), and `fleet_tf_relay.py`.

- **Preserved testbed branch:** [`research/inf-b-multi-robot-tf-testbed`](https://github.com/rp-course-2026-2027/brain/tree/633d3108e1fe964457affefdc4246c89cc3e42f7/research/inf-b/multi-robot-tf) (commit `633d310`).
- **Contract unit tests:** [`tests/unit/test_multi_robot_tf_contracts.py`](https://github.com/rp-course-2026-2027/brain/blob/633d3108e1fe964457affefdc4246c89cc3e42f7/tests/unit/test_multi_robot_tf_contracts.py) (`5/5 passed`).

### Verified Results (`TF_BENCHMARK_SUITE_OK (2/2 scenarios verified)`)

| Scenario | Topology | Global `/tf` & `/tf_static` Publishers | Prefix Violations | Per-Robot Full Tree Resolution (8/8 youBot frames) | Fleet Relay (`/fleet/tf`) | Outcome |
|---|---|---|---|---|---|---|
| `global-tf-collision` (negative control) | 3 robots (`robot_1..3`), `use_tf_remapping:=false`, shared global `/tf` | `> 0` (all 3 robots collide on `/tf` and `/tf_static`) | N/A (collision baseline) | Corrupted: multiple `map -> odom` transforms (`y = 1, 2, 3`) overwrite each other in one buffer | N/A | **Confirmed collision** (baseline reproduced) |
| `namespaced-tf-zenoh` (recommended) | 3 robots (`robot_1..3`) + `zenoh_router` + `operator_pc`, `use_tf_remapping:=true` | `0` `/tf`, `0` `/tf_static` | `0` (`[]`) | **3/3 robots resolved 8/8 frames** (`odom`, `base_link`, `arm1_ee_link`, `arm2_ee_link`, `camera1_link`, `camera2_link`, `lidar1_link`, `lidar2_link`); `base_link` at `y = 1.0, 2.0, 3.0` | **3/3 robots resolved** under shared `map` (`robot_1/arm1_ee_link` `y = 1.08`, `robot_2` `y = 2.08`, `robot_3` `y = 3.08`) | **PASS (`0` violations)** |

---

## 6. Implementation Checklist for Robot Packages

1. **Always remap both topics:** every robot launch file must include both `SetRemap('/tf', 'tf')` and `SetRemap('/tf_static', 'tf_static')` inside `GroupAction` + `PushRosNamespace(robot_id)`.
2. **Never prefix onboard URDF/SRDF/Nav2/MoveIt frames:** keep `map`, `odom`, `base_link`, and sensor/arm link names identical across all robots.
3. **Preserve `TRANSIENT_LOCAL` QoS on `tf_static`:** any relay, recorder, or Zenoh bridge forwarding `/<robot_id>/tf_static` must use `TRANSIENT_LOCAL` + `RELIABLE` durability so late-joining nodes and visualizations receive static transforms.
4. **Enforce zero global `/tf` in CI / integration tests:** assert `count_publishers('/tf') == 0` and `count_publishers('/tf_static') == 0` in multi-robot simulation bringup tests.
