# Architecture

> Reference for humans and coding agents. This document is the source of truth for system structure, layer boundaries, and interfaces. Hardware models and quantities are defined in `hardware-spec.md`. If code contradicts this document, fix the code or update this document (including the diagram) in the same change.

## 1. Overview

A layered ROS 2 stack for a KUKA youBot mobile manipulator. Missions arrive over HTTP, are queued, and are run one at a time by the orchestration layer, which calls robot skills; skills wrap algorithms, which command controllers through a safety gate down to drivers and hardware (or simulation). Near-term scope is one active mission per robot; multi-robot / fleet manager research informs namespace, TF, and contracts but is not on the critical path. Direct VLA lives in a sibling repository and is outside this stack; the Mission executor in `brain` still calls only L2 skills.

```
L4 Edge            User client -> Robot API -> Mission queue
L3 Orchestration   Mission Manager, Mission executor, World Model, Mission Store, Health Watch
L2 Skills          Skill clients -> action servers (navigation, manipulation, gripper, perception)
L1A Algorithms     Nav2, MoveIt, perception pipeline (batch + stream)
L1B Control        ros2_control controllers -> Safety / command gate -> hardware interface
L0 Drivers & HW    Drivers; base, arms, grippers, cameras, lidars, BMS (or simulation)
External           Static services, streaming services, GPU compute
```

## 2. Dependency rules (must hold)

1. **Calls go downward only**: L4 -> L3 -> L2 -> L1A -> L1B -> L0. A layer never imports or calls a layer above it.
2. **Data goes upward via topics, action results, or the World Model**, never via direct calls into upper layers.
3. **The Mission executor calls only L2 skills.** It never calls Nav2, MoveIt, perception, controllers, or drivers directly.
4. **Skills are the only public interface to robot capabilities.** A skill is an action server plus its skill client; the client enforces timeout, cancel, and error policy.
5. **Every motion command passes through the safety gate.** No component writes to the hardware interface or drivers bypassing it.
6. **The Mission Manager is the only component that starts, pauses, resumes, or cancels missions.** At most one mission is active at a time.
7. **External services are reached only by the perception pipeline (L1A) and the World Model ingestion path (L3).**
8. **Drivers and hardware are swappable with simulation at L0**; everything above L0 sees the same ROS interfaces.

## 3. Layers and components

### L1A - Algorithms
- **Nav2**: base navigation and localization from lidar data.
- **MoveIt**: motion planning for both arms and grippers (standard youBot on arm1; custom dual-mode gripper on arm2 — see `hardware-spec.md`).
- **Perception pipeline**: *batch* (request/response: detect, classify, grasp pose) and *stream* (continuous: visual servoing). Consumes camera and lidar data; writes observations to the World Model; may offload work to external services.

Nav2 and MoveIt send their commands to L1B controllers.

### L1B - Control
- **`ros2_control` controller manager and controllers**: receive trajectories and velocities from Nav2 and MoveIt.
- **Safety and command gate**: (open quastion: implement it using ros2 control or in low level driver) last software stop before hardware. Can clamp, hold, or reject commands; publishes its state to Health Watch.
- **`ros2_control` hardware interface**: passes commands to drivers and returns state to controllers.

### L0 - Drivers and Hardware
| Driver | Devices |
|---|---|
| youBot driver (`ros2_control` interface) | mobile base, BMS, arm1, arm1 standard gripper, arm2 |
| Custom dual-mode gripper driver | arm2 custom end-effector: Festo-like fingers and pneumatic/vacuum modes |
| Camera driver | camera1, camera2 |
| Lidar driver | lidar1, lidar2 |

Grippers: arm1 standard youBot; arm2 one custom device with two grasp modes. L2 always uses `GripperSendGoal` and selects mode. Drivers and related packages may live in sibling repos.

### External services
- **Static services**: slow-changing data.
- **Streaming services**: real-time data.

External services and a direct-VLA stack may live in sibling repos.

## 4. Diagram

