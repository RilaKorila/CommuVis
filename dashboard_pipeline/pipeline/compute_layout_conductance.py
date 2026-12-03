from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple


def _snapshot_index(path: Path) -> int:
    m = re.search(r"^graph-(\d+)$", path.stem)
    if not m:
        raise ValueError(f"Cannot parse snapshot index from filename: {path.name}")
    return int(m.group(1))


def _graph_components(data: dict[str, Any]) -> Tuple[Dict[str, str], List[Tuple[str, str]]]:
    """Extract the nodes and edges needed for conductance from a validated projection."""
    nodes = data.get("nodes", [])
    links = data.get("links", [])

    node_to_comm: Dict[str, str] = {}
    for node in nodes:
        node_id = str(node["id"])
        # Give each node without a metanodeId its own label.
        community_id = str(node.get("metanodeId", f"__missing__:{node_id}"))
        node_to_comm[node_id] = community_id

    edges: List[Tuple[str, str]] = []
    for link in links:
        source = str(link["source"])
        target = str(link["target"])
        if source == target:
            continue
        # Ignore endpoints without a node definition.
        if source not in node_to_comm or target not in node_to_comm:
            continue
        edges.append((source, target))

    return node_to_comm, edges


def _load_graph(path: Path) -> Tuple[Dict[str, str], List[Tuple[str, str]]]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return _graph_components(data)


def _conductance_by_community(node_to_comm: Dict[str, str], edges: List[Tuple[str, str]]) -> Dict[str, float]:
    deg: Dict[str, int] = {n: 0 for n in node_to_comm.keys()}
    for u, v in edges:
        deg[u] += 1
        deg[v] += 1

    total_vol = sum(deg.values())

    nodes_by_comm: Dict[str, set[str]] = {}
    for n, c in node_to_comm.items():
        nodes_by_comm.setdefault(c, set()).add(n)

    # cut(S) is the number of edges between S and its complement.
    cut_by_comm: Dict[str, int] = {c: 0 for c in nodes_by_comm.keys()}
    for u, v in edges:
        cu = node_to_comm[u]
        cv = node_to_comm[v]
        if cu != cv:
            cut_by_comm[cu] += 1
            cut_by_comm[cv] += 1

    cond: Dict[str, float] = {}
    for c, nodes in nodes_by_comm.items():
        vol = sum(deg[n] for n in nodes)
        other_vol = total_vol - vol
        denom = min(vol, other_vol)
        if denom <= 0:
            cond[c] = 0.0
        else:
            cond[c] = cut_by_comm[c] / float(denom)
    return cond


def write_conductance_outputs(
    graph_projections: Mapping[int, dict[str, Any]],
    out_dir: Path,
) -> tuple[Path, Path]:
    """Generate conductance artifacts for one validated window projection."""
    if not graph_projections:
        raise ValueError("graph_projections must not be empty")

    out_dir.mkdir(parents=True, exist_ok=True)
    summary_rows: List[Dict[str, object]] = []
    detailed: Dict[str, Dict[str, float]] = {}

    for timestamp, graph_projection in graph_projections.items():
        node_to_comm, edges = _graph_components(graph_projection)
        conductance = _conductance_by_community(node_to_comm, edges)
        values = list(conductance.values())
        mean_conductance = (sum(values) / len(values)) if values else 0.0

        summary_rows.append(
            {
                "timestamp": timestamp,
                "n_nodes": len(node_to_comm),
                "n_edges": len(edges),
                "n_communities": len(conductance),
                "mean_conductance": mean_conductance,
            }
        )
        detailed[str(timestamp)] = dict(sorted(conductance.items(), key=lambda item: item[0]))

    csv_path = out_dir / "conductance_by_timestamp.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(
            output_file,
            fieldnames=["timestamp", "n_nodes", "n_edges", "n_communities", "mean_conductance"],
        )
        writer.writeheader()
        writer.writerows(summary_rows)

    json_path = out_dir / "conductance_by_timestamp_detailed.json"
    with json_path.open("w", encoding="utf-8") as output_file:
        json.dump(detailed, output_file, ensure_ascii=False, indent=2)

    return csv_path, json_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compute per-timestamp conductance from step2_layout_json graph-*.json files."
    )
    parser.add_argument("input_dir", type=Path, help="Directory containing graph-*.json")
    parser.add_argument(
        "--out_dir",
        type=Path,
        default=None,
        help="Output directory. Defaults to input_dir.",
    )
    args = parser.parse_args()

    input_dir = args.input_dir
    if not input_dir.is_dir():
        raise ValueError(f"Directory not found: {input_dir}")

    out_dir = args.out_dir if args.out_dir is not None else input_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    json_files = sorted(
        [p for p in input_dir.glob("graph-*.json") if re.match(r"^graph-\d+\.json$", p.name)],
        key=_snapshot_index,
    )
    if not json_files:
        raise FileNotFoundError(f"No graph-*.json found in: {input_dir}")

    graph_projections = {
        _snapshot_index(path): json.loads(path.read_text(encoding="utf-8"))
        for path in json_files
    }
    csv_path, json_path = write_conductance_outputs(graph_projections, out_dir)

    print(f"[ok] {csv_path}")
    print(f"[ok] {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
