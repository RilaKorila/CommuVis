"""Apply the established tnetwork Smoothed-Graph method to the three DBLP egos."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.metadata
import inspect
import json
import os
from pathlib import Path
import random
import shutil
import sys

import networkx as nx


EGO_DATASETS = ("Hai_Jin_0001", "Jiawei_Han_0001", "Wen_Gao_0001")


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_snapshots(source_directory: Path) -> dict[int, nx.Graph]:
    graph_files = {int(path.stem.removeprefix("graph-")): path
                   for path in source_directory.glob("graph-*.txt")}
    community_files = {int(path.stem.removeprefix("communities-")): path
                       for path in source_directory.glob("communities-*.txt")}
    if not graph_files or graph_files.keys() != community_files.keys():
        raise ValueError(f"graph/community timestamp mismatch: {source_directory}")
    snapshots = {}
    for year, graph_file in sorted(graph_files.items()):
        if year < 0:
            raise ValueError("timestamps must be nonnegative")
        nodes = []
        for line in community_files[year].read_text().splitlines():
            if line.strip():
                _, members = line.split("\t", 1)
                group = ast.literal_eval(members)
                if not isinstance(group, list):
                    raise ValueError("community members must be a list")
                nodes.extend(str(node) for node in group)
        if len(nodes) != len(set(nodes)):
            raise ValueError(f"overlapping input communities in {year}")
        edges = []
        for line in graph_file.read_text().splitlines():
            if line.strip():
                source, target = line.split()
                edges.append(tuple(sorted((source, target))))
        if not edges or not {node for edge in edges for node in edge} <= set(nodes):
            raise ValueError(f"nonempty graph and complete node coverage required: {year}")
        graph = nx.Graph()
        graph.add_nodes_from(sorted(nodes))
        graph.add_edges_from(sorted(edges))
        snapshots[year] = graph
    return snapshots


def export_dataset(source_directory: Path, output_directory: Path,
                   snapshots: dict[int, nx.Graph], partitions: dict,
                   metadata: dict) -> dict:
    if set(partitions) != set(snapshots):
        raise ValueError("CD output timestamps differ from input")
    normalized_groups = {}
    for year, graph in snapshots.items():
        groups = sorted((sorted(str(node) for node in group)
                         for group in partitions[year].values()))
        members = [node for group in groups for node in group]
        if (any(not group for group in groups) or len(members) != len(set(members))
                or set(members) != set(graph)):
            raise ValueError(f"CD output must partition exactly the original nodes: {year}")
        normalized_groups[year] = groups
    output_directory.mkdir(parents=True, exist_ok=False)
    yearly = []
    input_hashes = {}
    snapshot_records = []
    for year, graph in snapshots.items():
        for filename in (f"graph-{year}.txt", f"communities-{year}.txt"):
            input_hashes[filename] = file_hash(source_directory / filename)
        shutil.copyfile(source_directory / f"graph-{year}.txt",
                        output_directory / f"graph-{year}.txt")
        groups = normalized_groups[year]
        (output_directory / f"communities-{year}.txt").write_text(
            "".join(f"{index}\t{json.dumps(group)}\n" for index, group in enumerate(groups))
        )
        yearly.append({"year": year, "nodes": len(graph), "edges": graph.number_of_edges(),
                       "communities": len(groups),
                       "modularity_original_graph": nx.community.modularity(
                           graph, [set(group) for group in groups], weight=None)})
        snapshot_records.append({"t": year, "nodes": sorted(graph),
                                 "edges": sorted(sorted(edge) for edge in graph.edges())})
    node_map = source_directory.parent.parent / "top_ego_datasets" / source_directory.name / "node_id_map.tsv"
    if node_map.is_file():
        shutil.copyfile(node_map, output_directory / "node_id_map.tsv")
        input_hashes["node_id_map.tsv"] = file_hash(node_map)
    (output_directory / "snapshots.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in snapshot_records))
    result = {**metadata, "dataset_name": output_directory.name,
              "source_directory": str(source_directory.resolve()),
              "input_sha256": input_hashes, "snapshots": yearly,
              "visualization_graph": "original unweighted graph; smoothing edges are CD-only",
              "community_ids": "timestamp-local; canonical pipeline recomputes transitions"}
    (output_directory / "dataset_meta.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def generate_datasets(source_root: Path, output_root: Path, alpha: float = 0.9,
                      seed: int = 42) -> list[dict]:
    if not 0 <= alpha <= 1 or not 0 <= seed < 2**32:
        raise ValueError("alpha must be in [0, 1]; seed must be an unsigned 32-bit integer")
    if os.environ.get("PYTHONHASHSEED") != str(seed):
        raise ValueError(f"run with PYTHONHASHSEED={seed} for reproducible set iteration")
    if output_root.exists():
        raise FileExistsError(f"use a new output directory: {output_root}")
    # Import the same implementation used by compare_dynamicCD.smoothed_graph.
    import numpy as np
    import tnetwork as tn
    import importlib

    snapshots_by_author = {author: read_snapshots(source_root / author) for author in EGO_DATASETS}
    source_modules = ("tnetwork.DCD.pure_python.smoothed_graph",
                      "tnetwork.DCD.pure_python.static_cd.louvain",
                      "tnetwork.DCD.algorithm_template")
    implementation_hashes = {}
    for module_name in source_modules:
        module_file = Path(inspect.getfile(importlib.import_module(module_name)))
        implementation_hashes[module_name] = file_hash(module_file)
    versions = {name: importlib.metadata.version(name)
                for name in ("tnetwork", "networkx", "numpy")}
    metadata = {"source": "DBLP year-local 1-hop ego induced graph",
                "algorithm": "tnetwork.DCD.smoothed_graph", "alpha": alpha,
                "seed": seed, "python_hash_seed": seed,
                "matching_jaccard_threshold": 0.3,
                "python_version": sys.version, "dependency_versions": versions,
                "implementation_sha256": implementation_hashes}
    output_root.mkdir(parents=True, exist_ok=False)
    results = []
    for author, snapshots in snapshots_by_author.items():
        random.seed(seed)
        np.random.seed(seed)
        dynamic_graph = tn.DynGraphSN()
        for year, graph in snapshots.items():
            dynamic_graph.add_snapshot(t=year, graphSN=graph.copy())
        communities = tn.DCD.smoothed_graph(dynamic_graph, alpha=alpha, threshold=0.3)
        dataset_name = f"DBLP_{author}_Smoothed-Graph_alpha-{alpha:g}_seed-{seed}"
        results.append(export_dataset(source_root / author, output_root / dataset_name,
                                      snapshots, communities.snapshot_communities(), metadata))
        print(f"[dataset] {output_root / dataset_name}", flush=True)
    (output_root / "datasets.json").write_text(json.dumps(results, indent=2) + "\n")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--alpha", type=float, default=0.9)
    parser.add_argument("--seed", type=int, default=42)
    arguments = parser.parse_args()
    if not 0 <= arguments.alpha <= 1 or not 0 <= arguments.seed < 2**32:
        parser.error("alpha must be in [0, 1]; seed must be an unsigned 32-bit integer")
    if os.environ.get("PYTHONHASHSEED") != str(arguments.seed):
        os.execve(sys.executable, [sys.executable, "-m", __spec__.name, *sys.argv[1:]],
                  {**os.environ, "PYTHONHASHSEED": str(arguments.seed)})
    generate_datasets(arguments.source_root, arguments.output_root, arguments.alpha, arguments.seed)


if __name__ == "__main__":
    main()
