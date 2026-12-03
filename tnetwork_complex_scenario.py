from __future__ import annotations

import argparse
import json
import random
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

import tnetwork as tn

# =========================
# Experiment settings
# =========================
OUTPUT_ROOT = Path("results/tnetwork_theseus_s1")
SEED = 42
RUN_TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

# ---- Target scale ----
# total nodes ~ 80, communities <= 10
INIT_SIZES = [15, 12, 10, 8, 6, 4, 3, 2, 20]  # 8 stable + 1 Theseus = 9 communities
INIT_LABELS = ["A", "B", "C", "D", "E", "F", "G", "H", "T"]

# ---- Main Theseus event ----
THESEUS_START_DELAY = 5
THESEUS_NB_NODES_TO_REPLACE = 16   # Replace 80 percent of the 20 nodes for a strong Theseus event.
THESEUS_WAIT_STEP = 1              # Replace nodes at every step.
# The delay is the wait before the first replacement. The node count and step interval determine the duration.

# ---- Light noise from a small community birth and death ----
# Trigger this noise during Theseus, which starts at step 5 and replaces nodes over 16 steps.
NOISE_1_BIRTH_DELAY = 8
NOISE_1_DEATH_DELAY = 3
NOISE_1_SIZE = 10
NOISE_1_LABEL = "X1"

A_SHRINK_START_DELAY = 5
A_SHRINK_WAIT_STEP = 1

# ---- Parameters approximating the sharp and blurred paper settings ----
SHARP_PARAMS = {"alpha": 0.9, "beta": 0.05, "beta_r": 0.01}
# A slightly smaller beta keeps the blurred case challenging while reducing excessive mixing.
BLURRED_PARAMS = {"alpha": 0.8, "beta": 0.15, "beta_r": 0.02}
THESEUS_TRACK_LABELS = ("T", "U")





def _stable_sort_key(x: Any) -> Tuple[int, str]:
    s = str(x)
    return (len(s), s)


def _parse_node(x: Any) -> Any:
    s = str(x)
    if s.lstrip("-").isdigit():
        try:
            return int(s)
        except ValueError:
            return s
    return s

def _as_snapshot(dyn_graph: DynGraphIG, dyn_coms: DynCommunitiesIG, times: Sequence[Any]) -> Tuple[DynGraphSN, DynCommunitiesSN]:  # type: ignore # ignore: type
    dyn_graph_sn = dyn_graph.to_DynGraphSN(slices=1)
    dyn_coms_sn = dyn_coms.to_DynCommunitiesSN(slices=1)
    return dyn_graph_sn, dyn_coms_sn


def _slices_from_times(times: Sequence[Any]) -> List[Tuple[Any, Any]]:
    if not times:
        return []
    if len(times) == 1:
        t = times[0]
        if isinstance(t, (int, float)):
            return [(t, t + 1)]
        return [(t, t)]
    slices: List[Tuple[Any, Any]] = []
    for i in range(len(times) - 1):
        slices.append((times[i], times[i + 1]))
    last = times[-1]
    if isinstance(last, (int, float)):
        slices.append((last, last + 1))
    else:
        slices.append((last, last))
    return slices

def _get_timesteps(dyn_graph_sn: Any) -> List[Any]:
    return sorted(dyn_graph_sn.snapshots_timesteps())

def _graph_at_t(dyn_graph_sn: Any, t: Any) -> Any:
    try:
        g = dyn_graph_sn.snapshots(t)
        if g is not None:
            return g
    except TypeError:
        pass
    return dyn_graph_sn.graph_at_time(t)

def _communities_at_t(dyn_coms_sn: Any, t: Any) -> Mapping[Any, Iterable[Any]]:
    coms = dyn_coms_sn.communities(t)
    if isinstance(coms, Mapping):
        return coms

