import json
import math
import tempfile
import unittest
from pathlib import Path

from dashboard_pipeline.pipeline.canonical_transition_io import load_transition_bundle
from dashboard_pipeline.tests.helpers.graph_fixtures import copied_graph


class CanonicalBundleValidationTest(unittest.TestCase):
    def write_bundle(self, root: Path) -> tuple[Path, Path]:
        canonical_directory = root / "canonical"
        projection_directory = root / "projection"
        canonical_directory.mkdir()
        projection_directory.mkdir()
        graph = copied_graph()
        (canonical_directory / "community-transition-graph.json").write_text(json.dumps(graph), encoding="utf-8")
        for timestamp, community_id in ((0, "c0"), (1, "c1")):
            (projection_directory / f"graph-{timestamp}.json").write_text(json.dumps({
                "nodes": [
                    {"id": node_id, "x": 0, "y": 0, "metanodeId": community_id,
                     "communityId": community_id, "dynamicCommunityId": "dyn-0", "eventGroupIds": []}
                    for node_id in ("n1", "n2")
                ],
                "links": [],
            }), encoding="utf-8")
        return canonical_directory, projection_directory

    def test_valid_bundle_is_loaded(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            canonical_directory, projection_directory = self.write_bundle(directory)
            graph, projections = load_transition_bundle(canonical_directory, projection_directory, [0, 1])
            self.assertEqual(graph["timestamps"], [0, 1])
            self.assertEqual(set(projections), {0, 1})

    def test_projection_timestamp_set_and_node_contract_are_exact(self) -> None:
        mutations = [
            (lambda directory: (directory / "graph-1.json").unlink(), "graph timestamp集合"),
            (lambda directory: (directory / "graph-2.json").write_text('{"nodes":[],"links":[]}', encoding="utf-8"), "graph timestamp集合"),
            (lambda directory: self._mutate_node(directory, "dynamicCommunityId", "wrong"), r"graph-0.*dynamicCommunityId"),
            (lambda directory: self._mutate_node(directory, "eventGroupIds", None), r"graph-0.*eventGroupIds"),
            (lambda directory: self._duplicate_node(directory), r"graph-0.*duplicate node"),
        ]
        for mutate, message in mutations:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                canonical_directory, projection_directory = self.write_bundle(directory)
                mutate(projection_directory)
                with self.assertRaisesRegex(ValueError, message):
                    load_transition_bundle(canonical_directory, projection_directory, [0, 1])

    def test_projection_object_field_type_and_reference_matrix_is_rejected_with_file_and_json_path(self) -> None:
        def mutate_root_array(payload: object) -> object:
            return []

        def mutate_nodes_object(payload: dict) -> dict:
            payload["nodes"] = {}
            return payload

        def mutate_root_unknown(payload: dict) -> dict:
            payload["extra"] = True
            return payload

        def mutate_node_unknown(payload: dict) -> dict:
            payload["nodes"][0]["extra"] = True
            return payload

        def mutate_coordinate(payload: dict) -> dict:
            payload["nodes"][0]["x"] = math.inf
            return payload

        def mutate_metanode(payload: dict) -> dict:
            payload["nodes"][0]["metanodeId"] = "wrong"
            return payload

        def mutate_links_object(payload: dict) -> dict:
            payload["links"] = {}
            return payload

        def mutate_link_not_object(payload: dict) -> dict:
            payload["links"] = [1]
            return payload

        def mutate_link_unknown(payload: dict) -> dict:
            payload["links"] = [{"id": "e", "source": "n1", "target": "n2", "extra": 1}]
            return payload

        def mutate_link_blank_id(payload: dict) -> dict:
            payload["links"] = [{"id": " ", "source": "n1", "target": "n2"}]
            return payload

        def mutate_link_dangling(payload: dict) -> dict:
            payload["links"] = [{"id": "e", "source": "missing", "target": "n2"}]
            return payload

        cases = [
            (mutate_root_array, r"graph-0\.json: \$: object"),
            (mutate_nodes_object, r"graph-0\.json: \$\.nodes: array"),
            (mutate_root_unknown, r"graph-0\.json: \$: unknown field"),
            (mutate_node_unknown, r"graph-0\.json: \$\.nodes\[0\]: unknown field"),
            (mutate_coordinate, r"graph-0\.json: \$: JSONのInfinityは許可されません"),
            (mutate_metanode, r"graph-0\.json: \$\.nodes\[0\]\.metanodeId"),
            (mutate_links_object, r"graph-0\.json: \$\.links: array"),
            (mutate_link_not_object, r"graph-0\.json: \$\.links\[0\]: object"),
            (mutate_link_unknown, r"graph-0\.json: \$\.links\[0\]: unknown field"),
            (mutate_link_blank_id, r"graph-0\.json: \$\.links\[0\]\.id: nonblank"),
            (mutate_link_dangling, r"graph-0\.json: \$\.links\[0\]\.source: endpoint"),
        ]
        for mutation, message in cases:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                canonical_directory, projection_directory = self.write_bundle(directory)
                path = projection_directory / "graph-0.json"
                payload = json.loads(path.read_text(encoding="utf-8"))
                path.write_text(json.dumps(mutation(payload)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    load_transition_bundle(canonical_directory, projection_directory, [0, 1])

    def test_projection_filename_allowlist_overflow_duplicate_and_nested_duplicate_key_are_strict(self) -> None:
        cases = [
            ("graph-bad.json", "{}", r"graph-bad\.json: \$: malformed"),
            ("graph-9223372036854775808.json", "{}", r"graph-9223372036854775808\.json: \$: timestamp.*Long"),
        ]
        for filename, text, message in cases:
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                canonical_directory, projection_directory = self.write_bundle(directory)
                (projection_directory / filename).write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    load_transition_bundle(canonical_directory, projection_directory, [0, 1])

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            canonical_directory, projection_directory = self.write_bundle(directory)
            (projection_directory / "graph-+0.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"graph-\+0\.json: \$: malformed"):
                load_transition_bundle(canonical_directory, projection_directory, [0, 1])

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            canonical_directory, projection_directory = self.write_bundle(directory)
            (projection_directory / "graph-global-before.json").write_text("not projection JSON", encoding="utf-8")
            (projection_directory / "graph-global-after.json").write_text("not projection JSON", encoding="utf-8")
            load_transition_bundle(canonical_directory, projection_directory, [0, 1])

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            canonical_directory, projection_directory = self.write_bundle(directory)
            path = projection_directory / "graph-0.json"
            path.write_text(
                '{"nodes":[{"id":"n1","id":"n1","x":0,"y":0,"metanodeId":"c0",'
                '"communityId":"c0","dynamicCommunityId":"dyn-0","eventGroupIds":[]}],"links":[]}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, r"graph-0\.json: \$\.nodes\[0\]\.id: duplicate object key"):
                load_transition_bundle(canonical_directory, projection_directory, [0, 1])

    @staticmethod
    def _mutate_node(directory: Path, field: str, value: object) -> None:
        path = directory / "graph-0.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        if value is None:
            payload["nodes"][0].pop(field)
        else:
            payload["nodes"][0][field] = value
        path.write_text(json.dumps(payload), encoding="utf-8")

    @staticmethod
    def _duplicate_node(directory: Path) -> None:
        path = directory / "graph-0.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["nodes"].append(dict(payload["nodes"][0]))
        path.write_text(json.dumps(payload), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
