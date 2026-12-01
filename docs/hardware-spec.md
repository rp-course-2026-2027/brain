# Hardware spec

> Source of truth for hardware models and quantities. Device names (arm1, camera1, ...) match the L0 table in `architecture.md`.

| Device | Model | Qty | Notes |
|---|---|---|---|
| Mobile base | KUKA youBot omnidirectional base | 1 | Includes battery with BMS |
| arm1 | KUKA youBot arm | 1 | Standard youBot gripper |
| arm2 | KUKA youBot arm | 1 | Custom dual-mode gripper (see below) |
| Onboard PC | Intel NUC | 1 | Model TBD |
| Camera (camera1, camera2) | Intel RealSense D435 | 2 | |
| Lidar (lidar1, lidar2) | Hokuyo URG-04LX-UG01 | 2 | |

## Grippers

Two physical end-effectors; three grasp modes exposed to missions through `GripperSendGoal` (decision-2).

| Grasp mode | Hardware | Mount | Notes |
|---|---|---|---|
| Standard fingers | Default youBot gripper | arm1 | Primary for arm1 |
| Custom fingers | Custom dual-mode gripper, Festo-like two-finger path ([uhvat_gripper](https://github.com/be2rlab/uhvat_gripper/) as design reference) | arm2 | Integrated with pneumatic path |
| Custom suction | Same custom dual-mode gripper, pneumatic/vacuum path (ESP32 + pump; see issue #40) | arm2 | Same device as custom fingers |

## Document revisions

| Date       | Description |
|------------|-------------|
| 2026-11-30 | Initial hardware specification |
| 2026-11-30 | Converted to a table; base, BMS, and device quantities made explicit |
| 2026-11-30 | Three gripper types: standard, uhvat, optional pneumatic/vacuum |
| 2026-12-01 | Custom gripper integrates finger and pneumatic modes on arm2; arm1 stays standard |
