#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

TESTBED_ROOT = Path(__file__).resolve().parents[1]
if str(TESTBED_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTBED_ROOT))

from isolation_testbed.scenarios import (
    SCENARIO_SPECS,
    evaluate_scenario_result,
    format_markdown_summary,
)


def load_records(results_dir: Path, scenario_ids: list[str]) -> list[dict]:
    records: list[dict] = []
    for sid in scenario_ids:
        record_path = results_dir / f"{sid}.json"
        if not record_path.is_file():
            raise FileNotFoundError(f"Missing scenario result file: {record_path}")
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record["scenario_id"] = sid
        records.append(record)
    return records


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", required=True)
    parser.add_argument(
        "--scenarios",
        default=",".join(SCENARIO_SPECS.keys()),
    )
    args = parser.parse_args()

    scenario_ids = [s.strip() for s in args.scenarios.split(",") if s.strip()]
    records = load_records(Path(args.results_dir), scenario_ids)

    print("\n=== Benchmark Contract Verification ===")
    failed = 0
    for rec in records:
        sid = rec["scenario_id"]
        violations = evaluate_scenario_result(sid, rec)
        if violations:
            failed += 1
            print(f"[FAIL] {sid}:")
            for item in violations:
                print(f"  - {item}")
        else:
            print(f"[PASS] {sid}")

    print("\n=== Measured Benchmark Summary ===")
    print(format_markdown_summary(records))

    if failed > 0:
        print(f"\nBENCHMARK_VERIFICATION_FAILED ({failed} scenario(s) failed)")
        return 1
    print(f"\nBENCHMARK_SUITE_OK ({len(records)}/{len(records)} scenarios verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
