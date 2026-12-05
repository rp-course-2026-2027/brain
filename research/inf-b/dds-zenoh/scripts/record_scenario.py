#!/usr/bin/env python3
import argparse
import json
from pathlib import Path


def _parse_robot_stats(entries: list[str]) -> dict[str, dict]:
    stats: dict[str, dict] = {}
    for entry in entries:
        if "=" not in entry:
            raise ValueError(f"Expected --robot-stat ROBOT_ID=PATH, got {entry!r}")
        rid, raw_path = entry.split("=", 1)
        stats[rid.strip()] = json.loads(Path(raw_path).read_text(encoding="utf-8"))
    return stats


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe-file", required=True)
    parser.add_argument("--robot-stat", action="append", required=True)
    parser.add_argument("--out-file", required=True)
    parser.add_argument("--udp-mcast", type=int, required=True)
    parser.add_argument("--cli-default-ns-ok", choices=("true", "false"), default=None)
    parser.add_argument(
        "--loopback-multiproc-ok", choices=("true", "false"), default=None
    )
    parser.add_argument(
        "--wan-spoof-defense-ok", choices=("true", "false"), default=None
    )
    parser.add_argument("--hub-restart-cam-delta", type=int, default=None)
    args = parser.parse_args()

    robot_stats = _parse_robot_stats(args.robot_stat)
    record: dict[str, object] = {
        "probe": json.loads(Path(args.probe_file).read_text(encoding="utf-8")),
        "robot_stats": robot_stats,
        "udp_mcast_pkts": args.udp_mcast,
    }
    if args.cli_default_ns_ok is not None:
        record["cli_default_ns_rpc_ok"] = args.cli_default_ns_ok == "true"
    if args.loopback_multiproc_ok is not None:
        record["loopback_multiproc_ok"] = args.loopback_multiproc_ok == "true"
    if args.wan_spoof_defense_ok is not None:
        record["wan_spoof_defense_ok"] = args.wan_spoof_defense_ok == "true"
    if args.hub_restart_cam_delta is not None:
        record["hub_restart_local_cam_delta"] = args.hub_restart_cam_delta

    out_path = Path(args.out_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
