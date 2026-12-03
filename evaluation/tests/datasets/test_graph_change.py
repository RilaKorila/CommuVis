"""Verify the graph structural change metric for a dataset."""

from __future__ import annotations

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.datasets.graph_change import (
    discover_snapshots,
    load_undirected_edges,
    measure_graph_change,
    write_graph_change_csv,
)


class GraphChangeTests(unittest.TestCase):
    def test_overlap_and_classification_boundaries(self) -> None:
        five_edges = {(str(index), str(index + 1)) for index in range(5)}
        cases = (
            (five_edges, five_edges, 1.0, "Minor"),
            ({("a", "b")}, {("c", "d")}, 0.0, "Major"),
            (five_edges, set(list(five_edges)[:4]), 0.8, "Minor"),
            (five_edges, set(list(five_edges)[:3]) | {("x", "y")}, 0.5, "Major"),
            (five_edges, set(list(five_edges)[:3]), 0.6, "Major"),
            (five_edges, set(list(five_edges)[:4]) | {("x", "y")}, 4 / 6, "Medium"),
            (set(), set(), None, "N/A"),
            (set(), {("a", "b")}, 0.0, "Major"),
        )
        for earlier, later, expected_overlap, expected_class in cases:
            with self.subTest(expected_overlap=expected_overlap, expected_class=expected_class):
                metric = measure_graph_change("sample", [(0, earlier), (1, later)])[0]
                self.assertEqual(metric.edge_overlap, expected_overlap)
                self.assertEqual(metric.change_class, expected_class)

    def test_endpoint_order_and_duplicate_edges_are_collapsed(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "graph-3.txt"
            path.write_text("a\tb\nb a\na,b\n", encoding="utf-8")
            self.assertEqual(load_undirected_edges(path), {("a", "b")})

    def test_all_adjacent_pairs_are_written_in_numeric_order(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            input_directory = Path(temporary_directory) / "input"
            input_directory.mkdir()
            for timestamp, contents in ((10, "b a\n"), (2, "a b\n"), (7, "c d\n")):
                (input_directory / f"graph-{timestamp}.txt").write_text(contents, encoding="utf-8")
            output_path = Path(temporary_directory) / "graph_change_metrics.csv"
            results = write_graph_change_csv(input_directory, "sample", output_path)
            self.assertEqual([(row.timestamp_from, row.timestamp_to) for row in results], [(2, 7), (7, 10)])
            with output_path.open(encoding="utf-8", newline="") as source:
                rows = list(csv.DictReader(source))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["dataset"], "sample")
            self.assertEqual(rows[0]["edges_from"], "1")
            self.assertEqual(rows[0]["common_edges"], "0")
            self.assertEqual(rows[0]["union_edges"], "2")
            self.assertEqual(rows[1]["timestamp_to"], "10")

    def test_empty_pair_is_serialized_as_blank_overlap(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            input_directory = Path(temporary_directory) / "input"
            input_directory.mkdir()
            for timestamp in (0, 1):
                (input_directory / f"graph-{timestamp}.txt").write_text("", encoding="utf-8")
            output_path = Path(temporary_directory) / "metrics.csv"
            write_graph_change_csv(input_directory, "empty", output_path)
            with output_path.open(encoding="utf-8", newline="") as source:
                row = next(csv.DictReader(source))
            self.assertEqual(row["edge_overlap"], "")
            self.assertEqual(row["change_class"], "N/A")

    def test_one_timestamp_writes_header_only(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            input_directory = Path(temporary_directory) / "input"
            input_directory.mkdir()
            (input_directory / "graph-4.txt").write_text("a b\n", encoding="utf-8")
            output_path = Path(temporary_directory) / "metrics.csv"
            self.assertEqual(write_graph_change_csv(input_directory, "single", output_path), [])
            with output_path.open(encoding="utf-8", newline="") as source:
                self.assertEqual(list(csv.DictReader(source)), [])

    def test_native_network_year_files_are_discovered(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            input_directory = Path(temporary_directory)
            network_directory = input_directory / "ntwk"
            network_directory.mkdir()
            (network_directory / "2010.tsv").write_text("a\tb\n", encoding="utf-8")
            (network_directory / "2009.tsv").write_text("b\ta\n", encoding="utf-8")
            self.assertEqual([timestamp for timestamp, _ in discover_snapshots(input_directory)], [2009, 2010])


if __name__ == "__main__":
    unittest.main()
