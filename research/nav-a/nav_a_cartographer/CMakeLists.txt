cmake_minimum_required(VERSION 3.8)
project(nav_a_cartographer)

find_package(ament_cmake REQUIRED)

install(DIRECTORY config launch
  DESTINATION share/${PROJECT_NAME}
)

install(PROGRAMS scripts/set_start_pose.py
  DESTINATION lib/${PROJECT_NAME}
)

ament_package()
