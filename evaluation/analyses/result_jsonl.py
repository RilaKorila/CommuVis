"""Validate the comparison JSONL supplied for aggregation."""

from __future__ import annotations

import json
from math import isfinite
from pathlib import Path
from typing import Any, Mapping


def _object(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def _nonnegative_integer(value: Any, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def _integer(value: Any, label: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{label} must be an integer")
    return value


def _metric(value: Any, label: str) -> None:
    item = _object(value, label)
    _nonnegative_integer(item.get("denominator"), f"{label}.denominator")
    result = item.get("value")
    reason = item.get("missing_reason")
    if result is None:
        _nonempty_string(reason, f"{label}.missing_reason")
    elif type(result) not in (int, float) or not isfinite(result) or reason is not None or item["denominator"] == 0:
        raise ValueError(f"{label} must have a finite value and null missing_reason")


def validate_comparison_row(value: Any) -> Mapping[str, Any]:
    """Validate the shared A/B and B/C pair format and require reasons for missing values."""

    row = _object(value, "comparison row")
    if row.get("schema_version") != "comparison-pair/v1":
        raise ValueError("unsupported comparison row schema_version")
    for key in ("dataset", "window", "mode", "event_group_id", "event_type"):
        _nonempty_string(row.get(key), key)
    source_timestamp = _nonnegative_integer(row.get("source_timestamp"), "source_timestamp")
    target_timestamp = _nonnegative_integer(row.get("target_timestamp"), "target_timestamp")
    if target_timestamp <= source_timestamp:
        raise ValueError("target_timestamp must follow source_timestamp")
    conditions = _object(row.get("conditions"), "conditions")
    if len(conditions) != 2 or not set(conditions).issubset({"A", "B", "C"}):
        raise ValueError("conditions must contain two distinct A/B/C records")
    metric_names = None
    for name, value in conditions.items():
        condition = _object(value, f"conditions.{name}")
        if name == "C" and condition.get("seed") is None:
            _nonempty_string(condition.get("seed_missing_reason"), "conditions.C.seed_missing_reason")
        else:
            _integer(condition.get("seed"), f"conditions.{name}.seed")
        if name == "C" and condition.get("commit") is None:
            _nonempty_string(condition.get("commit_missing_reason"), "conditions.C.commit_missing_reason")
        else:
            _nonempty_string(condition.get("commit"), f"conditions.{name}.commit")
        source_hash = _nonempty_string(condition.get("source_sha256"), f"conditions.{name}.source_sha256")
        if len(source_hash) != 64 or any(character not in "0123456789abcdefABCDEF" for character in source_hash):
            raise ValueError(f"conditions.{name}.source_sha256 must be SHA-256")
        metrics = _object(condition.get("metrics"), f"conditions.{name}.metrics")
        if not metrics:
            raise ValueError(f"conditions.{name}.metrics must not be empty")
        if metric_names is not None and set(metrics) != metric_names:
            raise ValueError("condition metric names must match")
        metric_names = set(metrics)
        for metric_name, metric_value in metrics.items():
            _nonempty_string(metric_name, "metric name")
            _metric(metric_value, f"conditions.{name}.metrics.{metric_name}")
    differences = _object(row.get("paired_differences"), "paired_differences")
    if set(differences) != metric_names:
        raise ValueError("paired difference metric names must match condition metrics")
    for metric_name, metric_value in differences.items():
        _metric(metric_value, f"paired_differences.{metric_name}")
    coverage = _object(row.get("coverage"), "coverage")
    _nonnegative_integer(coverage.get("eligible_dynamic_community_count"), "coverage.eligible_dynamic_community_count")
    identifiers = coverage.get("eligible_dynamic_community_ids")
    if not isinstance(identifiers, list) or len(identifiers) != coverage["eligible_dynamic_community_count"]:
        raise ValueError("coverage.eligible_dynamic_community_ids count differs")
    if any(not isinstance(identifier, str) or not identifier.strip() for identifier in identifiers) or len(set(identifiers)) != len(identifiers):
        raise ValueError("coverage.eligible_dynamic_community_ids must be unique nonempty strings")
    display = _object(row.get("display"), "display")
    for axis_name in ("x_axis", "y_axis"):
        axis = _object(display.get(axis_name), f"display.{axis_name}")
        minimum, maximum = axis.get("minimum"), axis.get("maximum")
        if (type(minimum) not in (int, float) or type(maximum) not in (int, float)
                or not isfinite(minimum) or not isfinite(maximum) or minimum >= maximum):
            raise ValueError(f"display.{axis_name} must have increasing finite bounds")
    viewport = _object(display.get("viewport"), "display.viewport")
    for key in ("left", "top", "width", "height"):
        coordinate = viewport.get(key)
        if type(coordinate) not in (int, float) or not isfinite(coordinate):
            raise ValueError(f"display.viewport.{key} must be finite")
        if key in ("width", "height") and coordinate <= 0:
            raise ValueError(f"display.viewport.{key} must be positive")
    marker_diameter_px = display.get("marker_diameter_px")
    if (type(marker_diameter_px) not in (int, float) or not isfinite(marker_diameter_px)
            or marker_diameter_px <= 0):
        raise ValueError("display.marker_diameter_px must be finite and positive")
    return row


def load_comparison_jsonl(path: Path) -> list[Mapping[str, Any]]:
    """Check all rows before aggregating."""

    records = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise ValueError(f"{path}:{line_number}: blank JSONL line")
        try:
            records.append(validate_comparison_row(json.loads(line)))
        except (ValueError, json.JSONDecodeError) as error:
            raise ValueError(f"{path}:{line_number}: {error}") from error
    return records


def write_comparison_jsonl(records: list[Mapping[str, Any]], path: Path) -> None:
    """Save validated pairs while preserving the original artifacts."""

    for record in records:
        validate_comparison_row(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output_file:
        for record in records:
            output_file.write(json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")
