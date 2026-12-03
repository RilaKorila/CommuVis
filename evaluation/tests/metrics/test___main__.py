from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ReadabilityMainTest(unittest.TestCase):
    def test_cli_writes_snapshot_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "display.json"
            settings.write_text(json.dumps({"x_axis": {"minimum": 0, "maximum": 10},
                                            "y_axis": {"minimum": 0, "maximum": 10},
                                            "viewport": {"left": 0, "top": 0, "width": 100, "height": 100},
                                            "marker_diameter_px": 6}), encoding="utf-8")
            source = root / "a.json"
            source.write_text(json.dumps({"schema_version": "independent-layout/v2", "condition": "A", "status": "success", "dataset": "demo", "timestamp": 0,
                                          "layout": {"nodes": [{"id": "a", "community_id": "one", "x": 0, "y": 0}],
                                                     "edges": [], "communities": [{"community_id": "one", "node_ids": ["a"]}]}}), encoding="utf-8")
            output = root / "result.json"
            completed = subprocess.run(
                [sys.executable, "-m", "evaluation.metrics", "--condition", "A", "--dataset", "demo",
                 "--display-settings", str(settings), "--snapshot", f"0={source}", "--output", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["snapshots"][0]["timestamp"], 0)


if __name__ == "__main__":
    unittest.main()
