"""Safely resolve window artifact paths from the Dashboard catalog."""

from __future__ import annotations

from pathlib import Path, PurePosixPath, PureWindowsPath
import re

from dashboard_pipeline.dashboard.dashboard_window_catalog import BoneModeSerializedName, WindowLayoutCatalog


_SAFE_PATH_SEGMENT = re.compile(r"[A-Za-z0-9._-]+")


class WindowArtifactPathError(ValueError):
    """Raised when a requested catalog artifact path is missing or unsafe."""


def resolve_window_layout_directory(
    pipeline_root: Path,
    catalog: WindowLayoutCatalog,
    window_id: str,
    bone_mode_serialized_name: BoneModeSerializedName,
) -> Path:
    """Resolve the manifest layout directory within the pipeline root."""

    root = Path(pipeline_root).resolve(strict=False)
    if type(bone_mode_serialized_name) is not BoneModeSerializedName:
        raise WindowArtifactPathError(
            f"{root}: window {window_id!r} has invalid bone mode serializedName "
            f"{bone_mode_serialized_name!r}"
        )
    if bone_mode_serialized_name not in catalog.bone_mode_serialized_names:
        raise WindowArtifactPathError(
            f"{root}: window {window_id!r} requests bone mode serializedName "
            f"{bone_mode_serialized_name!r} not declared by manifest"
        )

    entry = next((window for window in catalog.windows if window.window_id == window_id), None)
    if entry is None:
        raise WindowArtifactPathError(
            f"{root}: manifest does not contain window {window_id!r} for bone mode "
            f"serializedName {bone_mode_serialized_name!r}"
        )

    serialized_path = entry.layout_paths.get(bone_mode_serialized_name)
    if serialized_path is None:
        raise WindowArtifactPathError(
            f"{root}: window {window_id!r} has no layout path for bone mode "
            f"serializedName {bone_mode_serialized_name!r}"
        )
    path_segments = _validate_relative_manifest_path(
        serialized_path,
        root=root,
        window_id=window_id,
        bone_mode_serialized_name=bone_mode_serialized_name,
    )
    expected_path = PurePosixPath("windows", window_id, bone_mode_serialized_name)
    if PurePosixPath(*path_segments) != expected_path:
        raise WindowArtifactPathError(
            f"{root}: window {window_id!r} bone mode serializedName "
            f"{bone_mode_serialized_name!r} has mismatched layout path "
            f"{serialized_path!r}; expected {expected_path.as_posix()!r}"
        )

    resolved_path = root.joinpath(*path_segments).resolve(strict=False)
    try:
        resolved_path.relative_to(root)
    except ValueError as error:
        raise WindowArtifactPathError(
            f"{root}: window {window_id!r} bone mode serializedName "
            f"{bone_mode_serialized_name!r} escapes pipeline root: "
            f"{serialized_path!r}"
        ) from error
    return resolved_path


def _validate_relative_manifest_path(
    serialized_path: str,
    *,
    root: Path,
    window_id: str,
    bone_mode_serialized_name: BoneModeSerializedName,
) -> tuple[str, ...]:
    context = (
        f"{root}: window {window_id!r} bone mode serializedName "
        f"{bone_mode_serialized_name!r}"
    )
    windows_path = PureWindowsPath(serialized_path)
    if (
        PurePosixPath(serialized_path).is_absolute()
        or windows_path.is_absolute()
        or bool(windows_path.drive)
    ):
        raise WindowArtifactPathError(f"{context} layout path must be relative: {serialized_path!r}")
    if "\\" in serialized_path:
        raise WindowArtifactPathError(
            f"{context} layout path must use forward slash separators: {serialized_path!r}"
        )

    path_segments = tuple(serialized_path.split("/"))
    if any(segment in {"", ".", ".."} for segment in path_segments):
        raise WindowArtifactPathError(
            f"{context} layout path contains an empty or relative segment: {serialized_path!r}"
        )
    if any(_SAFE_PATH_SEGMENT.fullmatch(segment) is None for segment in path_segments):
        raise WindowArtifactPathError(
            f"{context} layout path contains an unsafe character: {serialized_path!r}"
        )
    return path_segments
