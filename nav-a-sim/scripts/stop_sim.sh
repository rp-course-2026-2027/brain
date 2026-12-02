#!/usr/bin/env bash
# anchored patterns: a plain `pkill -f "ros2 launch"` would also kill the calling shell
pkill -INT -f '^/usr/bin/python3 /opt/ros/humble/bin/ros2 (launch|bag)' 2>/dev/null
sleep 3
pkill -9 -x gzserver 2>/dev/null
pkill -9 -x gzclient 2>/dev/null
pkill -9 -f '^/usr/bin/python3 /opt/ros/humble/bin/ros2 (launch|bag)' 2>/dev/null
pkill -9 -f '^/opt/ros/humble/lib/robot_state_publisher' 2>/dev/null
pkill -9 -x rviz2 2>/dev/null
sleep 1
if pgrep -x gzserver >/dev/null; then echo "stop_sim: gzserver still running!"; exit 1; fi
exit 0
