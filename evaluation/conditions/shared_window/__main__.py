"""Generate one condition B window via python -m evaluation.conditions.shared_window."""

from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.conditions.shared_window.run import create_shared_window_run_record, write_shared_window_run_record


def main() -> None:
    parser = argparse.ArgumentParser(description="通常実行の初期Global Layoutから条件Bを生成する")
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--layout-root", required=True, type=Path)
    parser.add_argument("--window", required=True)
    parser.add_argument("--mode", required=True)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--fallback-seed", required=True, type=int)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    record = create_shared_window_run_record(
        arguments.input_dir,
        arguments.layout_root,
        arguments.window,
        arguments.mode,
        dataset=arguments.dataset,
        fallback_seed=arguments.fallback_seed,
        commit=arguments.commit,
    )
    write_shared_window_run_record(record, arguments.output)
    print(f"{record['status']}: {arguments.output}")
    if record["status"] != "success":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
