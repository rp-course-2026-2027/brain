#!/usr/bin/env bash
# Save the current /map topic as .pgm + .yaml (and optionally Cartographer .pbstream).
# Usage: scripts/save_map.sh [map_name] [--pbstream]
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MAP_NAME="${1:-test_zone}"
SAVE_PBSTREAM="${2:-}"
OUT_DIR="$ROOT/maps"
mkdir -p "$OUT_DIR"

echo "Saving OccupancyGrid (/map) to $OUT_DIR/$MAP_NAME.{pgm,yaml} ..."
ros2 run nav2_map_server map_saver_cli -f "$OUT_DIR/$MAP_NAME" --ros-args -p save_map_timeout:=10.0

if [ "$SAVE_PBSTREAM" = "--pbstream" ]; then
  echo "Saving Cartographer state to $OUT_DIR/$MAP_NAME.pbstream ..."
  ros2 service call /write_state cartographer_ros_msgs/srv/WriteState \
    "{filename: '$OUT_DIR/$MAP_NAME.pbstream', include_unfinished_submaps: true}"
fi

echo "Saved map artifacts in $OUT_DIR/"