```mermaid
flowchart TB
    subgraph L4["L4 · Edge"]
        UI["User client / Operator"] -->|"HTTP: missions, debug/teleop TTL"| API["Robot API"]
        API --> QUEUE["Mission queue"]
    end
    subgraph L3["L3 · Orchestration"]
        PM["Mission Manager"]
        EXEC["Mission executor"]
        WORLD["World Model"]
        STORE["Mission Store"]
        HEALTH["Health Watch"]
    end
    subgraph L2["L2 · Skills"]
        SK["Skill clients + action servers"]
    end
    subgraph L1A["L1A · Algorithms"]
        ALG["Nav2 · MoveIt"]
        VIS["Perception batch + stream"]
    end
    subgraph L1B["L1B · Control"]
        CTRL["Controllers"] --> SAFE["Safety gate (here?)"] --> HWIF["Hardware interface"]
    end
    subgraph L0["L0 · Drivers & HW"]
        DRV["Drivers"] <--> HW["Hardware / sim"]
    end
    QUEUE --> PM --> EXEC --> SK
    PM --> STORE
    PM -->|status| API
    EXEC <--> WORLD
    SK --> ALG
    SK --> VIS
    VIS -->|observations| WORLD
    ALG --> CTRL
    HWIF --> DRV
    HWIF -->|state| CTRL
    DRV -->|camera, lidar| VIS
    DRV -->|lidar| ALG
    DRV -->|diagnostics| HEALTH
    SAFE -->|state| HEALTH
    CTRL & ALG & SK & VIS -->|heartbeat| HEALTH
    HEALTH -->|faults| PM
    EXT["External static / streaming / GPU"] --> WORLD
    EXT <-->|"HTTP/gRPC (batch) · gRPC/WebRTC (stream)"| VIS
    HEALTH & WORLD -.->|"Zenoh (ACL, rate-limited): telemetry + /debug/*"| FLEET["Operator PC / Fleet tools"]
    FLEET -.->|"Zenoh (ACL, TTL-gated): /teleop/cmd_vel"| SAFE
```

## 6. Conventions for agents

- **Naming**: ROS node and package names use `snake_case`; BT classes end in `BT`; skills are named `<Domain><Verb>` (e.g. `PerceptionDetect`, `ArmSendGoal`). Use the same spelling in code, configs, and docs.
- **Robot namespace**: each robot instance is launched with a unique `robot_id`; all its nodes, topics, services, and actions live under `/<robot_id>/`. Code uses relative names only, so the same code and configs run on every robot.
- **TF**: every robot node remaps `/tf` and `/tf_static` into its namespace (`/<robot_id>/tf`, `/<robot_id>/tf_static`), including third-party nodes. Frame names carry no robot prefix (`map`, `odom`, `base_link`). Poses exchanged outside the robot are expressed in `map`.
- **Middleware and network isolation**: nodes use `rmw_zenoh_cpp` connected to a robot-local `rmw_zenohd` router over loopback (UDP multicast disabled). Cross-host links to the operator PC or WAN hub router use Zenoh TCP on trusted LAN (with mTLS and peer authentication required over untrusted WAN/Internet) with directional `access_control` and egress rate limits: default telemetry (`diagnostics`, `tf`, `tf_static`, `heartbeat`, mission status) is read-only; compressed/throttled `/<robot_id>/debug/*` streams and `/<robot_id>/teleop/cmd_vel` (routed through L1B `Safety gate`) are enabled on demand via HTTP `Robot API` with a finite TTL; raw `camera*`/`lidar*` stay local. External GPU/perception services use dedicated channels keyed by `robot_id` (HTTP/gRPC for batch, gRPC/WebRTC for streaming); see `network-isolation.md`.
- **Adding a skill**: define the action interface, implement the action server on top of the matching L1A component, add its skill client, then call it from the Mission executor.
- **Adding a Behavior Tree**: register it with the Mission executor; read and write shared state only through the World Model.
- **Adding a hardware device**: add it to `hardware-spec.md`, add a driver (L0), expose it via `ros2_control` or a ROS topic/service, and update the L0 table.
- **Health signal**: every new node publishes diagnostics (drivers) or a heartbeat (all other nodes) to Health Watch.
- **Failure handling**: skill clients return exactly one of success, failure, timeout, or cancelled. The Mission executor decides retry and fallback and the mission outcome; the Mission Manager decides pause, abort, or safe-stop on faults from Health Watch.
- **Replay safety**: Mission Store writes must be safe to replay.

## 7. Different ways

- Mission executor variant: FSM + BTs (one BT per phase), a single BT per mission, or a dynamically built BT.
- Fleet / multi-robot manager: research only to disign robot SW adaptive

## Document revisions

| Date       | Description |
|------------|-------------|
| 2026-11-30 | Initial architecture: layers L0–L4, dependency rules, data flows, diagram |
| 2026-12-05 | Middleware isolation: `rmw_zenoh_cpp` + robot-local `rmw_zenohd` with ACL filtering (`network-isolation.md`) |
| 2026-12-17 | Added operational network scenarios: rate-limited telemetry, TTL-gated debug/teleop, and external service channels |
