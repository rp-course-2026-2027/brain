#!/usr/bin/env bash
# Fill sim/ with gokulkchenchani/youbot_nav2_ros2 (pinned commit) + NAV-A patches.
# Usage: scripts/setup_sim.sh [local_repo_b_clone]
set -euo pipefail

REPO_B_COMMIT=53d1ca9c6b9d8e32d7659689757913df59329656
URL="https://codeload.github.com/gokulkchenchani/youbot_nav2_ros2/tar.gz/$REPO_B_COMMIT"
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SIM="$ROOT/sim"

for tool in curl tar patch; do
  command -v "$tool" > /dev/null || { echo "missing: $tool (or run this script inside the container)"; exit 1; }
done

if [ -e "$SIM/youbot_description" ] || [ -e "$SIM/youbot_gazebo" ]; then
  echo "sim/ already contains the packages. To start over: rm -rf sim/youbot_description sim/youbot_gazebo"
  exit 1
fi

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

if [ $# -ge 1 ]; then
  SRC=$(cd "$1" && pwd)
  if [ -d "$SRC/.git" ] && [ "$(git -C "$SRC" rev-parse HEAD)" != "$REPO_B_COMMIT" ]; then
    echo "$SRC is not at commit ${REPO_B_COMMIT:0:7}. Run: git -C $SRC checkout ${REPO_B_COMMIT:0:7}"
    exit 1
  fi
else
  for try in 1 2 3; do
    echo "downloading youbot_nav2_ros2 ${REPO_B_COMMIT:0:7} (try $try of 3) ..."
    curl -fL -# -o "$TMP/repo_b.tar.gz" "$URL" && break
    [ "$try" -lt 3 ] || { echo "download failed"; exit 1; }
    sleep 3
  done
  mkdir "$TMP/repo_b"
  tar -xzf "$TMP/repo_b.tar.gz" -C "$TMP/repo_b" --strip-components=1
  SRC="$TMP/repo_b"
fi

mkdir -p "$SIM"
cp -R "$SRC/youbot_description" "$SRC/youbot_gazebo" "$SIM/"
for p in "$ROOT"/patches/*.diff; do
  echo "applying $(basename "$p")"
  patch -s -p1 -d "$SIM" < "$p"
done

echo "${REPO_B_COMMIT:0:7}" > "$SIM/REPO_B_COMMIT"
chown -R --reference="$ROOT" "$SIM" 2> /dev/null || true
echo
echo "Done: sim/ is ready. Next: colcon build --symlink-install --base-paths sim nav_c_navigation"
