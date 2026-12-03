"""Run condition A for one timestamp via python -m evaluation.conditions.independent."""

from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.conditions.independent.community_layout import IndependentLayoutSettings
from evaluation.conditions.independent.run import create_independent_run_record, write_independent_run_record


def main() -> None:
    parser = argparse.ArgumentParser(description="単一snapshotから条件Aの時刻別独立layoutを生成する")
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--timestamp", required=True, type=int)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    settings = IndependentLayoutSettings()
    record = create_independent_run_record(
        arguments.input_dir,
        arguments.timestamp,
        dataset=arguments.dataset,
        seed=arguments.seed,
        commit=arguments.commit,
        settings=settings,
    )
    write_independent_run_record(record, arguments.output)
    print(f"{record['status']}: {arguments.output}")
    if record["status"] != "success":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
