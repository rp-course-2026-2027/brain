#!/usr/bin/env bash
# usage (in the container): run_checks.sh [out_dir] [world] [x] [y]
OUT=${1:-/nav-a-sim/test-logs/checks_$(date +%Y%m%d_%H%M%S)}
WORLD=${2:-nav_a_arena}; X=${3:-0.0}; Y=${4:--1.0}
HERE=$(cd "$(dirname "$0")" && pwd)

source /opt/ros/humble/setup.bash
source /usr/share/gazebo/setup.sh
source /nav-a-sim/install/setup.bash
export PYTHONUNBUFFERED=1  # keep `ros2 topic hz` output when timeout kills it
mkdir -p "$OUT"; cd "$OUT"

trap '"$HERE/stop_sim.sh"' EXIT
"$HERE/stop_sim.sh"

step() { echo; echo "############ $*"; }
hz() {  # topic seconds out_file; retries because the CLI can miss a topic it has not discovered yet
  for _ in 1 2 3; do
    timeout "$2" ros2 topic hz "$1" 2>&1 | tail -2 > "$3"
    grep -q "average rate" "$3" && break
  done
  cat "$3"
}

step "start: sim.launch.py world:=$WORLD x:=$X y:=$Y (gui:=false -> gzserver only)"
ros2 launch youbot_gazebo sim.launch.py world:="$WORLD" x:="$X" y:="$Y" > launch.log 2>&1 &
for i in $(seq 60); do
  ros2 topic list 2>/dev/null | grep -q '^/scan_rear$' && break; sleep 1
done
echo "robot topics up after ~${i}s"; sleep 5

step "1. build: see colcon output (run before this script)"

step "2. robot spawned?"
grep -E "Spawn status" launch.log
timeout 15 ros2 service call /get_model_list gazebo_msgs/srv/GetModelList | grep -o "model_names=[^]]*]" | tee model_list.txt

step "3. topic list"
ros2 topic list -t | tee topics.txt

for SCAN in /scan_front /scan_rear; do
  n=${SCAN#/}
  step "4. lidar $SCAN"
  hz "$SCAN" 12 "${n}_hz.txt"
  timeout 15 python3 "$HERE/scan_info.py" "$SCAN" | tee "${n}_info.txt"
done

step "5. odometry"
hz /odom 10 odom_hz.txt
timeout 8 ros2 topic echo /odom --once 2>&1 | head -14 | tee odom_once.txt

step "6. TF tree"
timeout 30 ros2 run tf2_tools view_frames > view_frames.log 2>&1
GV=$(ls -t frames_*.gv | head -1); cp "$GV" tf_tree.gv; dot -Tpng tf_tree.gv -o tf_tree.png; cp "$(ls -t frames_*.pdf | head -1)" tf_tree.pdf
echo "frames (child <- parent):"; grep -oE '"[a-z_0-9]+" -> "[a-z_0-9]+"' tf_tree.gv | tee tf_edges.txt
for f in base_laser_front_link base_laser_rear_link; do
  grep -q "\"$f\"" tf_tree.gv && echo "OK: $f in TF tree" || echo "MISSING: $f"
done
timeout 8 ros2 run tf2_ros tf2_echo odom base_footprint 2>&1 | grep -A2 -m1 Translation | tee tf_odom_base_footprint.txt
echo "--- who publishes /tf and /tf_static"
for t in /tf /tf_static; do echo "$t:"; ros2 topic info $t -v 2>&1 | grep -A0 "Node name" | sort -u; done | tee tf_publishers.txt

step "10. real-time factor"
timeout 8 gz stats -p 2>&1 | tail -4 | tee gz_stats.txt
hz /clock 10 clock_hz.txt

step "7-9. driving (3 s of sim time each)"
python3 "$HERE/drive_test.py" 0.2 0 0   3 forward  2>&1 | tee drive_forward.txt
python3 "$HERE/drive_test.py" 0 0.2 0   3 sideways 2>&1 | tee drive_sideways.txt
python3 "$HERE/drive_test.py" 0 0 0.5   3 rotate   2>&1 | tee drive_rotate.txt

step "gzserver warnings/errors (ALSA = no sound card, harmless)"
grep -iE "error|warn|fail" launch.log | grep -v ALSA | sort | uniq -c | head -20
echo; echo "results in $OUT"
