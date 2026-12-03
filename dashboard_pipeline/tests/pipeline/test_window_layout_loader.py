import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from dashboard_pipeline.pipeline.canonical_transition_io import (
    load_transition_bundle,
    load_window_manifest,
)
from dashboard_pipeline.tests.helpers.graph_fixtures import copied_graph, split_graph


CONTRACT_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[3]
    / "visualizeDynamicGraph/src/test/resources/contracts/window-layout-bundle"
)


class WindowLayoutLoaderTest(unittest.TestCase):
    def test_common_loader_requires_canonical_and_projection_directories_separately(self) -> None:
        with self.assertRaises(TypeError):
            load_transition_bundle(CONTRACT_FIXTURE_ROOT)  # type: ignore[call-arg]

    def test_kotlin_phase_one_artifact_contract_fixture_loads_with_split_directories(self) -> None:
        manifest = load_window_manifest(CONTRACT_FIXTURE_ROOT)
        self.assertEqual(manifest["boneModes"], ["overview"])
        entry = manifest["windows"][0]
        projection_directory = CONTRACT_FIXTURE_ROOT / entry["layoutPaths"]["overview"]

        canonical_graph, projections = load_transition_bundle(
            CONTRACT_FIXTURE_ROOT,
            projection_directory,
            entry["timestamps"],
        )

        self.assertEqual(canonical_graph["timestamps"], [0])
        self.assertEqual(list(projections), [0])
        self.assertEqual(projections[0]["nodes"][0]["dynamicCommunityId"], "dyn-0")

    def test_window_projection_is_validated_against_full_canonical_without_flat_directory_assumption(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            canonical_directory = root / "canonical"
            projection_directory = root / "windows/window-index-0__range-0-1/overview"
            canonical_directory.mkdir(parents=True)
            projection_directory.mkdir(parents=True)
            graph = split_graph()
            self._write_canonical_graph(canonical_directory, graph)
            self._write_projections(projection_directory, graph, [0, 1])

            canonical_graph, projections = load_transition_bundle(
                canonical_directory,
                projection_directory,
                [0, 1],
            )

            self.assertEqual(canonical_graph["events"][0]["eventGroupId"], "event:0:c0:split")
            self.assertEqual(set(projections), {0, 1})
            self.assertFalse((canonical_directory / "graph-0.json").exists())

            projection_path = projection_directory / "graph-0.json"
            projection = json.loads(projection_path.read_text(encoding="utf-8"))
            projection["nodes"][0]["eventGroupIds"] = []
            projection_path.write_text(json.dumps(projection), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"graph-0\.json: .*eventGroupIds: canonical event参照"):
                load_transition_bundle(canonical_directory, projection_directory, [0, 1])

    def test_projection_rejects_duplicate_link_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            canonical_directory = root / "canonical"
            projection_directory = root / "projection"
            canonical_directory.mkdir()
            projection_directory.mkdir()
            graph = copied_graph()
            self._write_canonical_graph(canonical_directory, graph)
            self._write_projections(projection_directory, graph, [0])
            projection_path = projection_directory / "graph-0.json"
            projection = json.loads(projection_path.read_text(encoding="utf-8"))
            projection["links"] = [
                {"id": "edge-0", "source": "n1", "target": "n2"},
                {"id": "edge-0", "source": "n2", "target": "n1"},
            ]
            projection_path.write_text(json.dumps(projection), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, r"graph-0\.json: .*duplicate link ID"):
                load_transition_bundle(canonical_directory, projection_directory, [0])

    def test_projection_timestamp_set_is_exactly_the_manifest_entry_timestamps(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            canonical_directory = root / "canonical"
            projection_directory = root / "projection"
            canonical_directory.mkdir()
            projection_directory.mkdir()
            graph = copied_graph()
            self._write_canonical_graph(canonical_directory, graph)
            self._write_projections(projection_directory, graph, [0, 1])

            with self.assertRaisesRegex(ValueError, r"graph timestamp集合がexpected timestampsと一致"):
                load_transition_bundle(canonical_directory, projection_directory, [0])
            with self.assertRaisesRegex(ValueError, r"absent from canonical graph"):
                load_transition_bundle(canonical_directory, projection_directory, [0, 2])
            with self.assertRaisesRegex(ValueError, r"expected_timestamps must not be empty"):
                load_transition_bundle(canonical_directory, projection_directory, [])

    def test_manifest_rejects_unknown_missing_duplicate_and_unsafe_contract_values(self) -> None:
        mutations = [
            (
                "unknown root field",
                lambda manifest: manifest.update(extra=True),
                r"\$: unknown field",
            ),
            (
                "missing entry field",
                lambda manifest: manifest["windows"][0].pop("timestamps"),
                r"windows\[0\]: required field",
            ),
            (
                "duplicate bone mode",
                lambda manifest: manifest.update(boneModes=["overview", "overview"]),
                r"boneModes: duplicate mode",
            ),
            (
                "mode key mismatch",
                lambda manifest: manifest["windows"][0].update(layoutPaths={}),
                r"layoutPaths: mode keyがboneModesと一致",
            ),
            (
                "unsafe path traversal",
                lambda manifest: manifest["windows"][0]["layoutPaths"].update(overview="../overview"),
                r"unsafe relative path segment",
            ),
            (
                "safe but wrong canonical path",
                lambda manifest: manifest["windows"][0]["layoutPaths"].update(overview="windows/other/overview"),
                r"canonical artifact path",
            ),
            (
                "duplicate contained event IDs",
                lambda manifest: manifest["windows"][0].update(containedEventGroupIds=["event-1", "event-1"]),
                r"containedEventGroupIds: unique and sorted",
            ),
        ]
        for name, mutate, message in mutations:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                manifest = self._valid_manifest()
                mutate(manifest)
                self._write_manifest(directory, manifest)
                with self.assertRaisesRegex(ValueError, message):
                    load_window_manifest(directory)

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self._write_canonical_graph(directory, copied_graph())
            (directory / "window-manifest.json").write_text(
                '{"boneModes":["overview"],"boneModes":["overview"],"windows":[]}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, r"\$\.boneModes: duplicate object key"):
                load_window_manifest(directory)

    def test_manifest_rejects_duplicate_window_id_and_non_deterministic_mode_key_order(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest = self._valid_manifest()
            duplicate = deepcopy(manifest["windows"][0])
            duplicate["startIndex"] = 1
            manifest["windows"].append(duplicate)
            self._write_manifest(directory, manifest)
            with self.assertRaisesRegex(ValueError, r"duplicate window ID"):
                load_window_manifest(directory)

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest = self._valid_manifest()
            manifest["boneModes"] = ["overview", "long-lived"]
            manifest["windows"][0]["layoutPaths"] = {
                "long-lived": "windows/window-index-0__range-0-0/long-lived",
                "overview": "windows/window-index-0__range-0-0/overview",
            }
            self._write_manifest(directory, manifest)
            with self.assertRaisesRegex(ValueError, r"mode keyはboneModesと同じ決定順"):
                load_window_manifest(directory)

    def test_manifest_event_ids_exactly_match_canonical_events_contained_by_window(self) -> None:
        mutations = [
            ("unknown event", [0, 1], ["does-not-exist"]),
            ("missing event", [0, 1], []),
            ("event crosses window boundary", [0], ["event:0:c0:split"]),
        ]
        for name, timestamps, contained_event_group_ids in mutations:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                self._write_canonical_graph(directory, split_graph())
                manifest = self._valid_manifest()
                manifest["windows"][0]["timestamps"] = timestamps
                manifest["windows"][0]["containedEventGroupIds"] = contained_event_group_ids
                self._write_manifest(directory, manifest)

                with self.assertRaisesRegex(ValueError, r"canonical graphのwindow内event集合と一致"):
                    load_window_manifest(directory)

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self._write_canonical_graph(directory, split_graph())
            manifest = self._valid_manifest()
            manifest["windows"][0]["timestamps"] = [0, 1]
            manifest["windows"][0]["containedEventGroupIds"] = ["event:0:c0:split"]
            self._write_manifest(directory, manifest)

            self.assertEqual(
                load_window_manifest(directory)["windows"][0]["containedEventGroupIds"],
                ["event:0:c0:split"],
            )

    @staticmethod
    def _valid_manifest() -> dict:
        return {
            "boneModes": ["overview"],
            "windows": [
                {
                    "windowId": "window-index-0__range-0-0",
                    "startIndex": 0,
                    "timestamps": [0],
                    "containedEventGroupIds": [],
                    "layoutPaths": {
                        "overview": "windows/window-index-0__range-0-0/overview",
                    },
                }
            ],
        }

    @staticmethod
    def _write_manifest(directory: Path, manifest: dict) -> None:
        canonical_path = directory / "community-transition-graph.json"
        if not canonical_path.exists():
            canonical_path.write_text(json.dumps(copied_graph()), encoding="utf-8")
        (directory / "window-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    @staticmethod
    def _write_canonical_graph(directory: Path, graph: dict) -> None:
        (directory / "community-transition-graph.json").write_text(json.dumps(graph), encoding="utf-8")

    @staticmethod
    def _write_projections(directory: Path, graph: dict, timestamps: list[int]) -> None:
        event_ids_by_community: dict[tuple[int, str], list[str]] = {}
        for event in graph["events"]:
            for community_id in event["sourceCommunityIds"]:
                event_ids_by_community.setdefault((event["sourceTimestamp"], community_id), []).append(event["eventGroupId"])
            for community_id in event["targetCommunityIds"]:
                event_ids_by_community.setdefault((event["targetTimestamp"], community_id), []).append(event["eventGroupId"])
        for timestamp in timestamps:
            nodes = []
            for community in graph["communities"]:
                if community["timestamp"] != timestamp:
                    continue
                event_group_ids = event_ids_by_community.get((timestamp, community["communityId"]), [])
                for node_id in community["nodeIds"]:
                    nodes.append(
                        {
                            "id": node_id,
                            "x": 0.0,
                            "y": 0.0,
                            "metanodeId": community["communityId"],
                            "communityId": community["communityId"],
                            "dynamicCommunityId": community["dynamicCommunityId"],
                            "eventGroupIds": event_group_ids,
                        }
                    )
            (directory / f"graph-{timestamp}.json").write_text(
                json.dumps({"nodes": nodes, "links": []}),
                encoding="utf-8",
            )


if __name__ == "__main__":
    unittest.main()
