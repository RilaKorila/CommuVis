import unittest

from dashboard_pipeline.dashboard.dashboard_window_artifact_source import (
    DashboardWindowArtifactNotFoundError,
    DashboardWindowArtifactSource,
    InMemoryDashboardWindowArtifactSource,
    WindowTransitionBundle,
)
from dashboard_pipeline.dashboard.dashboard_window_catalog import BoneModeSerializedName


_OVERVIEW = BoneModeSerializedName("overview")
_LONG_LIVED = BoneModeSerializedName("long-lived")


class InMemoryDashboardWindowArtifactSourceTest(unittest.TestCase):
    def test_returns_canonical_graph_and_explicit_window_mode_bundle(self) -> None:
        canonical_graph = {"timestamps": [0, 1, 2]}
        bundles = (
            _bundle("window-0", _OVERVIEW, (0, 1)),
            _bundle("window-0", _LONG_LIVED, (0, 1)),
            _bundle("window-1", _OVERVIEW, (1, 2)),
            _bundle("window-1", _LONG_LIVED, (1, 2)),
        )
        source: DashboardWindowArtifactSource = (
            InMemoryDashboardWindowArtifactSource(canonical_graph, bundles)
        )

        self.assertIs(source.load_canonical_graph(), canonical_graph)
        for expected_bundle in bundles:
            with self.subTest(
                window_id=expected_bundle.window_id,
                bone_mode_serialized_name=expected_bundle.bone_mode_serialized_name,
            ):
                loaded_bundle = source.load_window_bundle(
                    expected_bundle.window_id,
                    expected_bundle.bone_mode_serialized_name,
                )
                self.assertIs(loaded_bundle, expected_bundle)

    def test_rejects_duplicate_window_and_mode_registration(self) -> None:
        duplicated_bundle = _bundle("window-0", _OVERVIEW, (0,))

        with self.assertRaisesRegex(ValueError, "window bundle must be unique"):
            InMemoryDashboardWindowArtifactSource(
                {"timestamps": [0]},
                (duplicated_bundle, duplicated_bundle),
            )

    def test_unknown_window_or_mode_is_not_substituted(self) -> None:
        source = InMemoryDashboardWindowArtifactSource(
            {"timestamps": [0]},
            (_bundle("window-0", _OVERVIEW, (0,)),),
        )

        for window_id, bone_mode_serialized_name in (
            ("window-missing", _OVERVIEW),
            ("window-0", _LONG_LIVED),
        ):
            with self.subTest(
                window_id=window_id,
                bone_mode_serialized_name=bone_mode_serialized_name,
            ), self.assertRaises(DashboardWindowArtifactNotFoundError):
                source.load_window_bundle(window_id, bone_mode_serialized_name)


def _bundle(
    window_id: str,
    bone_mode_serialized_name: BoneModeSerializedName,
    timestamps: tuple[int, ...],
) -> WindowTransitionBundle:
    return WindowTransitionBundle(
        window_id=window_id,
        bone_mode_serialized_name=bone_mode_serialized_name,
        timestamps=timestamps,
        graph_layouts_by_timestamp={
            timestamp: {"nodes": [], "links": []}
            for timestamp in timestamps
        },
    )


if __name__ == "__main__":
    unittest.main()
