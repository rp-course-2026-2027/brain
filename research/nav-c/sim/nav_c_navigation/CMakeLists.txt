cmake_minimum_required(VERSION 3.8)
project(nav_c_navigation)

find_package(ament_cmake REQUIRED)

install(DIRECTORY config launch
  DESTINATION share/${PROJECT_NAME}
)

install(PROGRAMS
  scripts/send_nav_goal.py
  scripts/verify_stack.py
  DESTINATION lib/${PROJECT_NAME}
)


find_package(nav2_behaviors REQUIRED)
find_package(nav2_msgs REQUIRED)
find_package(nav2_core REQUIRED)
find_package(nav2_costmap_2d REQUIRED)
find_package(nav2_util REQUIRED)
find_package(rclcpp REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(pluginlib REQUIRED)

add_library(strafe_recovery SHARED
  src/strafe_recovery.cpp)

ament_target_dependencies(strafe_recovery
  nav2_behaviors
  nav2_msgs
  nav2_core
  nav2_costmap_2d
  nav2_util
  rclcpp
  geometry_msgs
  pluginlib)

pluginlib_export_plugin_description_file(
  nav2_core strafe_recovery_plugins.xml)

install(TARGETS strafe_recovery
  LIBRARY DESTINATION lib)

ament_package()
