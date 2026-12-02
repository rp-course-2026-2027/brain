#!/usr/bin/env bash
# Check that Repo B + docs/patches/ == sim/. usage: check_patches.sh <repo_b_at_53d1ca9>
set -e
REPO_B=${1:?path to a pristine youbot_nav2_ros2 clone}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

cp -a "$REPO_B/youbot_description" "$REPO_B/youbot_gazebo" "$TMP/"
for p in "$ROOT"/docs/patches/*.diff; do
  echo "applying $(basename "$p")"
  patch -s -p1 -d "$TMP" < "$p"
done
if diff -r "$TMP/youbot_description" "$ROOT/sim/youbot_description" > "$TMP.diff" \
   && diff -r "$TMP/youbot_gazebo" "$ROOT/sim/youbot_gazebo" >> "$TMP.diff"; then
  echo "OK: pristine Repo B + all patches == sim/"
else
  echo "MISMATCH between patched Repo B and sim/:"; cat "$TMP.diff"; rm -f "$TMP.diff"; exit 1
fi
rm -f "$TMP.diff"
