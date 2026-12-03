"""Write adjacent-snapshot edge overlap ratios to CSV."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from pathlib import Path
import re


CSV_COLUMNS = (
    "dataset", "timestamp_from", "timestamp_to", "edges_from", "edges_to",
    "common_edges", "union_edges", "edge_overlap", "change_class",
)


@dataclass(frozen=True)
class GraphChangeMetric:
    dataset: str
    timestamp_from: int
    timestamp_to: int
    edges_from: int
    edges_to: int
    common_edges: int
    union_edges: int
    edge_overlap: float | None
    change_class: str


def discover_snapshots(input_directory: Path) -> list[tuple[int, Path]]:
    """List graph-<timestamp>.txt or ntwk/<year>.tsv in numeric order."""
    graph_files = [
        (int(match.group(1)), path)
        for path in input_directory.glob("graph-*.txt")
        if (match := re.fullmatch(r"graph-(\d+)\.txt", path.name))
    ]
    network_directory = input_directory / "ntwk" if (input_directory / "ntwk").is_dir() else input_directory
    network_files = [
        (int(path.stem), path)
        for path in network_directory.glob("*.tsv")
        if re.fullmatch(r"\d+", path.stem)
    ]
    if graph_files and network_files:
        raise ValueError(f"{input_directory}: graph TXT と year TSV が混在しています")
    snapshots = graph_files or network_files
    if not snapshots:
        raise ValueError(f"{input_directory}: graph-<timestamp>.txt または ntwk/<year>.tsv がありません")
    timestamps = [timestamp for timestamp, _ in snapshots]
    if len(timestamps) != len(set(timestamps)):
        raise ValueError(f"{input_directory}: timestamp が重複しています")
    return sorted(snapshots)


def load_undirected_edges(path: Path) -> set[tuple[str, str]]:
    """Read the first two columns of the edge file, order endpoints and remove duplicates."""
    edges: set[tuple[str, str]] = set()
    with path.open(encoding="utf-8") as source:
        for line_number, raw_line in enumerate(source, 1):
            if not raw_line.strip():
                continue
            fields = re.split(r"[\t\s,]+", raw_line.strip())
            if len(fields) < 2:
                raise ValueError(f"{path}:{line_number}: edge の両端が必要です")
            source_id, target_id = (field.strip('"\'') for field in fields[:2])
            if not source_id or not target_id:
                raise ValueError(f"{path}:{line_number}: edge endpoint が空です")
            edges.add((source_id, target_id) if source_id <= target_id else (target_id, source_id))
    return edges


def measure_graph_change(
    dataset: str, snapshots: list[tuple[int, set[tuple[str, str]]]],
) -> list[GraphChangeMetric]:
    """Measure all consecutive pairs in the supplied timestamp list."""
    results: list[GraphChangeMetric] = []
    for (timestamp_from, edges_from), (timestamp_to, edges_to) in zip(snapshots, snapshots[1:]):
        common_edges = len(edges_from & edges_to)
        union_edges = len(edges_from | edges_to)
        overlap = common_edges / union_edges if union_edges else None
        classification = (
            "N/A" if overlap is None else
            "Minor" if overlap >= 0.8 else
            "Major" if overlap <= 0.6 else "Medium"
        )
        results.append(GraphChangeMetric(
            dataset, timestamp_from, timestamp_to, len(edges_from), len(edges_to),
            common_edges, union_edges, overlap, classification,
        ))
    return results


def write_graph_change_csv(input_directory: Path, dataset: str, output_path: Path) -> list[GraphChangeMetric]:
    snapshots = [
        (timestamp, load_undirected_edges(path))
        for timestamp, path in discover_snapshots(input_directory)
    ]
    results = measure_graph_change(dataset, snapshots)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for result in results:
            row = asdict(result)
            row["edge_overlap"] = "" if result.edge_overlap is None else result.edge_overlap
            writer.writerow(row)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="データセットグラフの隣接timestamp間の構造変化を計測する")
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    results = write_graph_change_csv(args.input_dir, args.dataset, args.output)
    print(f"Wrote {len(results)} timestamp pairs: {args.output}")


if __name__ == "__main__":
    main()
