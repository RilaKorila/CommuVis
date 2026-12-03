"""Regression checks for the frozen Atlas country-selection experiment."""

from evaluation.communityfabric_atlas.select_countries import (
    classify_events,
    evaluate_trial,
    read_inputs,
    validate_ranking,
)


def test_frozen_input_and_selected_trial() -> None:
    validate_ranking()
    selection, rows = read_inputs()
    assert len(selection["seed"]) == 18
    assert len(set(selection["seed"]) | set(selection["partner_ranking"][:82])) == 100
    assert len(rows) == 3137
    assert len({(year, exporter, importer) for year, exporter, importer, _ in rows}) == len(rows)

    result = evaluate_trial(selection, rows, 100, 50_000_000)
    assert len(result["by_year"]) == 10
    assert all(60 <= snapshot["nodes"] <= 69 for snapshot in result["by_year"].values())
    assert all(3 <= snapshot["communities"] <= 6 for snapshot in result["by_year"].values())
    split = next(event for event in result["events"] if event["from"] == 2011)
    merge = next(event for event in result["events"] if event["from"] == 2012)
    assert any(detail["type"] == "split" and detail["source_sizes"] == [10]
               and sorted(detail["target_sizes"]) == [3, 5] for detail in split["details"])
    assert any(detail["type"] == "merge" and sorted(detail["source_sizes"]) == [3, 5]
               and detail["target_sizes"] == [9] for detail in merge["details"])


def test_complex_component_is_not_counted_as_split_and_merge() -> None:
    events = classify_events(
        [{"A", "B", "C", "D"}, {"E", "F", "G", "H"}],
        [{"A", "B", "E", "F"}, {"C", "D", "G", "H"}],
    )
    assert events["counts"] == {"complex": 1}
