# Packaging and cleanup notes

Original archive: `NAV-C-clean.FLZBzg.zip`. No original files were modified.

- Removed 76 files from the copied project.
- All retained simulation assets, maps, corridor plugin files, final MPPI YAML, adaptive strafe source and active behavior tree match the original byte for byte.
- Updated launch defaults, startup delay, dependency declarations, README and offline tests. Stock MPPI Omni is retained as an optional baseline.
- Offline checks: 9 Python tests (32 subtests) and standalone C++ corridor geometry test passed. YAML, XML/URDF and Python syntax checks passed.
- No ROS/Docker runtime available for a fresh build or live simulation in the packaging environment.

## Modified existing files

- `.gitignore`
- `README.md`
- `docker/Dockerfile`
- `docs/nav2-slam-report.md`
- `nav_c_navigation/CMakeLists.txt`
- `nav_c_navigation/launch/demo_slam_nav2.launch.py`
- `nav_c_navigation/launch/nav2_bringup.launch.py`
- `nav_c_navigation/package.xml`
- `tests/unit/test_nav_c_configs.py`

## Removed files

- `nav_c_corridor_centering/src/corridor_centering.cpp.before_wall_clearance.bak`
- `nav_c_navigation/CMakeLists.txt.bak`
- `nav_c_navigation/CMakeLists.txt.before_balanced_v1.bak`
- `nav_c_navigation/CMakeLists.txt.before_strafe.bak`
- `nav_c_navigation/bidirectional_critics.xml`
- `nav_c_navigation/bidirectional_critics.xml.before_balanced_v1.bak`
- `nav_c_navigation/config/behavior_adaptive_recovery.xml`
- `nav_c_navigation/config/behavior_dual_lidar_recovery.xml`
- `nav_c_navigation/config/behavior_fast_recovery.xml`
- `nav_c_navigation/config/behavior_spin_move_30.xml`
- `nav_c_navigation/config/behavior_spin_move_recovery.xml`
- `nav_c_navigation/config/behavior_stable_path.xml`
- `nav_c_navigation/config/behavior_strafe_recovery.xml`
- `nav_c_navigation/config/behavior_strafe_recovery.xml.working.bak`
- `nav_c_navigation/config/behavior_thaison.xml`
- `nav_c_navigation/config/cartographer_2d.lua.bak`
- `nav_c_navigation/config/cartographer_2d.lua.before_wall_stability.bak`
- `nav_c_navigation/config/cartographer_2d_before_dynamic.lua`
- `nav_c_navigation/config/nav2_params.yaml`
- `nav_c_navigation/config/nav2_params_adaptive_strafe_test.yaml`
- `nav_c_navigation/config/nav2_params_adaptive_test.yaml`
- `nav_c_navigation/config/nav2_params_balanced_v1.yaml`
- `nav_c_navigation/config/nav2_params_balanced_v1_debug.yaml`
- `nav_c_navigation/config/nav2_params_balanced_v2.yaml`
- `nav_c_navigation/config/nav2_params_baseline_test.yaml`
- `nav_c_navigation/config/nav2_params_bidirectional_fast_test.yaml`
- `nav_c_navigation/config/nav2_params_bidirectional_test.yaml`
- `nav_c_navigation/config/nav2_params_bt_test.yaml`
- `nav_c_navigation/config/nav2_params_clearance_test.yaml`
- `nav_c_navigation/config/nav2_params_door_test.yaml`
- `nav_c_navigation/config/nav2_params_dual_lidar.yaml`
- `nav_c_navigation/config/nav2_params_dwb_test.yaml`
- `nav_c_navigation/config/nav2_params_fast_recovery_test.yaml`
- `nav_c_navigation/config/nav2_params_lattice_test.yaml`
- `nav_c_navigation/config/nav2_params_motion_test.yaml`
- `nav_c_navigation/config/nav2_params_narrow_test.yaml`
- `nav_c_navigation/config/nav2_params_navfn_test.yaml`
- `nav_c_navigation/config/nav2_params_obstacle_test.yaml`
- `nav_c_navigation/config/nav2_params_performance_test.yaml`
- `nav_c_navigation/config/nav2_params_recovery_test.yaml`
- `nav_c_navigation/config/nav2_params_rotation_test.yaml`
- `nav_c_navigation/config/nav2_params_smooth_direction_test.yaml`
- `nav_c_navigation/config/nav2_params_spin_move_30_test.yaml`
- `nav_c_navigation/config/nav2_params_spin_move_test.yaml`
- `nav_c_navigation/config/nav2_params_stable_path_test.yaml`
- `nav_c_navigation/config/nav2_params_strafe_test.yaml`
- `nav_c_navigation/config/nav2_params_strafe_test.yaml.working.bak`
- `nav_c_navigation/config/nav2_params_threshold_test.yaml`
- `nav_c_navigation/config/nav2_params_wall_test.yaml`
- `nav_c_navigation/launch/demo_slam_nav2.launch.py.before_rviz_fix.bak`
- `nav_c_navigation/launch/nav2_bringup.launch.py.bak`
- `nav_c_navigation/launch/slam_cartographer.launch.py.bak`
- `nav_c_navigation/package.xml.bak`
- `nav_c_navigation/package.xml.before_dependency_fix.bak`
- `nav_c_navigation/package.xml.before_strafe.bak`
- `nav_c_navigation/src/balanced_navigation_critic.cpp`
- `nav_c_navigation/src/bidirectional_align_critic.cpp`
- `nav_c_navigation/src/bidirectional_align_critic.cpp.bak`
- `nav_c_navigation/src/bidirectional_align_critic.cpp.before_adaptive_corner.bak`
- `nav_c_navigation/src/bidirectional_align_critic.cpp.before_clearance_restore.bak`
- `nav_c_navigation/src/bidirectional_align_critic.cpp.before_direction_fix.bak`
- `nav_c_navigation/src/bidirectional_align_critic.cpp.before_lateral_clearance.bak`
- `nav_c_navigation/src/bidirectional_align_critic.cpp.before_lateral_tuning.bak`
- `nav_c_navigation/src/bidirectional_align_critic.cpp.before_smooth_v2.bak`
- `nav_c_navigation/src/bidirectional_align_critic_v1.cpp.bak`
- `nav_c_navigation/src/strafe_recovery.cpp.before_adaptive.bak`
- `nav_c_navigation/src/strafe_recovery.cpp.before_diagnostics.bak`
- `nav_c_navigation/src/strafe_recovery.cpp.working.bak`
- `sim/youbot_description/urdf/sensors/.svn/all-wcprops`
- `sim/youbot_description/urdf/sensors/.svn/entries`
- `sim/youbot_description/urdf/youbot_base.urdf.bak`
- `sim/youbot_description/urdf/youbot_base_before_rear_lidar.urdf.bak`
- `sim/youbot_gazebo/launch/frames_2023-05-12_11.37.09.gv`
- `sim/youbot_gazebo/launch/frames_2023-05-12_11.37.09.pdf`
- `sim/youbot_gazebo/launch/frames_2023-05-12_13.09.14.gv`
- `sim/youbot_gazebo/launch/frames_2023-05-12_13.09.14.pdf`

