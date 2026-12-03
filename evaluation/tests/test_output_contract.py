from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

FIXTURE = Path(__file__).parent / "fixtures" / "minimal-output.jsonl"
SCHEMA = Path(__file__).resolve().parents[1] / "contracts" / "evaluation-output.schema.json"


def _validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def test_minimal_fixture_matches_output_contract() -> None:
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    _validator().validate(record)


def test_missing_reason_is_required_when_value_is_missing() -> None:
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    record["value"] = None
    record["missing_reason"] = "no_visible_edges"
    _validator().validate(record)


def test_missing_value_without_reason_is_rejected() -> None:
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    record["value"] = None
    with pytest.raises(ValidationError):
        _validator().validate(record)
