"""Reproduce five Atlas cotton-trade country-selection trials from frozen edges."""

import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

import igraph as ig
import networkx as nx


DATA_DIRECTORY = Path(__file__).resolve().parent / "data"
TRIALS = ((100, 25_000_000), (100, 40_000_000), (100, 50_000_000),
          (100, 60_000_000), (75, 50_000_000))
YEARS = range(2010, 2020)


def read_inputs(data_directory: Path = DATA_DIRECTORY) -> tuple[dict, list[tuple[int, str, str, float]]]:
    """Read the frozen ranking and directed exports above the lowest trial threshold."""
    selection = json.loads((data_directory / "country_selection_ranking.json").read_text())
    with (data_directory / "country_selection_trade.csv").open(newline="") as input_file:
        rows = [
            (int(row["year"]), row["exporter"], row["importer"], float(row["export_value_usd"]))
            for row in csv.DictReader(input_file)
        ]
    return selection, rows


def validate_ranking(data_directory: Path = DATA_DIRECTORY) -> None:
    """Recompute the country ranking from the archived 18-country API response."""
    selection = json.loads((data_directory / "country_selection_ranking.json").read_text())
    response_path = data_directory / "country_selection_seed_api.json"
    response_bytes = response_path.read_bytes()
    assert hashlib.sha256(response_bytes).hexdigest() == selection["source_18country_api_sha256"]
    response = json.loads(response_bytes)
    mapping = json.loads((data_directory / "country_selection_atlas_mapping.json").read_text())
    iso_by_id = {
        country["countryId"]: country["iso3Code"]
        for country in mapping["data"]["locationCountry"] if country["iso3Code"]
    }
    expected_aliases = {f"c{selection['selected_ids'][country]}" for country in selection["seed"]}
    assert set(response["data"]) == expected_aliases
    scores = collections.defaultdict(float)
    for alias, records in response["data"].items():
        for record in records:
            assert record["countryId"] == f"country-{alias[1:]}"
            assert record["productId"] == "product-HS92-151"
            assert 2014 <= int(record["year"]) <= 2018
            partner = iso_by_id[record["partnerCountryId"]]
            scores[partner] += float(record["exportValue"] or 0) + float(record["importValue"] or 0)
    ranking = sorted(
        (country for country in scores if country not in selection["seed"]),
        key=lambda country: (-scores[country], country),
    )
    assert ranking == selection["partner_ranking"]
    assert {country: scores[country] for country in ranking} == selection["partner_score_usd_2014_2018"]
    assert {country: int(country_id.split("-")[-1]) for country_id, country in iso_by_id.items()
            if country in selection["selected"]} == selection["selected_ids"]


def classify_events(previous: list[set[str]], following: list[set[str]]) -> dict:
    """Classify accepted bipartite components with the repository's default policy."""
    accepted = []
    for source_index, source in enumerate(previous):
        for target_index, target in enumerate(following):
            overlap_count = len(source & target)
            if overlap_count >= 2 and (
                overlap_count / len(source) >= 0.1 or overlap_count / len(target) >= 0.1
            ):
                accepted.append((source_index, target_index, overlap_count))
    bipartite = nx.Graph()
    bipartite.add_nodes_from([("source", i) for i in range(len(previous))])
    bipartite.add_nodes_from([("target", i) for i in range(len(following))])
    bipartite.add_edges_from(
        (("source", source_index), ("target", target_index))
        for source_index, target_index, _ in accepted
    )
    counts = collections.Counter()
    details = []
    for component in nx.connected_components(bipartite):
        sources = {index for side, index in component if side == "source"}
        targets = {index for side, index in component if side == "target"}
        if len(sources) > 1 and len(targets) > 1:
            event_type = "complex"
        elif len(sources) > 1:
            event_type = "merge"
        elif len(targets) > 1:
            event_type = "split"
        elif bipartite.degree(next(iter(component))) == 0:
            event_type = "death" if sources else "birth"
        else:
            event_type = "continuation"
        counts[event_type] += 1
        if event_type in ("split", "merge", "complex"):
            details.append({
                "type": event_type,
                "source_sizes": [len(previous[index]) for index in sorted(sources)],
                "target_sizes": [len(following[index]) for index in sorted(targets)],
                "flow": sum(overlap for source_index, target_index, overlap in accepted
                            if source_index in sources and target_index in targets),
            })
    return {"counts": dict(counts), "accepted_edges": len(accepted), "details": details}


def evaluate_trial(selection: dict, rows: list[tuple[int, str, str, float]],
                   country_count: int, threshold_usd: int) -> dict:
    """Use unweighted undirected Edge Betweenness and its maximum-modularity cut."""
    countries = set(selection["seed"]) | set(selection["partner_ranking"][:country_count - 18])
    assert len(countries) == country_count
    by_year = {}
    for year in YEARS:
        retained = {(exporter, importer): value for row_year, exporter, importer, value in rows
                    if row_year == year and exporter in countries and importer in countries
                    and value > threshold_usd}
        edges = sorted({tuple(sorted(pair)) for pair in retained})
        graph = ig.Graph.TupleList(edges, directed=False)
        if graph.ecount() == 0:
            raise ValueError(f"empty graph in {year}: {country_count}, {threshold_usd}")
        clustering = graph.community_edge_betweenness(directed=False).as_clustering()
        communities = [set(graph.vs[indices]["name"]) for indices in clustering]
        nx_graph = nx.Graph()
        nx_graph.add_edges_from(edges)
        conductances = [nx.conductance(nx_graph, community) for community in communities
                        if len(community) < graph.vcount()]
        by_year[year] = {
            "nodes": graph.vcount(), "directed_edges": len(retained), "edges": graph.ecount(),
            "communities": len(communities),
            "sizes": sorted(map(len, communities), reverse=True),
            "modularity": round(clustering.modularity, 4),
            "mean_conductance": round(sum(conductances) / len(conductances), 4)
            if conductances else None,
            "groups": sorted((sorted(community) for community in communities),
                             key=lambda group: (-len(group), group)),
        }
    events = []
    for year in range(YEARS.start, YEARS.stop - 1):
        classification = classify_events(
            [set(group) for group in by_year[year]["groups"]],
            [set(group) for group in by_year[year + 1]["groups"]],
        )
        events.append({"from": year, "to": year + 1, **classification})
    return {"country_count": country_count, "threshold_usd": threshold_usd,
            "selected_countries": sorted(countries), "by_year": by_year, "events": events}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    validate_ranking()
    selection, rows = read_inputs()
    results = [evaluate_trial(selection, rows, country_count, threshold)
               for country_count, threshold in TRIALS]
    arguments.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