## SHA-256 of unchanged runtime files

- `nav_c_navigation/config/nav2_params_mppi_corridor.yaml`: `bd4fe0d2a82cd69e439f6b53a22ff6d53fe2802b86ca5425c0e03bb636c89c5f`
- `nav_c_navigation/config/nav2_params_mppi_omni.yaml`: `4c464d274a1e7e357ce773ed29779a6a216d1058415e82498aa1a571cc42e71d`
- `nav_c_navigation/config/cartographer_2d.lua`: `84fab399622e1d1256e5990d8a15c2f1eda2a06dbf4f3eea6595639974515c52`
- `nav_c_navigation/config/behavior_adaptive_strafe.xml`: `1c1a2a9262cce2be8997aad20d15eb05c475016982b28af5d473772f6750e359`
- `nav_c_navigation/src/strafe_recovery.cpp`: `72fc3cf5207a5f1b53e5b6710b687ff76c0ea64b324caa8ab5e4e683a09af9a7`
- `nav_c_corridor_centering/src/corridor_centering.cpp`: `2f90b4122dec53121fdec41c3d0e6d74475b179bf556c1b4e30ce1e7ff16c9e9`
- `nav_c_corridor_centering/src/corridor_geometry.hpp`: `613aa0c046ea0b047c1a2050c10324ae217a50042a40d45d3d6cb5285ec38be4`
- `sim/youbot_description/urdf/youbot_base.urdf`: `1ed6acc8f3a47ba2108237f3faf292a3382f5c8a29a69a7b753539d8c8b29f58`
- `nav_c_navigation/launch/navigation_collision_monitor.launch.py`: `f803749f6f58ebd9a49acd0950ae18d0fb9a758960d3c3347e81f0df847e74f1`
