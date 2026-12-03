"""Export the selected Atlas cotton series to the Kotlin pipeline input format."""

import argparse
import hashlib
import json
from pathlib import Path

from evaluation.communityfabric_atlas.select_countries import (
    DATA_DIRECTORY,
    evaluate_trial,
    read_inputs,
    validate_ranking,
)


COUNTRY_COUNT = 100
THRESHOLD_USD = 50_000_000


def export_pipeline_input(output_directory: Path) -> dict:
    """Write paired yearly graph/community files after checking the frozen CD result."""
    validate_ranking()
    selection, rows = read_inputs()
    result = evaluate_trial(selection, rows, COUNTRY_COUNT, THRESHOLD_USD)
    saved_trials = json.loads((DATA_DIRECTORY / "country_selection_trials.json").read_text())
    saved_result = next(trial for trial in saved_trials if trial["country_count"] == COUNTRY_COUNT
                        and trial["threshold_usd"] == THRESHOLD_USD)
    if json.loads(json.dumps(result)) != saved_result:
        raise ValueError("current CD result differs from the frozen P4 trial")
    output_directory.mkdir(parents=True, exist_ok=True)
    if any(output_directory.iterdir()):
        raise FileExistsError(f"output directory must be empty: {output_directory}")

    per_year = {}
    selected_countries = set(result["selected_countries"])
    for year, snapshot in result["by_year"].items():
        directed_edges = {
            (exporter, importer) for row_year, exporter, importer, value in rows
            if row_year == year and exporter in selected_countries and importer in selected_countries
            and value > THRESHOLD_USD
        }
        edges = sorted({tuple(sorted(pair)) for pair in directed_edges})
        groups = snapshot["groups"]
        graph_nodes = {node for edge in edges for node in edge}
        assigned_nodes = [node for group in groups for node in group]
        if len(assigned_nodes) != len(set(assigned_nodes)) or set(assigned_nodes) != graph_nodes:
            raise ValueError(f"community assignment does not cover graph nodes in {year}")
        if len(edges) != snapshot["edges"] or len(directed_edges) != snapshot["directed_edges"]:
            raise ValueError(f"edge counts differ from the frozen trial in {year}")

        (output_directory / f"graph-{year}.txt").write_text(
            "".join(f"{source}\t{target}\n" for source, target in edges)
        )
        (output_directory / f"communities-{year}.txt").write_text(
            "".join(f"{index}\t{json.dumps(group)}\n" for index, group in enumerate(groups))
        )
        per_year[str(year)] = {
            "nodes": len(graph_nodes), "edges": len(edges), "communities": len(groups),
        }

    input_file = DATA_DIRECTORY / "country_selection_trade.csv"
    metadata = {
        "source": "Atlas HS92 chapter 52 current API snapshot, retrieved 2026-11-14",
        "source_csv_sha256": hashlib.sha256(input_file.read_bytes()).hexdigest(),
        "selected_country_count": COUNTRY_COUNT,
        "directed_export_threshold_usd": THRESHOLD_USD,
        "graph_projection": "unweighted undirected edge if either export direction exceeds threshold",
        "community_detection": "igraph Edge Betweenness, maximum modularity cut",
        "years": per_year,
    }
    (output_directory / "dataset_meta.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    arguments = parser.parse_args()
    metadata = export_pipeline_input(arguments.output_dir)
    print(json.dumps({"output_dir": str(arguments.output_dir), "years": metadata["years"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
