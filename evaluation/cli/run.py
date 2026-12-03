from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from evaluation.common.run_metadata import resolve_commit, sha256_file


def _load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Evaluation config must be a JSON object")
    return config


def create_run_record(config_path: Path, input_path: Path, output_path: Path) -> dict[str, Any]:
    """Build run records from the evaluation configuration and input files."""
    config = _load_config(config_path)
    required = ("dataset", "condition", "seed")
    missing = [key for key in required if key not in config]
    if missing:
        raise ValueError(f"Evaluation config is missing required keys: {', '.join(missing)}")

    run_record = {
        "schema_version": "evaluation-run-record/v1",
        "dataset": config["dataset"],
        "condition": config["condition"],
        "mode": config.get("mode"),
        "seed": config["seed"],
        "commit": resolve_commit(config.get("commit")),
        "input_hash": sha256_file(input_path),
        "input_path": str(input_path),
        "output_path": str(output_path),
        "weights": config.get("weights", {}),
        "iteration": config.get("iteration"),
    }
    return run_record


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare reproducible layout-evaluation runs.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    record_parser = subparsers.add_parser("record", help="Write a run record without generating layouts.")
    record_parser.add_argument("--config", required=True, type=Path)
    record_parser.add_argument("--input", required=True, type=Path)
    record_parser.add_argument("--output", required=True, type=Path)
    record_parser.add_argument("--record", required=True, type=Path)

    return parser.parse_args()


def main() -> None:
    """Run the CLI that generates a run record."""
    args = _parse_args()
    if args.command == "record":
        run_record = create_run_record(args.config, args.input, args.output)
        args.record.parent.mkdir(parents=True, exist_ok=True)
        args.record.write_text(json.dumps(run_record, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote run record: {args.record}")


if __name__ == "__main__":
    main()