def _write_graph(path: Path, edges: Sequence[Tuple[Any, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for u, v in edges:
            f.write(f"{u}\t{v}\n")


def _write_communities(path: Path, coms: Mapping[Any, Iterable[Any]]) -> Dict[str, int]:
    labels = sorted(coms.keys(), key=_stable_sort_key)
    label_to_id = {str(lbl): idx for idx, lbl in enumerate(labels)}
    with path.open("w", encoding="utf-8") as f:
        for lbl in labels:
            cid = label_to_id[str(lbl)]
            members = sorted((_parse_node(n) for n in coms[lbl]), key=_stable_sort_key)
            f.write(f"{cid}\t{members}\n")
    return label_to_id


def _append_snapshot_jsonl(handle: Any, t: int, edges: List[Tuple[Any, Any]]) -> None:
    rec = {"t": t, "edges": [[u, v] for (u, v) in edges], "nodes": None}
    handle.write(json.dumps(rec, ensure_ascii=False) + "\n")

def createScenario(alpha: float, beta: float, beta_r: float, seed: int = 42) -> Tuple[Any, Any]:
    random.seed(seed)
    np.random.seed(seed)

    scenario = tn.ComScenario(
        alpha=alpha,
        external_density_penalty=beta,
        random_noise=beta_r,
        verbose=False,
    )

    # 1000 nodes across 20 communities, with 25 to 50 nodes per community.
    # Use 50 nodes for the communities that will split and smaller random sizes for the others.
    init_size = [50, 50, 20, 30, 50, 40, 40, 40, 40, 20, 20, 20, 20, 40, 40, 40, 40, 50, 50, 50]
    init_labels = [f"C{i:02d}" for i in range(20)]

    # Initial communities
    coms = scenario.INITIALIZE(init_size, init_labels)
    by_label = {com.label(): com for com in coms}

    # SPLIT x2
    # C00(50) -> C00(30) + C00a(20)
    com_C00, com_C00a = scenario.SPLIT(by_label["C00"], ["C00", "C00a"], [30, 20], delay=2)
    # C01(50) -> C01(25) + C01a(25)
    com_C01, com_C01a = scenario.SPLIT(by_label["C01"], ["C01", "C01a"], [25, 25], delay=8)

    # MERGE x2
    # C02 + C03 -> C03
    com_C03 = scenario.MERGE([by_label["C02"], by_label["C03"]], by_label["C03"].label(), delay=12)
    # C04 + C05 -> C05
    com_C05 = scenario.MERGE([by_label["C04"], by_label["C05"]], by_label["C05"].label(), delay=16)

    # Run the scenario
    print("シナリオ作成開始...")
    dyn_graph, dyn_coms = scenario.run()

    print("シナリオ作成完了。")
    return dyn_graph, dyn_coms


def filter_timestamp(dyn_graph: Any, dyn_coms: Any) -> Tuple[Any, Any]:
    """
    Filter out portions of the graph and communities with relatively little change between snapshots.
    """

    print("フィルタリング処理開始...")

    input_is_interval = hasattr(dyn_graph, "to_DynGraphSN") and callable(dyn_graph.to_DynGraphSN)
    if input_is_interval:
        dyn_graph_sn, dyn_coms_sn = _as_snapshot(dyn_graph, dyn_coms, times=1)
    else:
        dyn_graph_sn = dyn_graph
        dyn_coms_sn = dyn_coms

    removed_times = set()
    times = _get_timesteps(dyn_graph_sn)
    for t in times:
        g = _graph_at_t(dyn_graph_sn, t)
        coms_raw = _communities_at_t(dyn_coms_sn, t)
        coms = coms_raw if isinstance(coms_raw, Mapping) else {}

        all_nodes = set(g.nodes())
        community_nodes = set()
        for members in coms.values():
            community_nodes.update(members)

        # Mark timestamps with nodes that belong to no community for removal.
        unassigned_nodes = all_nodes - community_nodes
        if unassigned_nodes:
            removed_times.add(t)

    filtered_graph_sn = tn.DynGraphSN()
    filtered_coms_sn = tn.DynCommunitiesSN()
    for t in times:
        if t in removed_times:
            continue

        g = _graph_at_t(dyn_graph_sn, t)
        filtered_graph_sn.add_snapshot(t=t, graphSN=g.copy())

        coms_raw = _communities_at_t(dyn_coms_sn, t)
        coms = coms_raw if isinstance(coms_raw, Mapping) else {}
        filtered_communities = {lbl: set(nodes) for lbl, nodes in coms.items()}
        filtered_coms_sn.set_communities(t=t, communities=filtered_communities)

    if removed_times:
        removed_sorted = sorted(removed_times)
        preview = removed_sorted[:20]
        suffix = " ..." if len(removed_sorted) > 20 else ""
        print(f"[filter_timestamp] remove_timestamps={preview}{suffix} total={len(removed_sorted)}")

    print("フィルタリング処理完了。")
    if input_is_interval:
        return filtered_graph_sn.to_DynGraphIG(), filtered_coms_sn.to_DynCommunitiesIG(sn_duration=1)
    return filtered_graph_sn, filtered_coms_sn

def export_json(dyn_graph: Any, dyn_coms: Any, out_dir: Path, meta: Dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    if hasattr(dyn_graph, "to_DynGraphSN") and callable(dyn_graph.to_DynGraphSN):
        # Convert interval graphs to snapshots.
        TIME_SLICE = 1
        dyn_graph_sn, dyn_coms_sn = _as_snapshot(dyn_graph, dyn_coms, times=TIME_SLICE)
        times = _get_timesteps(dyn_graph_sn)
    else:
        # Use existing snapshots directly.
        dyn_graph_sn = dyn_graph
        dyn_coms_sn = dyn_coms
        times = _get_timesteps(dyn_graph_sn)

    t_map: Dict[int, Any] = {}
    labels_map_per_t: Dict[int, Dict[str, int]] = {}
    with (out_dir / "snapshots.jsonl").open("w", encoding="utf-8") as snapshots_f:
        for new_t, t in enumerate(times):
            g = _graph_at_t(dyn_graph_sn, t)
            coms_raw = _communities_at_t(dyn_coms_sn, t)
            coms = {str(lbl): set(nodes) for lbl, nodes in coms_raw.items()}
            edges = sorted(
                [(_parse_node(u), _parse_node(v)) for (u, v) in g.edges()],
                key=lambda e: (_stable_sort_key(e[0]), _stable_sort_key(e[1])),
            )
            _write_graph(out_dir / f"graph-{new_t}.txt", edges)
            labels_map_per_t[new_t] = _write_communities(out_dir / f"communities-{new_t}.txt", coms)
            _append_snapshot_jsonl(snapshots_f, new_t, edges)
            t_map[new_t] = t

    full_meta = {
        "generator": "tnetwork.ComScenario",
        "params": meta,
        "n_snapshots": len(times),
        "snapshot_index_map": {str(k): str(v) for k, v in t_map.items()},
        "community_label_to_numeric_id_per_snapshot": {
            str(t): labels_map_per_t[t] for t in sorted(labels_map_per_t)
        },
    }
    with (out_dir / "tnetwork_s1_meta.json").open("w", encoding="utf-8") as f:
        json.dump(full_meta, f, ensure_ascii=False, indent=2)

def visualize_tam(dyn_graph: Any, dyn_coms: Any, out_dir: Path, fname="tam_visualization.png") -> None:
    if hasattr(dyn_graph, "to_DynGraphSN") and callable(dyn_graph.to_DynGraphSN):
        # Convert interval graphs to snapshots.
        dyn_graph_sn, dyn_coms_sn = _as_snapshot(dyn_graph, dyn_coms, times=1)
    else:
        # Use existing snapshots directly.
        dyn_graph_sn = dyn_graph
        dyn_coms_sn = dyn_coms

    # Reindex timestamps to 0 through N minus 1 because the visualization uses their order.
    packed_graph_sn = tn.DynGraphSN()
    packed_coms_sn = tn.DynCommunitiesSN()
    times = _get_timesteps(dyn_graph_sn)
    for new_t, t in enumerate(times):
        g = _graph_at_t(dyn_graph_sn, t)
        packed_graph_sn.add_snapshot(t=new_t, graphSN=g.copy())
        coms_raw = _communities_at_t(dyn_coms_sn, t)
        coms = coms_raw if isinstance(coms_raw, Mapping) else {}
        packed_coms_sn.set_communities(t=new_t, communities={lbl: set(nodes) for lbl, nodes in coms.items()})

    node_order = packed_coms_sn.automatic_node_order()
    fig = tn.plot_longitudinal(packed_graph_sn, packed_coms_sn, nodes=node_order, height=300).figure
    fig.savefig(out_dir / fname, dpi=300)

def run_experiment(name: str, params: Dict[str, float], out_dir: Path) -> Path:
    dyn_graph, dyn_coms = createScenario(
        alpha=params["alpha"], # Controls how the internal density of a community varies with its size.
        beta=params["beta"], # Controls inter-community edges. Larger values produce more external edges and blur community boundaries.
        beta_r=params["beta_r"], # Random rewiring noise.
        seed=SEED,
    )
    
    filtered_graph, filtered_coms = filter_timestamp(dyn_graph, dyn_coms)

    export_json(filtered_graph, filtered_coms, out_dir=out_dir, meta={"name": name, **params, "seed": SEED})
    visualize_tam(filtered_graph, filtered_coms, out_dir)

    return out_dir

def main() -> int:
    parser = argparse.ArgumentParser(description="Generate tnetwork Theseus scenario datasets.")
    parser.add_argument(
        "--mode",
        choices=("sharp", "blurred", "both"),
        default="sharp",
        help="Run one condition at a time by default.",
    )
    parser.add_argument(
        "--out_dir",
        type=Path,
        default=None,
        help="Output directory for a single run. Cannot be used with --mode both.",
    )
    args = parser.parse_args()

    if args.out_dir is not None and args.mode == "both":
        raise ValueError("--out_dir cannot be used with --mode both. Please use sharp or blurred.")

    sharp_out_dir = args.out_dir if args.out_dir is not None else (OUTPUT_ROOT / f"s1_theseus_sharp_{RUN_TIMESTAMP}")
    blurred_out_dir = args.out_dir if args.out_dir is not None else (OUTPUT_ROOT / f"s1_theseus_blurred_{RUN_TIMESTAMP}")

    if args.mode in ("sharp", "both"):
        sharp_out = run_experiment("s1_theseus_sharp", SHARP_PARAMS, out_dir=sharp_out_dir)
        print(f"[ok] sharp   -> {sharp_out}")

    if args.mode in ("blurred", "both"):
        blurred_out = run_experiment("s1_theseus_blurred", BLURRED_PARAMS, out_dir=blurred_out_dir)
        print(f"[ok] blurred -> {blurred_out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
