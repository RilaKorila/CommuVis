"""Check the exported series against the Kotlin graph/community input contract."""

import json

from evaluation.communityfabric_atlas.export_pipeline_input import export_pipeline_input


def test_exported_years_have_matching_graph_and_community_nodes(tmp_path) -> None:
    metadata = export_pipeline_input(tmp_path)
    assert list(metadata["years"]) == [str(year) for year in range(2010, 2020)]
    assert metadata["source_csv_sha256"] == "574cefff327f1f67e450a48b2bc49419efd320c2ffdaf9f7de6902d4cc085111"

    for year in range(2010, 2020):
        graph_lines = (tmp_path / f"graph-{year}.txt").read_text().splitlines()
        community_lines = (tmp_path / f"communities-{year}.txt").read_text().splitlines()
        edges = [line.split("\t") for line in graph_lines]
        groups = [json.loads(line.split("\t", 1)[1]) for line in community_lines]
        graph_nodes = {node for edge in edges for node in edge}
        assigned_nodes = [node for group in groups for node in group]
        assert len(assigned_nodes) == len(set(assigned_nodes))
        assert set(assigned_nodes) == graph_nodes
        assert len(edges) == metadata["years"][str(year)]["edges"]
        assert len(groups) == metadata["years"][str(year)]["communities"]
    assert metadata["years"]["2014"] == {"nodes": 69, "edges": 180, "communities": 6}
