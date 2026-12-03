"""Domain model for the precomputed window layout catalog used by the Dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
import re


class BoneModeSerializedName(str):
    """Serialized Bone mode name treated as an opaque value by the Dashboard."""

    def __new__(cls, value: str) -> BoneModeSerializedName:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("bone mode serializedName must be a non-blank string")
        return str.__new__(cls, value)


_WINDOW_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]+")


@dataclass(frozen=True)
class WindowCatalogEntry:
    """Represent a layout window and its artifact namespaces by mode."""

    window_id: str
    start_index: int
    timestamps: tuple[int, ...]
    contained_event_group_ids: tuple[str, ...]
    layout_paths: Mapping[BoneModeSerializedName, str]

    def __post_init__(self) -> None:
        timestamps = tuple(self.timestamps)
        contained_event_group_ids = tuple(self.contained_event_group_ids)
        layout_paths = dict(self.layout_paths)

        if (
            not isinstance(self.window_id, str)
            or self.window_id in {"", ".", ".."}
            or _WINDOW_ID_PATTERN.fullmatch(self.window_id) is None
        ):
            raise ValueError("window_id must be a non-blank filesystem-safe identifier")
        if type(self.start_index) is not int or self.start_index < 0:
            raise ValueError("start_index must be a non-negative integer")
        if not 1 <= len(timestamps) <= 5:
            raise ValueError("timestamps must contain between one and five values")
        if any(type(timestamp) is not int or timestamp < 0 for timestamp in timestamps):
            raise ValueError("timestamps must contain non-negative integers")
        if timestamps != tuple(sorted(set(timestamps))):
            raise ValueError("timestamps must be unique and ascending")
        if any(
            not isinstance(event_group_id, str) or not event_group_id.strip()
            for event_group_id in contained_event_group_ids
        ):
            raise ValueError("contained_event_group_ids must not contain blank values")
        if contained_event_group_ids != tuple(sorted(set(contained_event_group_ids))):
            raise ValueError("contained_event_group_ids must be unique and sorted")
        if not layout_paths:
            raise ValueError("layout_paths must not be empty")
        if any(
            type(serialized_name) is not BoneModeSerializedName
            for serialized_name in layout_paths
        ):
            raise ValueError("layout_paths keys must be BoneModeSerializedName values")
        if any(not isinstance(path, str) or not path.strip() for path in layout_paths.values()):
            raise ValueError("layout_paths must contain non-blank string values")

        object.__setattr__(self, "timestamps", timestamps)
        object.__setattr__(self, "contained_event_group_ids", contained_event_group_ids)
        object.__setattr__(self, "layout_paths", MappingProxyType(layout_paths))


@dataclass(frozen=True)
class WindowLayoutCatalog:
    """Ordered catalog of the layout windows available in one pipeline output."""

    bone_mode_serialized_names: tuple[BoneModeSerializedName, ...]
    windows: tuple[WindowCatalogEntry, ...]

    def __post_init__(self) -> None:
        bone_mode_serialized_names = tuple(self.bone_mode_serialized_names)
        windows = tuple(self.windows)

        if not bone_mode_serialized_names:
            raise ValueError("bone_mode_serialized_names must not be empty")
        if any(
            type(serialized_name) is not BoneModeSerializedName
            for serialized_name in bone_mode_serialized_names
        ):
            raise ValueError(
                "bone_mode_serialized_names must contain BoneModeSerializedName values"
            )
        if len(set(bone_mode_serialized_names)) != len(bone_mode_serialized_names):
            raise ValueError("bone_mode_serialized_names must not contain duplicates")
        if any(not isinstance(window, WindowCatalogEntry) for window in windows):
            raise ValueError("windows must contain WindowCatalogEntry values")
        if len({window.window_id for window in windows}) != len(windows):
            raise ValueError("window_id must be unique in a catalog")
        expected_window_order = tuple(
            sorted(windows, key=lambda window: (window.start_index, window.window_id))
        )
        if windows != expected_window_order:
            raise ValueError("windows must use deterministic start_index and window_id order")
        for window in windows:
            if tuple(window.layout_paths) != bone_mode_serialized_names:
                raise ValueError(
                    "layout_paths keys must exactly match bone_mode_serialized_names "
                    f"for {window.window_id}"
                )

        object.__setattr__(
            self,
            "bone_mode_serialized_names",
            bone_mode_serialized_names,
        )
        object.__setattr__(self, "windows", windows)
