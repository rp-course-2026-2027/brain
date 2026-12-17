# Multi-Robot `/tf` and `/tf_static` Testbed (Issue #45)

Reproducible Docker Compose testbed (`Ubuntu 26.04` + `ROS 2 Lyrical Luth`) validating topic-remapped multi-robot TF trees (`/<robot_id>/tf` and `/<robot_id>/tf_static` with unprefixed `map -> odom -> base_link` frames) using real `robot_state_publisher` instances, an unprefixed KUKA youBot URDF, and an operator-side visualization-only `/fleet/tf` relay.

## Quick Start

```bash
uvx pytest -v ../../../tests/unit/test_multi_robot_tf_contracts.py
bash ./scripts/run_tf_benchmarks.sh
```
