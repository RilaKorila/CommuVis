import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from dashboard_pipeline.dashboard.dashboard_window_artifact_adapter import GraphViewWindowArtifactSourceAdapter
from dashboard_pipeline.dashboard.dashboard_window_artifact_source import DashboardWindowArtifactSource
from dashboard_pipeline.dashboard.dashboard_window_catalog import (
    BoneModeSerializedName,
    WindowCatalogEntry,
    WindowLayoutCatalog,
)


_OVERVIEW = BoneModeSerializedName("overview")
_LONG_LIVED = BoneModeSerializedName("long-lived")


class GraphViewWindowArtifactSourceAdapterTest(unittest.TestCase):
    def test_passes_root_catalog_path_and_manifest_timestamps_to_graph_view_loader(self) -> None:
        pipeline_root = Path("/pipeline")
        canonical_graph = {"timestamps": [10, 20, 30]}
        graph_layouts_by_timestamp = {
            10: {"nodes": [], "links": []},
            20: {"nodes": [], "links": []},
        }
        validation_context = Mock()
        validation_context.canonical_graph = canonical_graph
        validation_context.load_graph_layouts.return_value = graph_layouts_by_timestamp

        with patch(
            "dashboard_pipeline.dashboard.dashboard_window_artifact_adapter.CanonicalTransitionValidationContext.load",
            return_value=validation_context,
        ) as load_validation_context:
            source: DashboardWindowArtifactSource = GraphViewWindowArtifactSourceAdapter(
                pipeline_root,
                _catalog(),
            )

            loaded_canonical_graph = source.load_canonical_graph()
            loaded_bundle = source.load_window_bundle("window-0", _OVERVIEW)

        load_validation_context.assert_called_once_with(pipeline_root)
        validation_context.load_graph_layouts.assert_called_once_with(
            Path("/pipeline/windows/window-0/overview"),
            (10, 20),
        )
        self.assertIs(loaded_canonical_graph, canonical_graph)
        self.assertEqual(loaded_bundle.window_id, "window-0")
        self.assertIs(loaded_bundle.bone_mode_serialized_name, _OVERVIEW)
        self.assertEqual(loaded_bundle.timestamps, (10, 20))
        self.assertIs(
            loaded_bundle.graph_layouts_by_timestamp,
            graph_layouts_by_timestamp,
        )

    def test_reuses_canonical_validation_context_across_explicit_bundles(self) -> None:
        validation_context = Mock()
        validation_context.canonical_graph = {"timestamps": [10, 20, 30]}
        validation_context.load_graph_layouts.return_value = {}

        with patch(
            "dashboard_pipeline.dashboard.dashboard_window_artifact_adapter.CanonicalTransitionValidationContext.load",
            return_value=validation_context,
        ) as load_validation_context:
            source = GraphViewWindowArtifactSourceAdapter(Path("/pipeline"), _catalog())

            source.load_window_bundle("window-0", _OVERVIEW)
            source.load_window_bundle("window-0", _LONG_LIVED)

        load_validation_context.assert_called_once_with(Path("/pipeline"))
        self.assertEqual(validation_context.load_graph_layouts.call_count, 2)

    def test_graph_view_validation_error_is_not_reimplemented_or_replaced(self) -> None:
        validation_context = Mock()
        validation_context.load_graph_layouts.side_effect = ValueError(
            "projection timestamp集合がexpected timestampsと一致しません"
        )

        with patch(
            "dashboard_pipeline.dashboard.dashboard_window_artifact_adapter.CanonicalTransitionValidationContext.load",
            return_value=validation_context,
        ):
            source = GraphViewWindowArtifactSourceAdapter(Path("/pipeline"), _catalog())

            with self.assertRaisesRegex(
                ValueError,
                "projection timestamp集合がexpected timestampsと一致しません",
            ):
                source.load_window_bundle("window-0", _OVERVIEW)


def _catalog() -> WindowLayoutCatalog:
    return WindowLayoutCatalog(
        bone_mode_serialized_names=(_OVERVIEW, _LONG_LIVED),
        windows=(
            WindowCatalogEntry(
                window_id="window-0",
                start_index=0,
                timestamps=(10, 20),
                contained_event_group_ids=(),
                layout_paths={
                    _OVERVIEW: "windows/window-0/overview",
                    _LONG_LIVED: "windows/window-0/long-lived",
                },
            ),
        ),
    )


if __name__ == "__main__":
    unittest.main()
