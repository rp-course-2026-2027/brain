#!/usr/bin/env bash
# usage (in the container): record_bag.sh loop|strafe [bag_name]   -> /bags/<bag_name>
ROUTE=${1:?route: loop or strafe}; NAME=${2:-arena_$ROUTE}
HERE=$(cd "$(dirname "$0")" && pwd)
TOPICS="/scan_front /scan_rear /odom /tf /tf_static /clock"

source /opt/ros/humble/setup.bash
source /usr/share/gazebo/setup.sh
source /nav-a-sim/install/setup.bash
if [ -e "/bags/$NAME" ]; then echo "/bags/$NAME already exists, choose another name"; exit 1; fi
LOG=/nav-a-sim/test-logs/bag_$NAME; mkdir -p "$LOG"

trap '"$HERE/stop_sim.sh"' EXIT
"$HERE/stop_sim.sh"
ros2 launch youbot_gazebo sim.launch.py world:=nav_a_arena > "$LOG/launch.log" 2>&1 &
for i in $(seq 60); do ros2 topic list 2>/dev/null | grep -q '^/scan_rear$' && break; sleep 1; done
sleep 5

ros2 bag record -o "/bags/$NAME" $TOPICS > "$LOG/record.log" 2>&1 &
sleep 2
python3 "$HERE/follow_waypoints.py" "$ROUTE" | tee "$LOG/follow.log"
sleep 1
pkill -INT -f '^/usr/bin/python3 /opt/ros/humble/bin/ros2 bag record'
sleep 3
ros2 bag info "/bags/$NAME" | tee "$LOG/bag_info.txt"
python3 "$HERE/bag_summary.py" "/bags/$NAME" "$LOG/path.csv" | tee "$LOG/bag_summary.txt"
python3 "$HERE/draw_arena.py" /nav-a-sim/sim/youbot_gazebo/worlds/nav_a_arena.world "$LOG/path.png" "$LOG/path.csv"
