"""Compare B and C for one window via python -m evaluation.conditions.transition."""

from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.conditions.transition.run import create_transition_verification_record, write_transition_verification_record


def main() -> None:
    parser = argparse.ArgumentParser(description="条件Bの保存結果と通常実行で生成した条件Cの出力ファイルの比較結果を記録する")
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--layout-root", required=True, type=Path)
    parser.add_argument("--b-record", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    record = create_transition_verification_record(
        arguments.input_dir, arguments.layout_root, arguments.b_record,
    )
    write_transition_verification_record(record, arguments.output)
    print(f"{record['status']}: {arguments.output}")
    if record["status"] != "verified":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
