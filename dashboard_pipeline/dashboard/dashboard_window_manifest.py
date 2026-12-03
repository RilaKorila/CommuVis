"""Read and strictly validate the window layout manifest for the Dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import NoReturn

from dashboard_pipeline.dashboard.dashboard_window_catalog import (
    BoneModeSerializedName,
    WindowCatalogEntry,
    WindowLayoutCatalog,
)


WINDOW_MANIFEST_FILENAME = "window-manifest.json"
_MANIFEST_FIELDS = frozenset({"boneModes", "windows"})
_WINDOW_FIELDS = frozenset(
    {
        "windowId",
        "startIndex",
        "timestamps",
        "containedEventGroupIds",
        "layoutPaths",
    }
)


class WindowManifestError(ValueError):
    """Raised when the window manifest violates its contract."""


def load_window_manifest(pipeline_root: Path) -> WindowLayoutCatalog:
    """Read the window manifest from the pipeline root and validate its contract."""

    manifest_path = Path(pipeline_root) / WINDOW_MANIFEST_FILENAME
    try:
        serialized_manifest = manifest_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise WindowManifestError(f"{manifest_path}: could not read window manifest: {error}") from error

    try:
        document = json.loads(
            serialized_manifest,
            object_pairs_hook=_object_without_duplicate_keys,
            parse_constant=_reject_non_json_constant,
        )
        return _parse_catalog(document)
    except (json.JSONDecodeError, WindowManifestError, ValueError) as error:
        if isinstance(error, WindowManifestError) and str(error).startswith(f"{manifest_path}:"):
            raise
        raise WindowManifestError(f"{manifest_path}: {error}") from error


def _object_without_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise WindowManifestError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_non_json_constant(value: str) -> NoReturn:
    raise WindowManifestError(f"invalid JSON constant: {value}")


def _parse_catalog(document: object) -> WindowLayoutCatalog:
    root = _require_object(document, "manifest")
    _require_exact_fields(root, _MANIFEST_FIELDS, "manifest")

    serialized_bone_mode_names = _require_list(root["boneModes"], "boneModes")
    bone_mode_serialized_names = tuple(
        _parse_bone_mode_serialized_name(
            _require_string(value, f"boneModes[{index}]"),
            f"boneModes[{index}]",
        )
        for index, value in enumerate(serialized_bone_mode_names)
    )
    serialized_windows = _require_list(root["windows"], "windows")
    windows = tuple(
        _parse_window(value, index)
        for index, value in enumerate(serialized_windows)
    )
    return WindowLayoutCatalog(
        bone_mode_serialized_names=bone_mode_serialized_names,
        windows=windows,
    )


def _parse_window(value: object, index: int) -> WindowCatalogEntry:
    context = f"windows[{index}]"
    window = _require_object(value, context)
    _require_exact_fields(window, _WINDOW_FIELDS, context)

    serialized_timestamps = _require_list(window["timestamps"], f"{context}.timestamps")
    serialized_event_ids = _require_list(
        window["containedEventGroupIds"],
        f"{context}.containedEventGroupIds",
    )
    serialized_layout_paths = _require_object(window["layoutPaths"], f"{context}.layoutPaths")
    layout_paths: dict[BoneModeSerializedName, str] = {}
    for serialized_name, path in serialized_layout_paths.items():
        bone_mode_serialized_name = _parse_bone_mode_serialized_name(
            serialized_name,
            f"{context}.layoutPaths key",
        )
        layout_paths[bone_mode_serialized_name] = _require_string(
            path,
            f"{context}.layoutPaths.{serialized_name}",
        )

    return WindowCatalogEntry(
        window_id=_require_string(window["windowId"], f"{context}.windowId"),
        start_index=_require_integer(window["startIndex"], f"{context}.startIndex"),
        timestamps=tuple(
            _require_integer(timestamp, f"{context}.timestamps[{timestamp_index}]")
            for timestamp_index, timestamp in enumerate(serialized_timestamps)
        ),
        contained_event_group_ids=tuple(
            _require_string(event_id, f"{context}.containedEventGroupIds[{event_index}]")
            for event_index, event_id in enumerate(serialized_event_ids)
        ),
        layout_paths=layout_paths,
    )


def _require_exact_fields(
    value: dict[str, object],
    expected_fields: frozenset[str],
    context: str,
) -> None:
    actual_fields = set(value)
    missing_fields = sorted(expected_fields - actual_fields)
    unknown_fields = sorted(actual_fields - expected_fields)
    if missing_fields or unknown_fields:
        details = []
        if missing_fields:
            details.append(f"missing fields {missing_fields}")
        if unknown_fields:
            details.append(f"unknown fields {unknown_fields}")
        raise WindowManifestError(f"{context} has {' and '.join(details)}")


def _require_object(value: object, context: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise WindowManifestError(f"{context} must be an object")
    if any(not isinstance(key, str) for key in value):
        raise WindowManifestError(f"{context} keys must be strings")
    return value


def _require_list(value: object, context: str) -> list[object]:
    if not isinstance(value, list):
        raise WindowManifestError(f"{context} must be an array")
    return value


def _require_string(value: object, context: str) -> str:
    if not isinstance(value, str):
        raise WindowManifestError(f"{context} must be a string")
    return value


def _require_integer(value: object, context: str) -> int:
    if type(value) is not int:
        raise WindowManifestError(f"{context} must be an integer")
    return value


def _parse_bone_mode_serialized_name(
    value: str,
    context: str,
) -> BoneModeSerializedName:
    try:
        return BoneModeSerializedName(value)
    except ValueError as error:
        raise WindowManifestError(
            f"{context} contains invalid bone mode serializedName {value!r}"
        ) from error
