from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.analyses.result_jsonl import load_comparison_jsonl, validate_comparison_row, write_comparison_jsonl


def valid_row() -> dict:
    metric_a = {"value": 0.4, "denominator": 2, "missing_reason": None}
    metric_b = {"value": 0.2, "denominator": 2, "missing_reason": None}
    return {
        "schema_version": "comparison-pair/v1", "dataset": "demo", "window": "w0", "mode": "overview",
        "event_group_id": "e0", "event_type": "split", "source_timestamp": 0, "target_timestamp": 1,
        "conditions": {
            "A": {"seed": 1, "commit": "a", "source_sha256": "a" * 64, "metrics": {"movement": metric_a}},
            "B": {"seed": 2, "commit": "b", "source_sha256": "b" * 64, "metrics": {"movement": metric_b}},
        },
        "paired_differences": {"movement": {"value": 0.2, "denominator": 1, "missing_reason": None}},
        "coverage": {"eligible_dynamic_community_count": 1, "eligible_dynamic_community_ids": ["d0"]},
        "display": {"x_axis": {"minimum": 0, "maximum": 10}, "y_axis": {"minimum": 0, "maximum": 10},
                    "viewport": {"left": 0, "top": 0, "width": 100, "height": 100},
                    "marker_diameter_px": 6},
    }


class ResultJsonlTest(unittest.TestCase):
    def test_round_trip_and_b_c_format_reuse(self) -> None:
        row = valid_row()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pairs.jsonl"
            write_comparison_jsonl([row], path)
            self.assertEqual(load_comparison_jsonl(path), [row])
            with self.assertRaises(FileExistsError):
                write_comparison_jsonl([row], path)
        bc = copy.deepcopy(row)
        bc["conditions"]["C"] = bc["conditions"].pop("A")
        validate_comparison_row(bc)

    def test_missing_fields_types_and_missing_reason_are_rejected_on_load(self) -> None:
        cases = (
            (lambda row: row.pop("dataset"), "dataset"),
            (lambda row: row.update(source_timestamp=True), "source_timestamp"),
            (lambda row: row["conditions"]["A"]["metrics"]["movement"].update(value=None), "missing_reason"),
            (lambda row: row["conditions"]["A"]["metrics"]["movement"].update(denominator="2"), "denominator"),
            (lambda row: row["paired_differences"]["movement"].update(value=float("nan")), "paired_differences"),
            (lambda row: row["display"]["viewport"].update(width="100"), "viewport.width"),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pairs.jsonl"
            for mutate, expected in cases:
                row = valid_row()
                mutate(row)
                with self.subTest(expected=expected):
                    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
                    with self.assertRaises(ValueError) as caught:
                        load_comparison_jsonl(path)
                    self.assertIn(expected, str(caught.exception))
                    self.assertIn(":1:", str(caught.exception))
            path.write_text(json.dumps(valid_row()) + "\n" + "{}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, ":2:"):
                load_comparison_jsonl(path)


if __name__ == "__main__":
    unittest.main()
