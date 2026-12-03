import json
from pathlib import Path
import tempfile
import unittest

from dashboard_pipeline.data.smooth_dblp_ego_datasets import export_dataset, read_snapshots


class SmoothDblpEgoDatasetsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.source.mkdir()
        for year in (2005, 2007):
            (self.source / f"graph-{year}.txt").write_text("2\t1\n")
            (self.source / f"communities-{year}.txt").write_text("0\t['1', '2', '3']\n")
        self.snapshots = read_snapshots(self.source)
        self.partitions = {year: {"a": {"1", "2"}, "b": {"3"}} for year in self.snapshots}

    def test_preserves_original_years_graph_bytes_and_isolated_nodes(self):
        output = self.root / "DBLP_fixture_Smoothed-Graph"
        result = export_dataset(self.source, output, self.snapshots, self.partitions, {"alpha": 0.9})
        self.assertEqual([row["year"] for row in result["snapshots"]], [2005, 2007])
        for year in self.snapshots:
            self.assertEqual((output / f"graph-{year}.txt").read_bytes(), b"2\t1\n")
        self.assertEqual(set(read_snapshots(output)[2005]), {"1", "2", "3"})
        self.assertEqual(json.loads((output / "dataset_meta.json").read_text())["alpha"], 0.9)

    def test_rejects_overwrite(self):
        output = self.root / "existing"
        output.mkdir()
        marker = output / "keep.txt"
        marker.write_text("keep")
        with self.assertRaises(FileExistsError):
            export_dataset(self.source, output, self.snapshots, self.partitions, {})
        self.assertEqual(marker.read_text(), "keep")

    def test_rejects_missing_overlapping_and_foreign_cd_members(self):
        for groups in ({"a": {"1", "2"}}, {"a": {"1", "2"}, "b": {"2", "3"}},
                       {"a": {"1", "2", "3", "4"}}):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                export_dataset(self.source, self.root / "invalid", self.snapshots,
                               {2005: groups, 2007: groups}, {})
        self.assertFalse((self.root / "invalid").exists())

    def test_rejects_input_year_mismatch(self):
        (self.source / "graph-2009.txt").write_text("1\t2\n")
        with self.assertRaises(ValueError):
            read_snapshots(self.source)


if __name__ == "__main__":
    unittest.main()
