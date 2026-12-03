import unittest
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from dashboard_pipeline.dashboard.dashboard_window_catalog import (
    BoneModeSerializedName,
    WindowCatalogEntry,
    WindowLayoutCatalog,
)
from dashboard_pipeline.dashboard.dashboard_window_manifest import WindowManifestError, load_window_manifest
from dashboard_pipeline.dashboard.dashboard_window_paths import (
    WindowArtifactPathError,
    resolve_window_layout_directory,
)


_OVERVIEW = BoneModeSerializedName("overview")
_LONG_LIVED = BoneModeSerializedName("long-lived")


class BoneModeSerializedNameTest(unittest.TestCase):
    def test_serialized_name_is_opaque_and_has_no_dashboard_owned_allowlist(self) -> None:
        self.assertEqual(BoneModeSerializedName("future-mode"), "future-mode")

    def test_blank_serialized_name_is_rejected(self) -> None:
        for value in ("", " "):
            with self.subTest(value=value), self.assertRaises(ValueError):
                BoneModeSerializedName(value)


class WindowCatalogEntryTest(unittest.TestCase):
    def test_entry_preserves_manifest_metadata_as_immutable_values(self) -> None:
        timestamps = [10, 20, 40]
        event_group_ids = ["event-1", "event-2"]
        layout_paths = {
            _OVERVIEW: "windows/window-0/overview",
        }

        entry = WindowCatalogEntry(
            window_id="window-0",
            start_index=0,
            timestamps=timestamps,
            contained_event_group_ids=event_group_ids,
            layout_paths=layout_paths,
        )
        timestamps.clear()
        event_group_ids.clear()
        layout_paths.clear()

        self.assertEqual(entry.timestamps, (10, 20, 40))
        self.assertEqual(entry.contained_event_group_ids, ("event-1", "event-2"))
        self.assertEqual(
            entry.layout_paths[_OVERVIEW],
            "windows/window-0/overview",
        )
        with self.assertRaises(TypeError):
            entry.layout_paths[_OVERVIEW] = "other"  # type: ignore[index]

    def test_entry_rejects_invalid_window_identity_and_indices(self) -> None:
        for window_id in ("", " ", ".", "..", "window/child", "window\\child"):
            with self.subTest(window_id=window_id), self.assertRaises(ValueError):
                _entry(window_id=window_id)
        for start_index in (-1, True):
            with self.subTest(start_index=start_index), self.assertRaises(ValueError):
                _entry(start_index=start_index)

    def test_entry_rejects_invalid_timestamps(self) -> None:
        for timestamps in ((), (-1,), (1, 1), (2, 1), tuple(range(6)), (True,)):
            with self.subTest(timestamps=timestamps), self.assertRaises(ValueError):
                _entry(timestamps=timestamps)

    def test_entry_rejects_invalid_event_metadata(self) -> None:
        for event_group_ids in (("",), ("event", "event"), ("event-z", "event-a")):
            with self.subTest(event_group_ids=event_group_ids), self.assertRaises(ValueError):
                _entry(contained_event_group_ids=event_group_ids)

    def test_entry_rejects_invalid_mode_paths_without_resolving_them(self) -> None:
        for layout_paths in (
            {},
            {"overview": "windows/window-0/overview"},
            {_OVERVIEW: ""},
        ):
            with self.subTest(layout_paths=layout_paths), self.assertRaises(ValueError):
                _entry(layout_paths=layout_paths)


