#!/usr/bin/env bash
# Portable functional checks; no ROS installation or robot hardware required.
set -euo pipefail
repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo_root"
export PYTHONPATH="$repo_root/src/robots_bringup:$repo_root/tb3_tools/tb3_ping${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
python -m pytest     tb3_tools/tb3_ping/test     src/robots_bringup/test/test_boot_ping.py     src/robots_bringup/test/test_robot_ping.py     src/robots_bringup/test/test_tf_names.py     src/robots_bringup/test/test_hardware_config.py     src/robots_bringup/test/test_sdf_patcher.py     -m 'not ros' "$@"
node --test tb3_tools/tb3_ping/test/drive.test.cjs
for script in src/robots_bringup/boot/*.sh scripts/checks.sh; do
    bash -n "$script"
done
for script in tb3_tools/tb3_ping/static/*.js; do
    node --check "$script"
done
