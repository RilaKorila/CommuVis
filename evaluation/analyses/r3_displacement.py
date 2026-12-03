"""Measure and report displacement in the registered DBLP A/B/C R3 experiment."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from functools import lru_cache
import json
import math
from pathlib import Path
from statistics import mean, median, quantiles

from evaluation.common.run_metadata import sha256_file

LAYOUTS = ("A", "B", "C")
METRICS = ("raw", "residual")
SCORE_COLUMNS = tuple(f"{layout}_{metric}" for layout in LAYOUTS for metric in METRICS)
CENTROID_COLUMNS = tuple(
    f"{layout}_{endpoint}_{axis}"
    for layout in LAYOUTS for endpoint in ("before", "after") for axis in ("x", "y")
)
WINDOW_KEY = ("dataset", "window_id")
TRIAL_KEY = (*WINDOW_KEY, "trial")
EVENT_KEY = (*TRIAL_KEY, "event")
PAIR_TOLERANCE = 1e-12
STUDY_COMMIT = "4fd81dd565a583752a92b912fa849a1197315cd8"
SOURCE_HASHES = {
    "planned-trials.csv": "430202f2ba5a0d351d73be110982d0a492abf5a56237093c4f74f317bdbac8d3",
    "dblp-main/run-configuration.json": "c9f7bacdf6b89641c41a3abfd740d781d5d5672b7eafbf8133d8c730d3e0e2c9",
    "dblp-main/event-trials.csv": "04b21b5c38d59c21d4af20b8e217059ab10e5d1183d76dfb57b6057e3063e388",
    "dblp-main/community-trials.csv": "2bb664247c043731ff5bed0c6f5558b1d19870670a54edc138309362ac477084",
    "dblp-main/window-trials.csv": "8b870431a24e76ca2811205efc52e6336d15e5baf68fd6e203f363e07b50cb7c",
    "dblp-main/window-summary.csv": "7f0d61abb513c320c3f5b80c821c781715cd26526dfff198293bbadff60fc75a",
    "event_trials.csv": "bd504fd593e2370460adad96f325e9387fd4cf2841854e9ffb4df5293d119767",
    "window_trials.csv": "6d596b8b195f7cfa5261cc9595ec5df52ac8964cc31923dca53d3dd994d89ed8",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


@lru_cache(maxsize=64)
def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def group_rows(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[field] for field in key)].append(row)
    return groups


def graph_geometry(graph, timestamp, catalog):
    """Return the membership, edge multiset and centroids in stored coordinates."""
    nodes, points = {}, defaultdict(list)
    for node in graph["nodes"]:
        local = node.get("communityId", node.get("community_id"))
        dynamic = catalog[timestamp, local]
        point = node["x"], node["y"]
        require(node["id"] not in nodes and all(map(math.isfinite, point)),
                f"Invalid node in timestamp {timestamp}: {node['id']}")
        nodes[node["id"]] = (local, dynamic)
        points[dynamic].append(point)
    edges = Counter(tuple(sorted((edge["source"], edge["target"])))
                    for edge in graph.get("links", graph.get("edges")))
    return nodes, edges, {dynamic: tuple(map(mean, zip(*members))) for dynamic, members in points.items()}


def trial_centroids(r3_root, abc_root, planned, configuration):
    dataset, window, trial = (planned[field] for field in TRIAL_KEY)
    mode = planned["mode"]
    trial_dir = f"trial-{int(trial):02}"
    source = r3_root / "dblp-main" / dataset / trial_dir
    c_root = source / "C"
    b_path = abc_root / "b-matched" / dataset / trial_dir / window / "b.json"
    b = read_json(b_path)
    verification = read_json(b_path.with_name("verification.json"))
    require((b["status"], b["condition"], b["dataset"], b["window"], b["mode"], b["commit"],
             b["fallback_seed"], b["layout"]["transition_weight"]) ==
            ("success", "B", dataset, window, "overview", STUDY_COMMIT, 42, 0.0),
            f"B record does not match the study: {b_path}")
    require(b["optimizer"]["iterations"] == configuration["C_iterations"]
            and b["optimizer"]["learning_rate"] == configuration["learning_rate"],
            f"B optimizer settings differ: {b_path}")
    require(verification["b_record_sha256"] == sha256_file(b_path)
            and verification["analysis_scope"] in ("global_only", "global_and_graph"),
            f"B/C verification record does not match: {b_path}")

    hashes = b["input_hashes"]
    for filename in ("community-transition-graph.json", "window-manifest.json"):
        require(hashes[filename] == sha256_file(c_root / filename), f"Changed {c_root / filename}")
    canonical = read_json(c_root / "community-transition-graph.json")
    manifest = read_json(c_root / "window-manifest.json")
    window_record = next(record for record in manifest["windows"] if record["windowId"] == window)
    c_dir = c_root / window_record["layoutPaths"][mode]
    c_initial = c_dir / "graph-global-before.json"
    c_final = c_dir / "graph-global-after.json"
    c_hashes = verification["normal_artifacts"]
    require(sha256_file(c_initial) == hashes["graph-global-before"]
            and sha256_file(c_final) == c_hashes["final_global_sha256"],
            f"Changed C global coordinates: {c_dir}")
    initial = {node["id"]: (node["x"], node["y"]) for node in read_json(c_initial)["nodes"]}
    b_initial = {node["dynamic_community_id"]: (node["initial_x"], node["initial_y"])
                 for node in b["layout"]["communities"]}
    require(initial == b_initial and set(initial) == {node["id"] for node in read_json(c_final)["nodes"]},
            f"B/C initial coordinates or Bone membership differ: {c_dir}")

    catalog = {(item["timestamp"], item["communityId"]): item["dynamicCommunityId"]
               for item in canonical["communities"]}
    canonical_events = {event["eventGroupId"]: event for event in canonical["events"]}
    b_frames = {frame["timestamp"]: frame for frame in b["layout"]["snapshots"]}
    events = json.loads(planned["event_records"])
    coordinates = {}
    for year in sorted({int(event[endpoint]) for event in events for endpoint in ("start", "end")}):
        a = read_json(source / "A" / f"a-{year}.json")
        c_frame = c_dir / f"graph-{year}.json"
        require((a["status"], a["condition"], a["dataset"], a["timestamp"], a["commit"]) ==
                ("success", "A", dataset, year, STUDY_COMMIT), f"Unexpected A record: {source}, {year}")
        for kind in ("graph", "communities"):
            require(a["input_hashes"][kind] == hashes[f"{kind}-{year}"]
                    == configuration["input_hashes"][dataset][f"{kind}-{year}.txt"],
                    f"Graph or CD inputs differ: {dataset}, {year}")
        require(sha256_file(c_frame) == c_hashes["graph_view_sha256"][str(year)], f"Changed {c_frame}")
        states = [graph_geometry(graph, year, catalog)
                  for graph in (a["layout"], b_frames[year], read_json(c_frame))]
        require(states[0][:2] == states[1][:2] == states[2][:2],
                f"A/B/C Graph View memberships or edges differ: {c_dir}, {year}")
        coordinates[year] = {layout: state[2] for layout, state in zip(LAYOUTS, states)}

    for event in events:
        event_id, kind, start, end = event["event"], event["type"], int(event["start"]), int(event["end"])
        canonical_event = canonical_events[event_id]
        require((kind, start, end) == (canonical_event["eventType"], canonical_event["sourceTimestamp"],
                                     canonical_event["targetTimestamp"])
                and event_id in window_record["containedEventGroupIds"],
                f"Event differs from canonical input: {event_id}")
        groups = [coordinates[year][layout] for layout in LAYOUTS for year in (start, end)]
        communities = sorted(set(initial).intersection(*groups))
        for community in communities:
            xy = (value for centroids in groups for value in centroids[community])
            yield dict(dataset=dataset, window_id=window, trial=trial, event=event_id,
                       type=kind, start=start, end=end, community=community,
                       verification_scope=verification["analysis_scope"],
                       **dict(zip(CENTROID_COLUMNS, xy, strict=True)))


def extract_centroids(r3_root, abc_root):
    for filename, digest in SOURCE_HASHES.items():
        root = abc_root if filename in ("event_trials.csv", "window_trials.csv") else r3_root
        require(sha256_file(root / filename) == digest, f"Unexpected source version: {root / filename}")
    configuration = read_json(r3_root / "dblp-main" / "run-configuration.json")
    plan = read_csv(r3_root / "planned-trials.csv")
    return [row for planned in plan if planned["analysis_role"] == "main"
            for row in trial_centroids(r3_root, abc_root, planned, configuration)]


def community_displacements(vectors):
    """Compute the raw length and the residual length per displacement vector."""
    shift = tuple(map(mean, zip(*vectors)))
    return [(math.hypot(*vector), math.dist(vector, shift)) for vector in vectors]


def event_scores(centroids, original_communities=None):
    events = []
    for key, rows in group_rows(centroids, EVENT_KEY).items():
        ids = {row["community"] for row in rows}
        require(len(rows) == len(ids) and len(ids) >= 2, f"Invalid Bone cohort: {key}")
        metadata = ("type", "start", "end", "verification_scope")
        require(len({tuple(row[field] for field in metadata) for row in rows}) == 1,
                f"Inconsistent event metadata: {key}")
        record = {field: rows[0][field] for field in (*EVENT_KEY, *metadata)}
        record["communities"] = len(rows)
        for layout in LAYOUTS:
            vectors = [tuple(float(row[f"{layout}_after_{axis}"]) - float(row[f"{layout}_before_{axis}"])
                             for axis in ("x", "y")) for row in rows]
            require(all(math.isfinite(value) for vector in vectors for value in vector),
                    f"Nonfinite displacement: {key}, {layout}")
            distances = community_displacements(vectors)
            for metric, values in zip(METRICS, zip(*distances)):
                record[f"{layout}_{metric}"] = mean(values)
                if original_communities is not None and layout in ("A", "C"):
                    field = layout if metric == "raw" else f"{layout}_residual"
                    for row, value in zip(rows, values, strict=True):
                        original = original_communities[(*key, row["community"])]
                        require(math.isclose(value, float(original[field]), rel_tol=0, abs_tol=PAIR_TOLERANCE),
                                f"R3 community displacement differs: {key}, {row['community']}, {field}")
        events.append(record)
    return events


def original_communities(centroids, r3_root):
    keys = {tuple(row[field] for field in (*EVENT_KEY, "community")) for row in centroids}
    original_rows = read_csv(r3_root / "dblp-main" / "community-trials.csv")
    original = {tuple(row[field] for field in (*EVENT_KEY, "community")): row for row in original_rows}
    require(keys == original.keys(), "Continuing Bone community IDs differ from R3")
    return original


def verify_event_scores(events, r3_root, abc_root):
    for path, layouts, count_column in (
        (r3_root / "dblp-main" / "event-trials.csv", ("A", "C"), "bone_continuing_count"),
        (abc_root / "event_trials.csv", LAYOUTS, "communities"),
    ):
        previous = {tuple(row[field] for field in EVENT_KEY): row for row in read_csv(path)}
        require(len(previous) == len(events), f"Event coverage differs from {path}")
        for row in events:
            key = tuple(row[field] for field in EVENT_KEY)
            baseline = previous[key]
            require(all(str(row[field]) == baseline[field] for field in ("start", "end", "type"))
                    and row["communities"] == int(baseline[count_column]), f"Event definition changed: {key}")
            verify_scores(row, baseline, layouts, "", f"{path}: {key}")


def verify_scores(row, baseline, layouts, suffix, label):
    for layout in layouts:
        for metric in METRICS:
            field = f"{layout}_{metric}"
            require(math.isclose(row[field], float(baseline[field + suffix]), rel_tol=0, abs_tol=PAIR_TOLERANCE),
                    f"Displacement differs from {label}, {field}")


def verify_aggregates(trials, windows, r3_root, abc_root):
    for path, rows, key_fields, layouts, suffix in (
        (r3_root / "dblp-main/window-trials.csv", trials, TRIAL_KEY, ("A", "C"), ""),
        (r3_root / "dblp-main/window-summary.csv", windows, WINDOW_KEY, ("A", "C"), "_mean"),
        (abc_root / "window_trials.csv", trials, TRIAL_KEY, LAYOUTS, ""),
    ):
        previous = {tuple(row[field] for field in key_fields): row for row in read_csv(path)}
        require(len(previous) == len(rows), f"Coverage differs from {path}")
        for row in rows:
            key = tuple(row[field] for field in key_fields)
            verify_scores(row, previous[key], layouts, suffix, f"{path}: {key}")


def average_scores(rows):
    return {field: mean(row[field] for row in rows) for field in SCORE_COLUMNS}


def aggregate(events):
    trial_groups = group_rows(events, TRIAL_KEY)
    trials = [{**dict(zip(TRIAL_KEY, key)), "events": len(rows),
               "verification_scope": rows[0]["verification_scope"], **average_scores(rows)}
              for key, rows in trial_groups.items()]
    windows = []
    for key, trial_rows in group_rows(trials, WINDOW_KEY).items():
        event_sets = [{row["event"] for row in trial_groups[(*key, trial["trial"])]}
                      for trial in trial_rows]
        require({int(trial["trial"]) for trial in trial_rows} == set(range(1, 11))
                and all(event_set == event_sets[0] for event_set in event_sets),
                f"Incomplete trial or event coverage: {key}")
        windows.append({**dict(zip(WINDOW_KEY, key)), "events": len(event_sets[0]),
                        "initializations": len(trial_rows), **average_scores(trial_rows)})
    require((len(windows), len(trials), len(events), len({row["event"] for row in events})) ==
            (19, 190, 290, 29), "Expected 19 windows, 190 window-initializations and 29 events")
    return trials, windows


def distribution(values):
    q1, middle, q3 = quantiles(values, n=4, method="inclusive")
    return dict(mean=mean(values), median=middle, q1=q1, q3=q3, iqr=q3-q1,
                minimum=min(values), maximum=max(values))


def comparisons(rows, level):
    for metric in METRICS:
        for first, second in (("B", "A"), ("C", "A"), ("C", "B")):
            differences = [row[f"{first}_{metric}"] - row[f"{second}_{metric}"] for row in rows]
            yield dict(
                level=level, metric=metric, comparison=f"{first}_vs_{second}", n=len(rows),
                lower=sum(delta < 0 for delta in differences),
                equal=sum(delta == 0 for delta in differences),
                higher=sum(delta > 0 for delta in differences),
                lower_beyond_tolerance=sum(delta < -PAIR_TOLERANCE for delta in differences),
                within_tolerance=sum(abs(delta) <= PAIR_TOLERANCE for delta in differences),
                higher_beyond_tolerance=sum(delta > PAIR_TOLERANCE for delta in differences),
                max_absolute_difference=max(map(abs, differences)),
            )


def plot_windows(windows, path):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    colors = {"hai-jin": "#007A78", "jiawei-han": "#335FA6", "wen-gao": "#B74B26"}
    labels = {"hai-jin": "Hai Jin", "jiawei-han": "Jiawei Han", "wen-gao": "Wen Gao"}
    figure, axes = plt.subplots(1, 2, figsize=(9, 3.75), sharey=True)
    for axis, metric, title in zip(axes, METRICS, ("Euclidean", "Translation-adjusted"), strict=True):
        axis.set_yscale("symlog", linthresh=0.001)
        axis.set_ylim(-0.00018, max(row["A_raw"] for row in windows) * 1.8)
        axis.boxplot([[row[f"{layout}_{metric}"] for row in windows] for layout in LAYOUTS],
                     widths=0.40, showfliers=False, patch_artist=True,
                     boxprops={"facecolor": "#EBEFF4", "edgecolor": "#495665"},
                     medianprops={"color": "#222E3C", "linewidth": 1.6})
        for index, layout in enumerate(LAYOUTS, 1):
            for point, row in enumerate(windows):
                dataset = row["dataset"]
                offset = ((point * 7) % len(windows) / (len(windows) - 1) - 0.5) * 0.50
                axis.scatter(index + offset, row[f"{layout}_{metric}"], s=18,
                             color=colors[dataset], edgecolor="white", linewidth=0.35, zorder=3)
        axis.set(xticks=[1, 2, 3], xticklabels=["Layout A", "Layout B", "Layout C"], title=title)
        axis.set_yticks([0, .001, .01, .1, 1, 10, 100], ["0", "0.001", "0.01", "0.1", "1", "10", "100"])
        axis.grid(axis="y", color="#DDE3EA", linewidth=0.7)
        axis.set_axisbelow(True)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Mean displacement (layout units)")
    for dataset, label in labels.items():
        axes[1].scatter([], [], color=colors[dataset], label=label)
    axes[1].legend(loc="upper right", frameon=False, fontsize=9)
    figure.subplots_adjust(left=0.13, right=0.98, top=0.88, bottom=0.23, wspace=0.12)
    figure.text(0.13, 0.06, "Each dot is one window averaged over 10 initializations. "
                "Axis is linear through 0.001 and logarithmic above.", color="#495665", fontsize=9)
    figure.savefig(path, dpi=180)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--r3-root", type=Path, help="Original 2026-11-24 R3 archive")
    sources.add_argument("--centroids", type=Path, help="CSV of verified Graph View centroids")
    parser.add_argument("--abc-root", type=Path, help="Matched B archive from 2026-11-25")
    parser.add_argument("--output-dir", required=True, type=Path, help="New output directory")
    args = parser.parse_args()
    if bool(args.r3_root) != bool(args.abc_root):
        parser.error("--r3-root and --abc-root must be supplied together")
    if args.output_dir.exists():
        parser.error(f"output directory already exists: {args.output_dir}")

    centroids = (extract_centroids(args.r3_root, args.abc_root) if args.r3_root
                 else read_csv(args.centroids))
    require(len(centroids) == 1410, "Expected 1410 measured community observations")
    original = original_communities(centroids, args.r3_root) if args.r3_root else None
    events = event_scores(centroids, original_communities=original)
    trials, windows = aggregate(events)
    if args.r3_root:
        verify_event_scores(events, args.r3_root, args.abc_root)
        verify_aggregates(trials, windows, args.r3_root, args.abc_root)
    summary = [dict(layout=layout, metric=metric, windows=len(windows),
                    **distribution([row[f"{layout}_{metric}"] for row in windows]))
               for metric in METRICS for layout in LAYOUTS]
    effects = [dict(layout=layout, windows=len(windows),
                    **distribution([row[f"{layout}_residual"] - row[f"{layout}_raw"] for row in windows]))
               for layout in LAYOUTS]
    pairs = [*comparisons(windows, "window"), *comparisons(trials, "window_initialization")]
    args.output_dir.mkdir(parents=True, exist_ok=False)
    for filename, rows in (
        ("community-centroids.csv", centroids), ("event-scores.csv", events),
        ("window-initialization-scores.csv", trials), ("window-scores.csv", windows),
        ("window-distribution.csv", summary), ("pairwise-counts.csv", pairs),
        ("translation-effect.csv", effects),
    ):
        write_csv(args.output_dir / filename, rows)
    plot_windows(windows, args.output_dir / "displacement-boxplot.png")


if __name__ == "__main__":
    main()