class WindowLayoutCatalogTest(unittest.TestCase):
    def test_catalog_preserves_explicit_modes_and_ordered_windows(self) -> None:
        windows = [_entry(), _entry(window_id="window-1", start_index=1, timestamps=(1,))]
        catalog = WindowLayoutCatalog(
            bone_mode_serialized_names=[_OVERVIEW],
            windows=windows,
        )
        windows.clear()

        self.assertEqual(catalog.bone_mode_serialized_names, (_OVERVIEW,))
        self.assertEqual(tuple(window.window_id for window in catalog.windows), ("window-0", "window-1"))

    def test_catalog_rejects_empty_duplicate_or_untyped_serialized_names(self) -> None:
        for bone_mode_serialized_names in (
            (),
            (_OVERVIEW, _OVERVIEW),
            ("overview",),
        ):
            with self.subTest(
                bone_mode_serialized_names=bone_mode_serialized_names
            ), self.assertRaises(ValueError):
                WindowLayoutCatalog(
                    bone_mode_serialized_names=bone_mode_serialized_names,
                    windows=(),
                )

    def test_catalog_preserves_manifest_order_without_interpreting_serialized_names(self) -> None:
        catalog = WindowLayoutCatalog(
            bone_mode_serialized_names=(_LONG_LIVED, _OVERVIEW),
            windows=(
                _entry(
                    layout_paths={
                        _LONG_LIVED: "windows/window-0/long-lived",
                        _OVERVIEW: "windows/window-0/overview",
                    }
                ),
            ),
        )

        self.assertEqual(catalog.bone_mode_serialized_names, (_LONG_LIVED, _OVERVIEW))

    def test_catalog_rejects_duplicate_or_unordered_windows(self) -> None:
        with self.assertRaises(ValueError):
            WindowLayoutCatalog(
                bone_mode_serialized_names=(_OVERVIEW,),
                windows=(_entry(), _entry()),
            )
        with self.assertRaises(ValueError):
            WindowLayoutCatalog(
                bone_mode_serialized_names=(_OVERVIEW,),
                windows=(
                    _entry(window_id="window-1", start_index=1, timestamps=(1,)),
                    _entry(),
                ),
            )

    def test_catalog_rejects_layout_mode_key_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            WindowLayoutCatalog(
                bone_mode_serialized_names=(_OVERVIEW, _LONG_LIVED),
                windows=(_entry(),),
            )


class WindowManifestLoaderTest(unittest.TestCase):
    def test_manifest_is_loaded_in_declared_window_and_mode_order(self) -> None:
        manifest = _manifest_document()
        manifest["boneModes"] = ["overview", "long-lived"]
        manifest["windows"][0]["layoutPaths"] = {
            "overview": "windows/window-0/overview",
            "long-lived": "windows/window-0/long-lived",
        }
        manifest["windows"].append(
            {
                "windowId": "window-1",
                "startIndex": 1,
                "timestamps": [20, 40],
                "containedEventGroupIds": ["event-2"],
                "layoutPaths": {
                    "overview": "windows/window-1/overview",
                    "long-lived": "windows/window-1/long-lived",
                },
            }
        )

        catalog = _load_document(manifest)

        self.assertEqual(
            catalog.bone_mode_serialized_names,
            (_OVERVIEW, _LONG_LIVED),
        )
        self.assertEqual(tuple(window.window_id for window in catalog.windows), ("window-0", "window-1"))
        self.assertEqual(catalog.windows[0].timestamps, (10, 20))
        self.assertEqual(catalog.windows[0].contained_event_group_ids, ("event-1", "event-2"))

    def test_duplicate_json_keys_are_rejected_at_any_object_level(self) -> None:
        duplicate_key_manifest = """{
          "boneModes": ["overview"],
          "windows": [{
            "windowId": "window-0",
            "windowId": "window-duplicate",
            "startIndex": 0,
            "timestamps": [0],
            "containedEventGroupIds": [],
            "layoutPaths": {"overview": "windows/window-0/overview"}
          }]
        }"""

        with self.assertRaisesRegex(WindowManifestError, "duplicate JSON key: windowId"):
            _load_serialized_manifest(duplicate_key_manifest)

    def test_missing_and_unknown_fields_are_rejected(self) -> None:
        missing_field = _manifest_document()
        del missing_field["windows"][0]["timestamps"]
        unknown_field = _manifest_document()
        unknown_field["defaultMode"] = "overview"

        for manifest in (missing_field, unknown_field):
            with self.subTest(manifest=manifest), self.assertRaises(WindowManifestError):
                _load_document(manifest)

    def test_wrong_json_types_and_non_standard_constants_are_rejected(self) -> None:
        wrong_type = _manifest_document()
        wrong_type["windows"][0]["startIndex"] = True
        for serialized_manifest in (json.dumps(wrong_type), '{"boneModes": [NaN], "windows": []}'):
            with self.subTest(serialized_manifest=serialized_manifest), self.assertRaises(WindowManifestError):
                _load_serialized_manifest(serialized_manifest)

    def test_window_id_duplicates_and_mode_key_mismatches_are_rejected(self) -> None:
        duplicate_window = _manifest_document()
        duplicate_window["windows"].append(deepcopy(duplicate_window["windows"][0]))
        mode_mismatch = _manifest_document()
        mode_mismatch["boneModes"] = ["overview", "long-lived"]

        for manifest in (duplicate_window, mode_mismatch):
            with self.subTest(manifest=manifest), self.assertRaises(WindowManifestError):
                _load_document(manifest)

    def test_contained_event_ids_remain_metadata_and_paths_are_not_resolved(self) -> None:
        manifest = _manifest_document()
        manifest["windows"][0]["containedEventGroupIds"] = ["event-unselected"]
        manifest["windows"][0]["layoutPaths"]["overview"] = "../outside"

        catalog = _load_document(manifest)

        self.assertEqual(catalog.windows[0].contained_event_group_ids, ("event-unselected",))
        self.assertEqual(catalog.windows[0].layout_paths[_OVERVIEW], "../outside")


