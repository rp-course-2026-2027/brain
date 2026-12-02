# 02.12.2026

| Время	        | Трек                    |   |
|--|--|--|
| 19:00 - 19:20	| NAV                     | en  |
| 19:20 - 19:40	| MAN                     | en  |
| 19:40 - 20:00	| PER                     | en  |
| 20:00 - 20:10	| **break**               | ru  |
| 20:10 - 20:30	| INF                     | ru  |
| 20:30 - 20:50	| PLT,SFT                 | ru  |
| 20:50 - 21:10	| NAV                     | ru  |
| 21:10 - 21:30	| MAN                     | ru  |
| 21:30 - 21:50	| PER,AI,BEH              | ru  |

Integrators
- <slot> INF
  - CI, Docker / devcontainer, workspace layout
  - integrate **build** and **runtime** dependencies from other tracks
  - setup ROS 2 network: DDS, namespaces, TF; robot fleet + main PC
  - observability; launch robots with specific `robot_id`
- <slot> PLT, SFT
  - drivers, ros2_control, safety gate
  - simulation with the same ROS interfaces as hardware
  - real-robot bring-up
  - HW: cable management, sensor mounts, grippers, assembly
- <slot> NAV
  - Nav2, SLAM / localization, odometry
  - base skills (`BaseSendGoal`, etc)
  - integration with simulation and realrobot
- <slot> MAN
  - MoveIt; arm / gripper kinematics and dynamics?
  - dual-arm; gripper skills (`ArmSendGoal`, `GripperSendGoal`)
  - integration with simulation and realrobot
- <slot> PER, AI, BEH
  - perception batch/stream; camera calibration
  - AI experiments (VLA/RL)
  - skills + orchestration: World Model, Mission executor/BTs, Health Watch, Robot API


# 03.12.2026

to be updated

# 04.12.2026

to be updated

# 05.12.2026

to be updated

