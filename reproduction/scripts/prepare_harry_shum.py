"""Restore calendar years in the TNetwork export and verify the partition."""

import argparse
import json
from pathlib import Path
from shutil import copyfile


def load_edges(path):
    return {tuple(sorted(map(int, line.split()))) for line in path.read_text().splitlines()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("clustering", type=Path)
    parser.add_argument("pipeline_input", type=Path)
    args = parser.parse_args()

    metadata = json.loads((args.clustering / "tnetwork_s1_meta.json").read_text())
    years_by_index = metadata["snapshot_index_map"]
    if sorted(map(int, years_by_index.values())) != list(range(2001, 2013)):
        raise ValueError("TNetwork did not export every year from 2001 to 2012")

    verified_exports = []
    for index, year in years_by_index.items():
        source_graph = args.clustering / f"graph-{index}.txt"
        source_communities = args.clustering / f"communities-{index}.txt"
        if load_edges(source_graph) != load_edges(args.dataset / f"{year}.tsv"):
            raise ValueError(f"{year}: TNetwork graph edges differ from the extracted graph")
        expected_nodes = set(map(int, (args.dataset / "nodes" / f"{year}.tsv").read_text().split()))
        membership = [
            int(node)
            for entry in source_communities.read_text().splitlines()
            for node in json.loads(entry.split("\t", 1)[1])
        ]
        if len(membership) != len(expected_nodes) or set(membership) != expected_nodes:
            raise ValueError(f"{year}: TNetwork communities do not partition the extracted nodes")
        verified_exports.extend([
            (source_graph, f"graph-{year}.txt"),
            (source_communities, f"communities-{year}.txt"),
        ])

    args.pipeline_input.mkdir(parents=True, exist_ok=True)
    for source_file, destination_name in verified_exports:
        copyfile(source_file, args.pipeline_input / destination_name)
    copyfile(args.dataset / "node_id_map.tsv", args.pipeline_input / "node_id_map.tsv")
    print(f"Verified graph and partition for {len(years_by_index)} snapshots")


if __name__ == "__main__":
    main()