class WindowArtifactPathResolverTest(unittest.TestCase):
    def test_expected_layout_path_is_resolved_below_pipeline_root(self) -> None:
        pipeline_root = Path("/pipeline-output")

        resolved_path = resolve_window_layout_directory(
            pipeline_root,
            _catalog(),
            "window-0",
            _OVERVIEW,
        )

        self.assertEqual(resolved_path, pipeline_root / "windows/window-0/overview")

    def test_absolute_relative_and_root_escape_paths_are_rejected_without_filesystem_access(self) -> None:
        unsafe_paths = (
            "/outside/window-0/overview",
            "C:/outside/window-0/overview",
            "../outside",
            "windows/../outside",
            "windows//window-0/overview",
            "windows/./window-0/overview",
            "windows\\window-0\\overview",
        )

        for serialized_path in unsafe_paths:
            with self.subTest(serialized_path=serialized_path), self.assertRaises(WindowArtifactPathError):
                resolve_window_layout_directory(
                    Path("/pipeline-output"),
                    _catalog(layout_path=serialized_path),
                    "window-0",
                    _OVERVIEW,
                )

    def test_mode_or_window_namespace_mismatch_is_rejected(self) -> None:
        mismatched_paths = (
            "windows/window-0/long-lived",
            "windows/window-other/overview",
            "other/window-0/overview",
        )

        for serialized_path in mismatched_paths:
            with self.subTest(serialized_path=serialized_path), self.assertRaises(WindowArtifactPathError):
                resolve_window_layout_directory(
                    Path("/pipeline-output"),
                    _catalog(layout_path=serialized_path),
                    "window-0",
                    _OVERVIEW,
                )

    def test_unknown_window_and_undeclared_or_untyped_serialized_name_are_rejected(self) -> None:
        catalog = _catalog()
        with self.assertRaises(WindowArtifactPathError):
            resolve_window_layout_directory(
                Path("/pipeline-output"),
                catalog,
                "window-missing",
                _OVERVIEW,
            )
        with self.assertRaises(WindowArtifactPathError):
            resolve_window_layout_directory(
                Path("/pipeline-output"),
                catalog,
                "window-0",
                _LONG_LIVED,
            )
        with self.assertRaises(WindowArtifactPathError):
            resolve_window_layout_directory(
                Path("/pipeline-output"),
                catalog,
                "window-0",
                "overview",  # type: ignore[arg-type]
            )


def _entry(
    *,
    window_id: str = "window-0",
    start_index: int = 0,
    timestamps: tuple[int, ...] = (0,),
    contained_event_group_ids: tuple[str, ...] = ("event-1", "event-2"),
    layout_paths=None,
) -> WindowCatalogEntry:
    if layout_paths is None:
        layout_paths = {
            _OVERVIEW: "windows/window-0/overview",
        }
    return WindowCatalogEntry(
        window_id=window_id,
        start_index=start_index,
        timestamps=timestamps,
        contained_event_group_ids=contained_event_group_ids,
        layout_paths=layout_paths,
    )


def _catalog(
    *,
    layout_path: str = "windows/window-0/overview",
) -> WindowLayoutCatalog:
    return WindowLayoutCatalog(
        bone_mode_serialized_names=(_OVERVIEW,),
        windows=(
            _entry(
                layout_paths={_OVERVIEW: layout_path},
            ),
        ),
    )


def _manifest_document() -> dict:
    return {
        "boneModes": ["overview"],
        "windows": [
            {
                "windowId": "window-0",
                "startIndex": 0,
                "timestamps": [10, 20],
                "containedEventGroupIds": ["event-1", "event-2"],
                "layoutPaths": {"overview": "windows/window-0/overview"},
            }
        ],
    }


def _load_document(document: dict) -> WindowLayoutCatalog:
    return _load_serialized_manifest(json.dumps(document))


def _load_serialized_manifest(serialized_manifest: str) -> WindowLayoutCatalog:
    with TemporaryDirectory() as temporary_directory:
        pipeline_root = Path(temporary_directory)
        (pipeline_root / "window-manifest.json").write_text(serialized_manifest, encoding="utf-8")
        return load_window_manifest(pipeline_root)


if __name__ == "__main__":
    unittest.main()
