import argparse
import subprocess
import sys
import unittest
import random
import io

import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from temperature import at_threshold
from test_fan import FanTests


class TemperatureTests(unittest.TestCase):
    def test_temperature(self):
        self.assertFalse(at_threshold(69))


class PowerTests(unittest.TestCase):
    def test_power_watts(self):
        voltage = 12
        current = 2
        self.assertEqual(voltage * current, 24)

def select_tests(changed_files, mapping, all_tests):
    unknown_files = set(changed_files) - set(mapping)

    if unknown_files:
        print("未知變更，回退全量", sorted(unknown_files), flush=True)
        return list(all_tests)

    selected = []
    seen = set()

    for filename in changed_files:
        for test in mapping[filename]:
            if test.id() not in seen:
                selected.append(test)
                seen.add(test.id())

    return selected


def main():
    result = subprocess.run(
        ["git", "diff", "--name-only", "HEAD", "--"],
        check=True,
        capture_output=True,
        text=True,
    )
    changed_files = result.stdout.splitlines()
    print("變更檔案", changed_files, flush=True)


    temperature_test = TemperatureTests("test_temperature")
    fan_test = FanTests("test_fan_at_70")
    power_test = PowerTests("test_power_watts")

    all_tests = [temperature_test, fan_test, power_test]

    # 每個程式檔案直接對應的測試
    direct_map = {
        "tools/temperature.py": [temperature_test],
    }

    # 每個程式檔案可能影響的相關測試
    expanded_map = {
        "tools/temperature.py": [temperature_test, fan_test],
    }


    started = perf_counter()
    direct_tests = select_tests(changed_files, direct_map, all_tests)
    direct_selection_seconds = perf_counter() - started

    started = perf_counter()
    expanded_tests = select_tests(changed_files, expanded_map, all_tests)
    expanded_selection_seconds = perf_counter() - started


    scenarios = {
        "no_change": {
            "defect_id": None,
            "revealing_tests": set(),
        },
        "temperature_boundary_gt70": {
            "defect_id": "DEFECT-001",
            "revealing_tests": {FanTests("test_fan_at_70").id()},
        },
        "temperature_threshold_too_low": {
            "defect_id": "DEFECT-002",
            "revealing_tests": {
                TemperatureTests("test_temperature").id(),
            },
        },
        "temperature_equivalent_change": {
            "defect_id": None,
            "revealing_tests": set(),
        },
    }


    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scenario",
        required=True,
        choices=scenarios,
    )

    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    scenario_id = args.scenario
    scenario = scenarios[scenario_id]
    known_defect_id = scenario["defect_id"]
    defect_revealing_tests = scenario["revealing_tests"]

    records = []


    strategies = [
        ("A 全量", all_tests, 0.0),
        ("B 直接選取", direct_tests, direct_selection_seconds),
        ("C 擴大選取", expanded_tests, expanded_selection_seconds),
    ]

    random.Random(args.seed).shuffle(strategies)

    for label, tests, selection_seconds in strategies:
        print(f"\n{label}", flush=True)

        report = io.StringIO()
        suite = unittest.TestSuite(tests)

        started = perf_counter()
        result = unittest.TextTestRunner(
            stream=report,
            verbosity=2,
        ).run(suite)
        elapsed = perf_counter() - started

        # 計時結束後才輸出報告
        print(report.getvalue(), end="", flush=True)

        failed_tests = [test.id() for test, _ in result.failures]
        error_tests = [test.id() for test, _ in result.errors]

        if result.testsRun == 0:
            status = "not_run"
        elif result.wasSuccessful():
            status = "passed"
        else:
            status = "failed"

        detected_known_defect = (
            bool(set(failed_tests) & defect_revealing_tests)
            if known_defect_id is not None
            else None
        )

        records.append({
            "strategy": label,
            "status": status,
            "tests_run": result.testsRun,
            "failed_tests": failed_tests,
            "error_tests": error_tests,
            "elapsed_seconds": elapsed,
            "selection_ratio": result.testsRun / len(all_tests),
            "reduction_ratio": 1 - result.testsRun / len(all_tests),
            "detected_known_defect": detected_known_defect,
            "selection_seconds": selection_seconds,
            "selection_and_execution_seconds": selection_seconds + elapsed,
        })

        print(
            f"摘要 {label}｜執行 {result.testsRun} 個"
            f"｜狀態 {status}"
            f"｜斷言失敗 {failed_tests}"
            f"｜執行錯誤 {error_tests}"
        )

    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    tracked_diff = subprocess.run(
        ["git", "diff", "--binary", "HEAD", "--"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout

    experiment = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "changed_files": changed_files,
        "results": records,
        "scenario_id": scenario_id,
        "known_defect_id": known_defect_id,
        "base_commit": revision,
        "tracked_diff": tracked_diff,
        "python_version": sys.version,
        "order_seed": args.seed,
        "strategy_order": [label for label, _, _ in strategies],
        "batch_id": args.batch_id,
        "timing_mode": "buffered_report",
    }

    output_dir = Path("results")
    output_dir.mkdir(exist_ok=True)

    output_path = output_dir / (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        + ".json"
    )
    output_path.write_text(
        json.dumps(experiment, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"\n實驗紀錄已儲存：{output_path}")


if __name__ == "__main__":
    main()
