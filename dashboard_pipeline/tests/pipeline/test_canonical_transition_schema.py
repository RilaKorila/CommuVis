import json
import math
import unittest
from copy import deepcopy
from pathlib import Path

from dashboard_pipeline.pipeline.canonical_transition_io import (
    _validate_event_cardinality,
    load_transition_graph,
    validate_transition_graph,
)
from dashboard_pipeline.tests.helpers.graph_fixtures import (
    copied_graph,
    filtered_birth_death_graph,
    split_graph,
)


class CanonicalSchemaTest(unittest.TestCase):
    def assert_rejected(self, payload: dict, message: str) -> None:
        with self.assertRaisesRegex(ValueError, message):
            validate_transition_graph(payload)

    def test_valid_fixture_is_accepted(self) -> None:
        validate_transition_graph(copied_graph())

    def test_schema_file_enforces_metadata_and_policy(self) -> None:
        payload = copied_graph()
        del payload["metadata"]
        self.assert_rejected(payload, "metadata")

        for field in ("eventClassificationBasis", "birthDeathSemantics"):
            with self.subTest(field=field):
                payload = copied_graph()
                del payload["metadata"][field]
                self.assert_rejected(payload, field)

        payload = copied_graph()
        del payload["metadata"]["transitionEdgePolicy"]
        self.assert_rejected(payload, "transitionEdgePolicy")

    def test_malformed_community_fixtures_are_rejected(self) -> None:
        mutations = {
            "duplicate nodeIds": lambda graph: graph["communities"][0].update(nodeIds=["n1", "n1"]),
            "unknown timestamp": lambda graph: graph["communities"][0].update(timestamp=9),
            "dynamicCommunityId": lambda graph: graph["communities"][0].update(dynamicCommunityId=""),
        }
        for message, mutate in mutations.items():
            with self.subTest(message=message):
                payload = copied_graph()
                mutate(payload)
                self.assert_rejected(payload, message)

    def test_malformed_transition_fixtures_are_rejected(self) -> None:
        mutations = {
            "存在しないcommunity": lambda graph: graph["transitions"][0].update(targetCommunityId="missing"),
            "負": lambda graph: graph["transitions"][0].update(overlapCount=-1),
            "有限": lambda graph: graph["transitions"][0].update(jaccard=math.nan),
            "0以上1以下": lambda graph: graph["transitions"][0].update(sourceInclusion=1.1),
            "積集合": lambda graph: graph["transitions"][0].update(nodeIds=["n1"], overlapCount=1, sourceInclusion=.5, targetInclusion=.5, jaccard=1 / 3),
        }
        for message, mutate in mutations.items():
            with self.subTest(message=message):
                payload = copied_graph()
                mutate(payload)
                self.assert_rejected(payload, message)

    def test_malformed_event_fixtures_are_rejected(self) -> None:
        mutations = {
            "未知eventType": lambda event: event.update(eventType="explode"),
            "cardinality": lambda event: event.update(targetCommunityIds=["c1"]),
            "存在しないcommunity": lambda event: event.update(targetCommunityIds=["c1", "missing"]),
            "flowCount": lambda event: event.update(flowCount=99),
            "存在しないtransition": lambda event: event.update(transitionIds=["missing-1", "missing-2"]),
        }
        for message, mutate in mutations.items():
            with self.subTest(message=message):
                payload = split_graph()
                event = payload["events"][0]
                mutate(event)
                self.assert_rejected(payload, message)

    def test_complex_requires_at_least_two_sources_and_two_targets(self) -> None:
        payload = split_graph()
        payload["events"][0]["eventType"] = "complex"
        self.assert_rejected(payload, "sourceCommunityIds")
        with self.assertRaisesRegex(ValueError, "cardinality"):
            _validate_event_cardinality(payload["events"][0])

    def test_shared_complex_fixture_enforces_non_empty_transitions_and_positive_flow(self) -> None:
        fixture_path = (
            Path(__file__).resolve().parents[3]
            / "spec"
            / "fixtures"
            / "complex-event-contract.json"
        )
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        validate_transition_graph(payload)

        for field, value in (("transitionIds", []), ("flowCount", 0)):
            with self.subTest(field=field):
                invalid = json.loads(fixture_path.read_text(encoding="utf-8"))
                invalid["events"][0][field] = value
                self.assert_rejected(invalid, field)

    def test_metadata_policy_is_reapplied_to_every_serialized_transition(self) -> None:
        fixture_path = (
            Path(__file__).resolve().parents[3]
            / "spec"
            / "fixtures"
            / "complex-event-contract.json"
        )
        for field, value in (
            ("minOverlapCount", 2),
            ("minDirectionalInclusion", 0.6),
            ("minJaccard", 0.4),
        ):
            with self.subTest(field=field):
                payload = json.loads(fixture_path.read_text(encoding="utf-8"))
                payload["metadata"]["transitionEdgePolicy"][field] = value
                if field == "minJaccard":
                    payload["metadata"]["transitionEdgePolicy"]["jaccardMode"] = "filter"
                self.assert_rejected(payload, "transitionEdgePolicy")

    def test_missing_component_event_is_rejected(self) -> None:
        payload = split_graph()
        payload["events"] = []
        for transition in payload["transitions"]:
            transition["eventGroupIds"] = []
        self.assert_rejected(payload, "event")

    def test_birth_or_death_on_endpoint_with_accepted_edge_is_rejected(self) -> None:
        payload = copied_graph()
        payload["events"] = [{
            "eventGroupId": "fake-death", "eventType": "death", "sourceTimestamp": 0,
            "targetTimestamp": 1, "sourceCommunityIds": ["c0"], "targetCommunityIds": [],
            "transitionIds": [], "flowCount": 0,
        }]
        self.assert_rejected(payload, "death")

    def test_required_birth_and_death_cannot_be_omitted(self) -> None:
        payload = filtered_birth_death_graph()
        payload["events"] = []
        self.assert_rejected(payload, "event")

    def test_component_edge_set_and_exactly_one_event_are_enforced(self) -> None:
        fixture_path = (
            Path(__file__).resolve().parents[3]
            / "spec"
            / "fixtures"
            / "complex-event-contract.json"
        )
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        removed_transition_id = payload["events"][0]["transitionIds"].pop()
        payload["events"][0]["flowCount"] = 3
        next(transition for transition in payload["transitions"] if transition["transitionId"] == removed_transition_id)["eventGroupIds"] = []
        self.assert_rejected(payload, "component edge")

        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        duplicate = dict(payload["events"][0])
        duplicate["eventGroupId"] = "event-complex-duplicate"
        duplicate["sourceCommunityIds"] = list(duplicate["sourceCommunityIds"])
        duplicate["targetCommunityIds"] = list(duplicate["targetCommunityIds"])
        duplicate["transitionIds"] = list(duplicate["transitionIds"])
        payload["events"].append(duplicate)
        for transition in payload["transitions"]:
            transition["eventGroupIds"].append("event-complex-duplicate")
        self.assert_rejected(payload, "ちょうど1件")

    def test_policy_ranges_are_rejected(self) -> None:
        mutations = {
            "minOverlapCount": -1,
            "minDirectionalInclusion": 1.1,
            "minJaccard": -0.1,
        }
        for field, value in mutations.items():
            with self.subTest(field=field):
                payload = copied_graph()
                payload["metadata"]["transitionEdgePolicy"][field] = value
                self.assert_rejected(payload, field)

        payload = copied_graph()
        payload["metadata"]["transitionEdgePolicy"]["jaccardMode"] = "filter"
        self.assert_rejected(payload, "jaccardMode")

        payload = copied_graph()
        payload["transitions"] = []
        payload["events"] = filtered_birth_death_graph()["events"]
        payload["communities"] = filtered_birth_death_graph()["communities"]
        payload["metadata"]["transitionEdgePolicy"]["minDirectionalInclusion"] = math.nan
        self.assert_rejected(payload, r"\$\.metadata\.transitionEdgePolicy\.minDirectionalInclusion.*有限")

    def test_node_cannot_belong_to_multiple_communities_at_one_timestamp(self) -> None:
        payload = copied_graph()
        payload["communities"].append(
            {"timestamp": 0, "communityId": "other", "dynamicCommunityId": "other-id", "nodeIds": ["n1"], "size": 1}
        )
        self.assert_rejected(payload, "multiple communities")

    def test_dynamic_identity_replay_rejects_collision_wrong_inheritance_and_reuse(self) -> None:
        payload = split_graph()
        payload["communities"][2]["dynamicCommunityId"] = "dyn-0"
        self.assert_rejected(payload, r"\$\.communities\[2\].*同一timestamp")

        payload = copied_graph()
        payload["communities"][1]["dynamicCommunityId"] = "fresh"
        self.assert_rejected(payload, r"\$\.communities\[1\].*継承")

        payload = filtered_birth_death_graph()
        payload["communities"][1]["dynamicCommunityId"] = "dyn-old"
        self.assert_rejected(payload, r"\$\.communities\[1\].*過去ID再利用")

    def test_duplicate_transition_endpoint_with_different_id_is_rejected(self) -> None:
        payload = copied_graph()
        duplicate = deepcopy(payload["transitions"][0])
        duplicate["transitionId"] = "different-id"
        payload["transitions"].append(duplicate)
        self.assert_rejected(payload, r"\$\.transitions\[1\].*endpoint tuple")

    def test_strict_file_parser_rejects_nonfinite_duplicate_key_and_empty_timestamps(self) -> None:
        import tempfile
        cases = {
            "NaN": '{"timestamps": [NaN]}',
            "duplicate": '{"timestamps":[0],"timestamps":[0]}',
        }
        for expected, text in cases.items():
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as directory:
                Path(directory, "community-transition-graph.json").write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, expected):
                    load_transition_graph(Path(directory))
        payload = copied_graph()
        payload["timestamps"] = []
        self.assert_rejected(payload, r"\$\.timestamps.*non-empty")

    def test_semantic_failures_loaded_from_file_include_file_json_path_and_exact_reason(self) -> None:
        import tempfile

        cases = [
            (
                copied_graph,
                lambda graph: graph["metadata"]["transitionEdgePolicy"].update(jaccardMode="filter"),
                "$.metadata.transitionEdgePolicy.jaccardMode",
                "minJaccardと一致しません",
            ),
            (
                copied_graph,
                lambda graph: graph["communities"][0].update(timestamp=9),
                "$.communities[0].timestamp",
                "unknown timestamp",
            ),
            (
                copied_graph,
                lambda graph: graph["transitions"][0].update(targetCommunityId="missing"),
                "$.transitions[0].targetCommunityId",
                "存在しないcommunity",
            ),
            (
                split_graph,
                lambda graph: graph["events"][0].update(eventType="explode"),
                "$.events[0].eventType",
                "未知eventType",
            ),
        ]
        for factory, mutate, json_path, reason in cases:
            with self.subTest(json_path=json_path), tempfile.TemporaryDirectory() as directory:
                payload = factory()
                mutate(payload)
                file_path = Path(directory, "community-transition-graph.json")
                file_path.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(ValueError) as caught:
                    load_transition_graph(Path(directory))
                message = str(caught.exception)
                self.assertIn(str(file_path), message)
                self.assertIn(json_path, message)
                self.assertIn(reason, message)

    def test_integer_fields_reject_bool_and_integral_float_and_metrics_require_exact_parity(self) -> None:
        integer_mutations = [
            (lambda graph, value: graph["timestamps"].__setitem__(0, value), r"\$\.timestamps\[0\]"),
            (lambda graph, value: graph["communities"][0].update(timestamp=value), r"\$\.communities\[0\]\.timestamp"),
            (lambda graph, value: graph["communities"][0].update(size=value), r"\$\.communities\[0\]\.size"),
            (lambda graph, value: graph["transitions"][0].update(overlapCount=value), r"\$\.transitions\[0\]\.overlapCount"),
        ]
        for mutate, path in integer_mutations:
            for value in (True, 0.0):
                with self.subTest(path=path, value=value):
                    payload = copied_graph()
                    mutate(payload, value)
                    self.assert_rejected(payload, path + r".*JSON integer")

        payload = split_graph()
        payload["events"][0]["flowCount"] = True
        self.assert_rejected(payload, r"\$\.events\[0\]\.flowCount.*JSON integer")

        payload = split_graph()
        payload["transitions"][0]["jaccard"] += 1e-13
        self.assert_rejected(payload, r"\$\.transitions\[0\]\.jaccard.*完全一致")

    def test_jvm_integer_ranges_unknown_metadata_and_whitespace_ids_are_rejected_with_path(self) -> None:
        mutations = [
            (lambda graph: graph["timestamps"].__setitem__(0, 2**63), r"\$\.timestamps\[0\].*Long"),
            (lambda graph: graph["communities"][0].update(size=2**31), r"\$\.communities\[0\]\.size.*Int"),
            (lambda graph: graph["communities"][0].update(communityId="   "), r"\$\.communities\[0\]\.communityId.*nonblank"),
            (lambda graph: graph["metadata"].update(unknown=True), r"\$\.metadata.*Additional properties"),
        ]
        for mutate, message in mutations:
            with self.subTest(message=message):
                payload = copied_graph()
                mutate(payload)
                self.assert_rejected(payload, message)


if __name__ == "__main__":
    unittest.main()
