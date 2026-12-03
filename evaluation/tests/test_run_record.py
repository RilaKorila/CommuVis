from __future__ import annotations

import json
import sys
from pathlib import Path

from evaluation.cli.run import create_run_record, main


def test_run_record_records_same_input_hash_seed_and_commit(tmp_path: Path) -> None:
    input_path = tmp_path / "input.json"
    input_path.write_text('{"timestamp": 0, "nodes": []}\n', encoding="utf-8")
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps({"dataset": "fixture", "condition": "A", "seed": 11, "commit": "abc123"}),
        encoding="utf-8",
    )

    first = create_run_record(config_path, input_path, tmp_path / "first.jsonl")
    second = create_run_record(config_path, input_path, tmp_path / "second.jsonl")

    assert first["input_hash"] == second["input_hash"]
    assert first["seed"] == second["seed"] == 11
    assert first["commit"] == second["commit"] == "abc123"
    assert first["schema_version"] == "evaluation-run-record/v1"


def test_record_command_writes_run_record_json(tmp_path: Path, monkeypatch) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text('{"dataset":"fixture","condition":"A","seed":11}', encoding="utf-8")
    input_path = tmp_path / "input.json"
    input_path.write_text("{}", encoding="utf-8")
    record_path = tmp_path / "run-record.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["evaluation", "record", "--config", str(config_path), "--input", str(input_path),
         "--output", str(tmp_path / "results.jsonl"), "--record", str(record_path)],
    )

    main()

    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["schema_version"] == "evaluation-run-record/v1"
    assert record["dataset"] == "fixture"
