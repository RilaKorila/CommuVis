import json
import math
import re
from pathlib import Path
from typing import Any, Sequence

from jsonschema import Draft202012Validator


SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "schemas"
    / "community-transition-graph.schema.json"
)
EVENT_TYPES = {"split", "merge", "birth", "death", "complex"}
LONG_MIN, LONG_MAX = -(2**63), 2**63 - 1
INT_MIN, INT_MAX = -(2**31), 2**31 - 1
WINDOW_MANIFEST_FILE_NAME = "window-manifest.json"
WINDOW_MANIFEST_BONE_MODE_TOKENS = ("overview", "long-lived", "event-centric")
WINDOW_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]+")
SAFE_MANIFEST_PATH_SEGMENT_PATTERN = re.compile(r"[A-Za-z0-9._-]+")
WINDOW_PROJECTION_FILENAME_PATTERN = re.compile(r"graph-(0|[1-9][0-9]*)\.json")

class _ObjectPairs(list[tuple[str, Any]]):
    """Temporary JSON object representation that preserves the object path of duplicate keys."""


def _convert_object_pairs(value: Any, path: str = "$") -> Any:
    if isinstance(value, _ObjectPairs):
        result: dict[str, Any] = {}
        for key, child in value:
            child_path = f"{path}.{key}"
            if key in result:
                raise ValueError(f"{child_path}: duplicate object keyです")
            result[key] = _convert_object_pairs(child, child_path)
        return result
    if isinstance(value, list):
        return [_convert_object_pairs(child, f"{path}[{index}]") for index, child in enumerate(value)]
    return value


def _load_strict_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as source:
            parsed = json.load(
                source,
                parse_constant=lambda token: (_ for _ in ()).throw(ValueError(f"$: JSONの{token}は許可されません")),
                object_pairs_hook=_ObjectPairs,
            )
        return _convert_object_pairs(parsed)
    except (ValueError, json.JSONDecodeError) as error:
        raise ValueError(f"{path}: {error}") from error


def load_transition_graph(data_directory: Path) -> dict[str, Any]:
    """Load a canonical community transition graph and validate its schema and semantics."""
    transition_graph_path = data_directory / "community-transition-graph.json"
    if not transition_graph_path.is_file():
        raise ValueError(f"正規コミュニティ遷移グラフがありません: {transition_graph_path}")
    transition_graph = _load_strict_json(transition_graph_path)
    try:
        validate_transition_graph(transition_graph)
    except ValueError as error:
        raise ValueError(f"{transition_graph_path}: {error}") from error
    return transition_graph


def _require_exact_fields(value: Any, required: set[str], path: str, file_path: Path) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{file_path}: {path}: objectが必要です")
    missing = required - value.keys()
    unknown = value.keys() - required
    if missing:
        raise ValueError(f"{file_path}: {path}: required fieldがありません: {sorted(missing)}")
    if unknown:
        raise ValueError(f"{file_path}: {path}: unknown fieldです: {sorted(unknown)}")
    return value


def _require_nonblank_string(value: Any, path: str, file_path: Path) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{file_path}: {path}: nonblank stringが必要です")
    return value


def load_window_manifest(
    pipeline_root: Path,
    canonical_graph: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read the window manifest as strict JSON and validate its artifact contract."""
    manifest_path = pipeline_root / WINDOW_MANIFEST_FILE_NAME
    if not manifest_path.is_file():
        raise ValueError(f"window manifestがありません: {manifest_path}")
    if canonical_graph is None:
        canonical_graph = load_transition_graph(pipeline_root)
    manifest = _load_strict_json(manifest_path)
    _validate_window_manifest(manifest, manifest_path, canonical_graph)
    return manifest


class CanonicalTransitionValidationContext:
    """Reuse the validated canonical graph and its projection index."""

    def __init__(self, canonical_graph: dict[str, Any]) -> None:
        self.canonical_graph = canonical_graph
        event_ids_by_community: dict[tuple[int, str], set[str]] = {}
        for event in canonical_graph["events"]:
            for community_id in event["sourceCommunityIds"]:
                event_ids_by_community.setdefault(
                    (event["sourceTimestamp"], community_id),
                    set(),
                ).add(event["eventGroupId"])
            for community_id in event["targetCommunityIds"]:
                event_ids_by_community.setdefault(
                    (event["targetTimestamp"], community_id),
                    set(),
                ).add(event["eventGroupId"])

        self._expected_node_by_timestamp_and_id: dict[
            tuple[int, str], tuple[str, str, frozenset[str]]
        ] = {}
        expected_node_ids_by_timestamp: dict[int, set[str]] = {}
        for community in canonical_graph["communities"]:
            timestamp = community["timestamp"]
            community_id = community["communityId"]
            event_group_ids = frozenset(
                event_ids_by_community.get((timestamp, community_id), set())
            )
            for node_id in community["nodeIds"]:
                self._expected_node_by_timestamp_and_id[(timestamp, node_id)] = (
                    community_id,
                    community["dynamicCommunityId"],
                    event_group_ids,
                )
                expected_node_ids_by_timestamp.setdefault(timestamp, set()).add(node_id)
        self._expected_node_ids_by_timestamp = {
            timestamp: frozenset(node_ids)
            for timestamp, node_ids in expected_node_ids_by_timestamp.items()
        }

    @classmethod
    def load(cls, canonical_directory: Path) -> "CanonicalTransitionValidationContext":
        return cls(load_transition_graph(canonical_directory))

    def load_graph_layouts(
        self,
        graph_layout_directory: Path,
        expected_timestamps: Sequence[int],
    ) -> dict[int, dict[str, Any]]:
        validated_expected_timestamps = _validate_expected_projection_timestamps(
            expected_timestamps,
            self.canonical_graph["timestamps"],
            graph_layout_directory,
        )
        graph_layout_paths = _collect_projection_paths(
            graph_layout_directory,
            validated_expected_timestamps,
        )
        graph_layouts_by_timestamp: dict[int, dict[str, Any]] = {}
        for timestamp in validated_expected_timestamps:
            path = graph_layout_paths[timestamp]
            graph_layouts_by_timestamp[timestamp] = self._load_projection(path, timestamp)
        return graph_layouts_by_timestamp

    def _load_projection(self, path: Path, timestamp: int) -> dict[str, Any]:
        root_fields = {"nodes", "links"}
        node_fields = {
            "id", "x", "y", "metanodeId", "communityId",
            "dynamicCommunityId", "eventGroupIds",
        }
        link_fields = {"id", "source", "target"}
        projection = _require_exact_fields(_load_strict_json(path), root_fields, "$", path)
        if not isinstance(projection["nodes"], list):
            raise ValueError(f"{path}: $.nodes: arrayが必要です")
        if not isinstance(projection["links"], list):
            raise ValueError(f"{path}: $.links: arrayが必要です")

        actual_ids: set[str] = set()
        for index, raw_node in enumerate(projection["nodes"]):
            node_path = f"$.nodes[{index}]"
            node = _require_exact_fields(raw_node, node_fields, node_path, path)
            node_id = _require_nonblank_string(node["id"], f"{node_path}.id", path)
            if node_id in actual_ids:
                raise ValueError(f"{path}: {node_path}.id: duplicate node IDです: {node_id}")
            actual_ids.add(node_id)
            for coordinate in ("x", "y"):
                value = node[coordinate]
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError(f"{path}: {node_path}.{coordinate}: finite numberが必要です")
            community_id = _require_nonblank_string(
                node["communityId"], f"{node_path}.communityId", path
            )
            metanode_id = _require_nonblank_string(
                node["metanodeId"], f"{node_path}.metanodeId", path
            )
            _require_nonblank_string(
                node["dynamicCommunityId"], f"{node_path}.dynamicCommunityId", path
            )
            if metanode_id != community_id:
                raise ValueError(
                    f"{path}: {node_path}.metanodeId: communityIdと一致する必要があります"
                )
            event_group_ids = node["eventGroupIds"]
            if not isinstance(event_group_ids, list):
                raise ValueError(f"{path}: {node_path}.eventGroupIds: arrayが必要です")
            for event_index, event_id in enumerate(event_group_ids):
                _require_nonblank_string(
                    event_id,
                    f"{node_path}.eventGroupIds[{event_index}]",
                    path,
                )
            if len(event_group_ids) != len(set(event_group_ids)):
                raise ValueError(f"{path}: {node_path}.eventGroupIds: duplicate IDがあります")
            expected = self._expected_node_by_timestamp_and_id.get((timestamp, node_id))
            if expected is None:
                raise ValueError(f"{path}: {node_path}: canonical membershipにない余分なnodeです")
            if community_id != expected[0]:
                raise ValueError(f"{path}: {node_path}.communityId: canonical membershipと一致しません")
            if node["dynamicCommunityId"] != expected[1]:
                raise ValueError(f"{path}: {node_path}.dynamicCommunityId: canonical identityと一致しません")
            if set(event_group_ids) != expected[2]:
                raise ValueError(f"{path}: {node_path}.eventGroupIds: canonical event参照と一致しません")

        expected_ids = self._expected_node_ids_by_timestamp.get(timestamp, frozenset())
        if actual_ids != expected_ids:
            raise ValueError(f"{path}: $.nodes: node集合がcanonical membershipと一致しません")

        link_ids: set[str] = set()
        for index, raw_link in enumerate(projection["links"]):
            link_path = f"$.links[{index}]"
            link = _require_exact_fields(raw_link, link_fields, link_path, path)
            link_id = _require_nonblank_string(link["id"], f"{link_path}.id", path)
            if link_id in link_ids:
                raise ValueError(f"{path}: {link_path}.id: duplicate link IDです: {link_id}")
            link_ids.add(link_id)
            source = _require_nonblank_string(link["source"], f"{link_path}.source", path)
            target = _require_nonblank_string(link["target"], f"{link_path}.target", path)
            if source not in actual_ids:
                raise ValueError(f"{path}: {link_path}.source: endpointが存在しません")
            if target not in actual_ids:
                raise ValueError(f"{path}: {link_path}.target: endpointが存在しません")
        return projection


def _collect_projection_paths(
    projection_directory: Path,
    expected_timestamps: Sequence[int],
) -> dict[int, Path]:
    projection_paths: dict[int, Path] = {}
    allowed_debug_names = {"graph-global-before.json", "graph-global-after.json"}
    for path in projection_directory.glob("graph-*.json"):
        if path.name in allowed_debug_names:
            continue
        match = WINDOW_PROJECTION_FILENAME_PATTERN.fullmatch(path.name)
        if match is None:
            raise ValueError(f"{path}: $: malformed graph projection filenameです")
        timestamp = int(match.group(1))
        if not LONG_MIN <= timestamp <= LONG_MAX:
            raise ValueError(f"{path}: $: timestampがKotlin Long範囲外です")
        if timestamp in projection_paths:
            raise ValueError(
                f"{path}: $: graph timestamp {timestamp} が重複しています"
                f"（既出: {projection_paths[timestamp]}）"
            )
        projection_paths[timestamp] = path
    expected_timestamp_set = set(expected_timestamps)
    if set(projection_paths) != expected_timestamp_set:
        raise ValueError(
            f"{projection_directory}: $: graph timestamp集合がexpected timestampsと一致しません: "
            f"missing={sorted(expected_timestamp_set - set(projection_paths))}, "
            f"extra={sorted(set(projection_paths) - expected_timestamp_set)}"
        )
    return projection_paths


def load_transition_bundle(
    canonical_directory: Path,
    graph_layout_directory: Path,
    expected_timestamps: Sequence[int],
) -> tuple[dict[str, Any], dict[int, dict[str, Any]]]:
    """Strictly validate the canonical graph and a single-window projection supplied separately."""
    validation_context = CanonicalTransitionValidationContext.load(canonical_directory)
    graph_layouts_by_timestamp = validation_context.load_graph_layouts(
        graph_layout_directory,
        expected_timestamps,
    )
    return validation_context.canonical_graph, graph_layouts_by_timestamp


def _validate_expected_projection_timestamps(
    expected_timestamps: Sequence[int],
    canonical_timestamps: Sequence[int],
    projection_directory: Path,
) -> tuple[int, ...]:
    """Validate the window timestamps from the manifest entry against the canonical graph."""
    if isinstance(expected_timestamps, (str, bytes)):
        raise ValueError(f"{projection_directory}: expected_timestamps must be an integer sequence")
    timestamps = tuple(expected_timestamps)
    if not timestamps:
        raise ValueError(f"{projection_directory}: expected_timestamps must not be empty")
    for index, timestamp in enumerate(timestamps):
        if type(timestamp) is not int:
            raise ValueError(f"{projection_directory}: expected_timestamps[{index}] must be a JSON integer")
        if not 0 <= timestamp <= LONG_MAX:
            raise ValueError(f"{projection_directory}: expected_timestamps[{index}] must be within non-negative Kotlin Long range")
    if timestamps != tuple(sorted(set(timestamps))):
        raise ValueError(f"{projection_directory}: expected_timestamps must be unique and ascending")
    canonical_timestamp_set = set(canonical_timestamps)
    if not set(timestamps).issubset(canonical_timestamp_set):
        unknown = sorted(set(timestamps) - canonical_timestamp_set)
        raise ValueError(
            f"{projection_directory}: expected_timestamps contains timestamps absent from canonical graph: {unknown}"
        )
    return timestamps


def _validate_window_manifest(
    manifest: Any,
    manifest_path: Path,
    canonical_graph: dict[str, Any],
) -> None:
    root = _require_exact_fields(manifest, {"boneModes", "windows"}, "$", manifest_path)
    bone_modes = _validate_manifest_bone_modes(root["boneModes"], manifest_path)
    canonical_timestamp_set = set(canonical_graph["timestamps"])
    raw_windows = root["windows"]
    if not isinstance(raw_windows, list):
        raise ValueError(f"{manifest_path}: $.windows: arrayが必要です")

    seen_window_ids: set[str] = set()
    window_order: list[tuple[int, str]] = []
    for index, raw_window in enumerate(raw_windows):
        window_path = f"$.windows[{index}]"
        window = _require_exact_fields(
            raw_window,
            {"windowId", "startIndex", "timestamps", "containedEventGroupIds", "layoutPaths"},
            window_path,
            manifest_path,
        )
        window_id = _require_safe_window_id(window["windowId"], f"{window_path}.windowId", manifest_path)
        if window_id in seen_window_ids:
            raise ValueError(f"{manifest_path}: {window_path}.windowId: duplicate window IDです: {window_id}")
        seen_window_ids.add(window_id)
        start_index = _require_nonnegative_kotlin_int(window["startIndex"], f"{window_path}.startIndex", manifest_path)
        timestamps = _validate_manifest_timestamps(
            window["timestamps"],
            f"{window_path}.timestamps",
            manifest_path,
        )
        unknown_timestamps = sorted(set(timestamps) - canonical_timestamp_set)
        if unknown_timestamps:
            raise ValueError(
                f"{manifest_path}: {window_path}.timestamps: canonical graphにないtimestampです: "
                f"{unknown_timestamps}"
            )
        contained_event_group_ids = _validate_contained_event_group_ids(
            window["containedEventGroupIds"],
            f"{window_path}.containedEventGroupIds",
            manifest_path,
        )
        timestamp_set = set(timestamps)
        expected_event_group_ids = tuple(sorted(
            event["eventGroupId"]
            for event in canonical_graph["events"]
            if event["sourceTimestamp"] in timestamp_set and event["targetTimestamp"] in timestamp_set
        ))
        if contained_event_group_ids != expected_event_group_ids:
            raise ValueError(
                f"{manifest_path}: {window_path}.containedEventGroupIds: "
                "canonical graphのwindow内event集合と一致しません: "
                f"expected={list(expected_event_group_ids)}, actual={list(contained_event_group_ids)}"
            )
        _validate_manifest_layout_paths(
            window["layoutPaths"],
            bone_modes,
            window_id,
            f"{window_path}.layoutPaths",
            manifest_path,
        )
        window_order.append((start_index, window_id))
    if window_order != sorted(window_order):
        raise ValueError(f"{manifest_path}: $.windows: startIndexとwindowIdの決定順である必要があります")


def _validate_manifest_bone_modes(value: Any, manifest_path: Path) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError(f"{manifest_path}: $.boneModes: arrayが必要です")
    if not value:
        raise ValueError(f"{manifest_path}: $.boneModes: emptyは許可されません")
    modes: list[str] = []
    for index, mode in enumerate(value):
        mode_path = f"$.boneModes[{index}]"
        modes.append(_require_nonblank_string(mode, mode_path, manifest_path))
    if len(modes) != len(set(modes)):
        raise ValueError(f"{manifest_path}: $.boneModes: duplicate modeがあります")
    if any(mode not in WINDOW_MANIFEST_BONE_MODE_TOKENS for mode in modes):
        raise ValueError(f"{manifest_path}: $.boneModes: unknown mode tokenがあります")
    if modes != sorted(modes, key=WINDOW_MANIFEST_BONE_MODE_TOKENS.index):
        raise ValueError(f"{manifest_path}: $.boneModes: 決定順である必要があります")
    return tuple(modes)


def _require_safe_window_id(value: Any, path: str, file_path: Path) -> str:
    window_id = _require_nonblank_string(value, path, file_path)
    if window_id in {".", ".."} or WINDOW_ID_PATTERN.fullmatch(window_id) is None:
        raise ValueError(f"{file_path}: {path}: unsafe window IDです")
    return window_id


def _require_nonnegative_kotlin_int(value: Any, path: str, file_path: Path) -> int:
    if type(value) is not int:
        raise ValueError(f"{file_path}: {path}: JSON integerが必要です")
    if not 0 <= value <= INT_MAX:
        raise ValueError(f"{file_path}: {path}: non-negative Kotlin Int範囲である必要があります")
    return value


def _validate_manifest_timestamps(value: Any, path: str, file_path: Path) -> tuple[int, ...]:
    if not isinstance(value, list):
        raise ValueError(f"{file_path}: {path}: arrayが必要です")
    if not 1 <= len(value) <= 5:
        raise ValueError(f"{file_path}: {path}: one to five timestampsが必要です")
    timestamps: list[int] = []
    for index, timestamp in enumerate(value):
        timestamp_path = f"{path}[{index}]"
        if type(timestamp) is not int:
            raise ValueError(f"{file_path}: {timestamp_path}: JSON integerが必要です")
        if not 0 <= timestamp <= LONG_MAX:
            raise ValueError(f"{file_path}: {timestamp_path}: non-negative Kotlin Long範囲である必要があります")
        timestamps.append(timestamp)
    if timestamps != sorted(set(timestamps)):
        raise ValueError(f"{file_path}: {path}: unique and ascendingである必要があります")
    return tuple(timestamps)


def _validate_contained_event_group_ids(value: Any, path: str, file_path: Path) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError(f"{file_path}: {path}: arrayが必要です")
    event_group_ids = [
        _require_nonblank_string(event_group_id, f"{path}[{index}]", file_path)
        for index, event_group_id in enumerate(value)
    ]
    if event_group_ids != sorted(set(event_group_ids)):
        raise ValueError(f"{file_path}: {path}: unique and sortedである必要があります")
    return tuple(event_group_ids)


def _validate_manifest_layout_paths(
    value: Any,
    bone_modes: Sequence[str],
    window_id: str,
    path: str,
    file_path: Path,
) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{file_path}: {path}: objectが必要です")
    expected_modes = list(bone_modes)
    actual_modes = list(value)
    if set(actual_modes) != set(expected_modes):
        missing = sorted(set(expected_modes) - set(actual_modes))
        unknown = sorted(set(actual_modes) - set(expected_modes))
        raise ValueError(f"{file_path}: {path}: mode keyがboneModesと一致しません: missing={missing}, unknown={unknown}")
    if actual_modes != expected_modes:
        raise ValueError(f"{file_path}: {path}: mode keyはboneModesと同じ決定順である必要があります")
    for mode in bone_modes:
        resolved_path = _require_safe_manifest_relative_path(value[mode], f"{path}.{mode}", file_path)
        expected_path = f"windows/{window_id}/{mode}"
        if resolved_path != expected_path:
            raise ValueError(
                f"{file_path}: {path}.{mode}: windowIdとmodeのcanonical artifact pathに一致しません"
            )


def _require_safe_manifest_relative_path(value: Any, path: str, file_path: Path) -> str:
    relative_path = _require_nonblank_string(value, path, file_path)
    if relative_path.startswith("/") or re.fullmatch(r"[A-Za-z]:[\\/].*", relative_path):
        raise ValueError(f"{file_path}: {path}: absolute pathは許可されません")
    if "\\" in relative_path:
        raise ValueError(f"{file_path}: {path}: path separatorはforward slashだけです")
    segments = relative_path.split("/")
    if any(segment in {"", ".", ".."} for segment in segments):
        raise ValueError(f"{file_path}: {path}: unsafe relative path segmentです")
    if any(SAFE_MANIFEST_PATH_SEGMENT_PATTERN.fullmatch(segment) is None for segment in segments):
        raise ValueError(f"{file_path}: {path}: unsafe path characterです")
    return relative_path


def validate_transition_graph(transition_graph: dict[str, Any]) -> None:
    """Validate collections, references, and event semantics after schema validation."""
    _validate_exact_integer_fields(transition_graph)
    _validate_schema(transition_graph)
    policy = transition_graph["metadata"]["transitionEdgePolicy"]
    for field in ("minDirectionalInclusion", "minJaccard"):
        value = policy[field]
        if value is not None and not math.isfinite(float(value)):
            raise ValueError(f"$.metadata.transitionEdgePolicy.{field}: 有限である必要があります")
    expected_jaccard_mode = "confidence_only" if policy["minJaccard"] is None else "filter"
    if policy["jaccardMode"] != expected_jaccard_mode:
        raise ValueError("$.metadata.transitionEdgePolicy.jaccardMode: minJaccardと一致しません")
    timestamps = transition_graph["timestamps"]
    if timestamps != sorted(timestamps):
        raise ValueError("$.timestamps: 昇順である必要があります")
    timestamp_set = set(timestamps)
    adjacent_timestamp_pairs = set(zip(timestamps, timestamps[1:]))

    community_by_key: dict[tuple[int, str], dict[str, Any]] = {}
    owner_by_timestamp_and_node: dict[tuple[int, str], str] = {}
    for community_index, community in enumerate(transition_graph["communities"]):
        timestamp = community["timestamp"]
        community_id = community["communityId"]
        community_path = f"$.communities[{community_index}]"
        if timestamp not in timestamp_set:
            raise ValueError(f"{community_path}.timestamp: unknown timestampです")
        if len(community["nodeIds"]) != len(set(community["nodeIds"])):
            raise ValueError(f"{community_path}.nodeIds: duplicate nodeIdsがあります")
        if community["size"] != len(community["nodeIds"]):
            raise ValueError(f"{community_path}.size: nodeIds数と一致しません")
        for node_index, node_id in enumerate(community["nodeIds"]):
            owner_key = (timestamp, node_id)
            if owner_key in owner_by_timestamp_and_node:
                raise ValueError(
                    f"{community_path}.nodeIds[{node_index}]: nodeが同一timestampのmultiple communitiesに属しています"
                )
            owner_by_timestamp_and_node[owner_key] = community_id
        key = (timestamp, community_id)
        if key in community_by_key:
            raise ValueError(f"{community_path}.communityId: community keyが重複しています")
        community_by_key[key] = community

    transition_by_id: dict[str, dict[str, Any]] = {}
    transition_index_by_endpoint: dict[tuple[Any, ...], int] = {}
    for transition_index, transition in enumerate(transition_graph["transitions"]):
        transition_id = transition["transitionId"]
        transition_path = f"$.transitions[{transition_index}]"
        if transition_id in transition_by_id:
            raise ValueError(f"{transition_path}.transitionId: 重複しています")
        source_key = (transition["sourceTimestamp"], transition["sourceCommunityId"])
        target_key = (transition["targetTimestamp"], transition["targetCommunityId"])
        endpoint = (*source_key, *target_key)
        if endpoint in transition_index_by_endpoint:
            raise ValueError(f"$.transitions[{transition_index}]: transition endpoint tupleが重複しています")
        transition_index_by_endpoint[endpoint] = transition_index
        if source_key not in community_by_key:
            raise ValueError(f"{transition_path}.sourceCommunityId: 存在しないcommunityです")
        if target_key not in community_by_key:
            raise ValueError(f"{transition_path}.targetCommunityId: 存在しないcommunityです")
        if (source_key[0], target_key[0]) not in adjacent_timestamp_pairs:
            raise ValueError(f"{transition_path}.targetTimestamp: sourceTimestampと隣接していません")
        if transition["overlapCount"] < 0:
            raise ValueError(f"{transition_path}.overlapCount: transition flowは負にできません")
        for metric_name in ("sourceInclusion", "targetInclusion", "jaccard"):
            metric = float(transition[metric_name])
            if not math.isfinite(metric):
                raise ValueError(f"{transition_path}.{metric_name}: 有限である必要があります")
            if not 0.0 <= metric <= 1.0:
                raise ValueError(f"{transition_path}.{metric_name}: 0以上1以下である必要があります")
        expected_node_ids = set(community_by_key[source_key]["nodeIds"]) & set(community_by_key[target_key]["nodeIds"])
        if set(transition["nodeIds"]) != expected_node_ids:
            raise ValueError(f"{transition_path}.nodeIds: communityの積集合と一致しません")
        overlap_count = len(expected_node_ids)
        if transition["overlapCount"] != overlap_count:
            raise ValueError(f"{transition_path}.overlapCount: 積集合の要素数と一致しません")
        source_size = community_by_key[source_key]["size"]
        target_size = community_by_key[target_key]["size"]
        if source_size <= 0 or target_size <= 0:
            raise ValueError(f"{transition_path}: endpoint community sizeは正である必要があります")
        expected_metrics = {
            "sourceInclusion": overlap_count / source_size,
            "targetInclusion": overlap_count / target_size,
            "jaccard": overlap_count / (source_size + target_size - overlap_count),
        }
        for metric_name, expected in expected_metrics.items():
            if transition[metric_name] != expected:
                raise ValueError(
                    f"$.transitions[{transition_index}].{metric_name}: "
                    "積集合からの計算値と完全一致しません"
                )
        policy_accepts_transition = (
            overlap_count >= policy["minOverlapCount"]
            and (
                float(transition["sourceInclusion"]) >= policy["minDirectionalInclusion"]
                or float(transition["targetInclusion"]) >= policy["minDirectionalInclusion"]
            )
            and (policy["minJaccard"] is None or float(transition["jaccard"]) >= policy["minJaccard"])
        )
        if not policy_accepts_transition:
            raise ValueError(f"{transition_path}: transitionEdgePolicyを満たしません")
        transition_by_id[transition_id] = transition

    _validate_dynamic_community_ids(transition_graph, community_by_key)
    expected_events = _derive_expected_events(
        timestamps=timestamps,
        communities=transition_graph["communities"],
        transitions=list(transition_by_id.values()),
    )

    event_by_id: dict[str, dict[str, Any]] = {}
    event_index_by_id: dict[str, int] = {}
    for event_index, event in enumerate(transition_graph["events"]):
        event_path = f"$.events[{event_index}]"
        event_id = event["eventGroupId"]
        if event_id in event_by_id:
            raise ValueError(f"{event_path}.eventGroupId: 重複しています")
        event_type = event["eventType"]
        if event_type not in EVENT_TYPES:
            raise ValueError(f"{event_path}.eventType: 未知eventTypeです")
        pair = (event["sourceTimestamp"], event["targetTimestamp"])
        if pair not in adjacent_timestamp_pairs:
            raise ValueError(f"{event_path}.targetTimestamp: sourceTimestampと隣接していません")
        source_keys = {(pair[0], community_id) for community_id in event["sourceCommunityIds"]}
        target_keys = {(pair[1], community_id) for community_id in event["targetCommunityIds"]}
        if not source_keys.issubset(community_by_key):
            raise ValueError(f"{event_path}.sourceCommunityIds: 存在しないcommunityを参照しています")
        if not target_keys.issubset(community_by_key):
            raise ValueError(f"{event_path}.targetCommunityIds: 存在しないcommunityを参照しています")
        _validate_event_cardinality(event, event_path)
        event_transitions = []
        for transition_reference_index, transition_id in enumerate(event["transitionIds"]):
            if transition_id not in transition_by_id:
                raise ValueError(f"{event_path}.transitionIds[{transition_reference_index}]: 存在しないtransitionです")
            transition = transition_by_id[transition_id]
            transition_source = (transition["sourceTimestamp"], transition["sourceCommunityId"])
            transition_target = (transition["targetTimestamp"], transition["targetCommunityId"])
            if transition_source not in source_keys or transition_target not in target_keys:
                raise ValueError(f"{event_path}.transitionIds[{transition_reference_index}]: community参照が一致しません")
            if event_id not in transition["eventGroupIds"]:
                raise ValueError(f"{event_path}.transitionIds[{transition_reference_index}]: 相互参照が一致しません")
            event_transitions.append(transition)
        expected_flow = sum(transition["overlapCount"] for transition in event_transitions)
        if event_transitions:
            referenced_sources = {
                (transition["sourceTimestamp"], transition["sourceCommunityId"])
                for transition in event_transitions
            }
            referenced_targets = {
                (transition["targetTimestamp"], transition["targetCommunityId"])
                for transition in event_transitions
            }
            if referenced_sources != source_keys or referenced_targets != target_keys:
                raise ValueError(f"{event_path}.transitionIds: community参照集合が一致しません")
        if event["flowCount"] != expected_flow:
            raise ValueError(f"{event_path}.flowCount: transition flow合計と一致しません")
        event_by_id[event_id] = event
        event_index_by_id[event_id] = event_index

    for transition_index, transition in enumerate(transition_graph["transitions"]):
        transition_id = transition["transitionId"]
        for event_reference_index, event_id in enumerate(transition["eventGroupIds"]):
            reference_path = f"$.transitions[{transition_index}].eventGroupIds[{event_reference_index}]"
            if event_id not in event_by_id:
                raise ValueError(f"{reference_path}: 存在しないeventです")
            if transition_id not in event_by_id[event_id]["transitionIds"]:
                raise ValueError(f"{reference_path}: eventとの相互参照が一致しません")

    actual_events_by_signature: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for event in event_by_id.values():
        signature = _event_signature(event)
        actual_events_by_signature.setdefault(signature, []).append(event)
    if set(actual_events_by_signature) != set(expected_events):
        missing = set(expected_events) - set(actual_events_by_signature)
        unexpected = set(actual_events_by_signature) - set(expected_events)
        raise ValueError(f"$.events: event集合がaccepted transition成分と一致しません: missing={missing}, unexpected={unexpected}")
    for signature, expected in expected_events.items():
        actual_candidates = actual_events_by_signature[signature]
        if len(actual_candidates) != 1:
            raise ValueError(f"$.events: accepted transition成分ごとにちょうど1件必要です: {signature}")
        actual = actual_candidates[0]
        actual_path = f"$.events[{event_index_by_id[actual['eventGroupId']]}]"
        if set(actual["transitionIds"]) != expected["transitionIds"]:
            raise ValueError(f"{actual_path}.transitionIds: component edge集合が一致しません")
        if actual["flowCount"] != expected["flowCount"]:
            raise ValueError(f"{actual_path}.flowCount: component edge合計と一致しません")


def _event_signature(event: dict[str, Any]) -> tuple[Any, ...]:
    """Identify an event by its type, timestamp, and endpoint sets independently of its ID."""
    return (
        event["eventType"],
        event["sourceTimestamp"],
        event["targetTimestamp"],
        tuple(sorted(event["sourceCommunityIds"])),
        tuple(sorted(event["targetCommunityIds"])),
    )


def _derive_expected_events(
    timestamps: list[int],
    communities: list[dict[str, Any]],
    transitions: list[dict[str, Any]],
) -> dict[tuple[Any, ...], dict[str, Any]]:
    """Derive the expected events from bipartite components of accepted edges and isolated endpoints."""
    expected: dict[tuple[Any, ...], dict[str, Any]] = {}
    communities_by_timestamp: dict[int, set[str]] = {
        timestamp: {
            community["communityId"] for community in communities if community["timestamp"] == timestamp
        }
        for timestamp in timestamps
    }
    transitions_by_pair: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for transition in transitions:
        pair = (transition["sourceTimestamp"], transition["targetTimestamp"])
        transitions_by_pair.setdefault(pair, []).append(transition)

    for source_timestamp, target_timestamp in zip(timestamps, timestamps[1:]):
        pair_transitions = transitions_by_pair.get((source_timestamp, target_timestamp), [])
        outgoing = {transition["sourceCommunityId"] for transition in pair_transitions}
        incoming = {transition["targetCommunityId"] for transition in pair_transitions}
        unvisited_ids = {transition["transitionId"] for transition in pair_transitions}
        transition_by_id = {transition["transitionId"]: transition for transition in pair_transitions}

        while unvisited_ids:
            pending = [min(unvisited_ids)]
            component_ids: set[str] = set()
            component_sources: set[str] = set()
            component_targets: set[str] = set()
            while pending:
                transition_id = pending.pop()
                if transition_id not in unvisited_ids:
                    continue
                unvisited_ids.remove(transition_id)
                component_ids.add(transition_id)
                transition = transition_by_id[transition_id]
                component_sources.add(transition["sourceCommunityId"])
                component_targets.add(transition["targetCommunityId"])
                for candidate_id in sorted(unvisited_ids):
                    candidate = transition_by_id[candidate_id]
                    if (
                        candidate["sourceCommunityId"] in component_sources
                        or candidate["targetCommunityId"] in component_targets
                    ):
                        pending.append(candidate_id)

            event_type = None
            if len(component_sources) == 1 and len(component_targets) >= 2:
                event_type = "split"
            elif len(component_sources) >= 2 and len(component_targets) == 1:
                event_type = "merge"
            elif len(component_sources) >= 2 and len(component_targets) >= 2:
                event_type = "complex"
            if event_type is not None:
                signature = (
                    event_type, source_timestamp, target_timestamp,
                    tuple(sorted(component_sources)), tuple(sorted(component_targets)),
                )
                expected[signature] = {
                    "transitionIds": component_ids,
                    "flowCount": sum(transition_by_id[item]["overlapCount"] for item in component_ids),
                }

        for source_id in sorted(communities_by_timestamp[source_timestamp] - outgoing):
            signature = ("death", source_timestamp, target_timestamp, (source_id,), ())
            expected[signature] = {"transitionIds": set(), "flowCount": 0}
        for target_id in sorted(communities_by_timestamp[target_timestamp] - incoming):
            signature = ("birth", source_timestamp, target_timestamp, (), (target_id,))
            expected[signature] = {"transitionIds": set(), "flowCount": 0}
    return expected


def _validate_exact_integer_fields(value: Any, path: str = "$") -> None:
    """Require JSON integers for timestamps, counts, sizes, and flows."""
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            requires_integer = (
                key == "size"
                or key == "timestamp"
                or key == "flowCount"
                or key.endswith("Timestamp")
                or key.endswith("Count")
            )
            if requires_integer and type(child) is not int:
                raise ValueError(f"{child_path}: JSON integerが必要です")
            _validate_exact_integer_fields(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            child_path = f"{path}[{index}]"
            if path == "$.timestamps" and type(child) is not int:
                raise ValueError(f"{child_path}: JSON integerが必要です")
            _validate_exact_integer_fields(child, child_path)


def _validate_schema(transition_graph: dict[str, Any]) -> None:
    with SCHEMA_PATH.open("r", encoding="utf-8") as schema_file:
        schema = json.load(schema_file)
    errors = sorted(Draft202012Validator(schema).iter_errors(transition_graph), key=lambda error: list(error.absolute_path))
    if not errors:
        return
    error = errors[0]
    path = _json_path(error.absolute_path)
    if error.validator == "uniqueItems" and path.endswith("nodeIds"):
        raise ValueError(f"{path}: duplicate nodeIdsがあります")
    if path.endswith("eventType"):
        raise ValueError(f"{path}: 未知eventTypeです: {error.instance}")
    if isinstance(error.instance, float) and not math.isfinite(error.instance):
        raise ValueError(f"{path}: 有限である必要があります")
    if path.endswith("overlapCount") and error.validator == "minimum":
        raise ValueError(f"{path}は負にできません")
    if error.validator in {"minimum", "maximum"} and any(name in path for name in ("Inclusion", "jaccard")):
        raise ValueError(f"{path}は0以上1以下である必要があります")
    if error.validator == "minItems" and path == "$.timestamps":
        raise ValueError("$.timestamps: non-emptyである必要があります")
    if error.validator in {"minimum", "maximum"} and "timestamp" in path.lower():
        raise ValueError(f"{path}: Kotlin Long範囲である必要があります")
    if error.validator == "maximum" and any(name in path for name in ("size", "Count", "minOverlapCount")):
        raise ValueError(f"{path}: Kotlin Int範囲である必要があります")
    if error.validator == "pattern":
        raise ValueError(f"{path}: IDはnonblankである必要があります")
    raise ValueError(f"JSON Schema違反 ({path}): {error.message}")


def _json_path(parts: Any) -> str:
    """Convert a jsonschema path to unambiguous JSONPath."""
    path = "$"
    for part in parts:
        path += f"[{part}]" if isinstance(part, int) else f".{part}"
    return path


def _validate_dynamic_community_ids(
    graph: dict[str, Any],
    community_by_key: dict[tuple[int, str], dict[str, Any]],
) -> None:
    """Replay the producer's greedy ordering to verify inheritance of opaque dynamic IDs."""
    communities = graph["communities"]
    index_by_key = {(item["timestamp"], item["communityId"]): i for i, item in enumerate(communities)}
    by_timestamp: dict[int, list[dict[str, Any]]] = {}
    used_historically: set[str] = set()
    for item in communities:
        by_timestamp.setdefault(item["timestamp"], []).append(item)
    for timestamp_index, timestamp in enumerate(graph["timestamps"]):
        current = by_timestamp.get(timestamp, [])
        seen: set[str] = set()
        for item in current:
            dynamic_id = item["dynamicCommunityId"]
            if dynamic_id in seen:
                index = index_by_key[(timestamp, item["communityId"])]
                raise ValueError(f"$.communities[{index}].dynamicCommunityId: 同一timestampで一意である必要があります")
            seen.add(dynamic_id)
        inherited_targets: set[tuple[int, str]] = set()
        if timestamp_index:
            previous = graph["timestamps"][timestamp_index - 1]
            candidates = [edge for edge in graph["transitions"] if edge["sourceTimestamp"] == previous and edge["targetTimestamp"] == timestamp]
            candidates.sort(key=lambda edge: (-edge["overlapCount"], -edge["sourceInclusion"], -edge["targetInclusion"], -edge["jaccard"], edge["sourceCommunityId"], edge["targetCommunityId"]))
            used_sources: set[tuple[int, str]] = set()
            for edge in candidates:
                source = (previous, edge["sourceCommunityId"]); target = (timestamp, edge["targetCommunityId"])
                if source in used_sources or target in inherited_targets:
                    continue
                used_sources.add(source); inherited_targets.add(target)
                if community_by_key[target]["dynamicCommunityId"] != community_by_key[source]["dynamicCommunityId"]:
                    index = index_by_key[target]
                    raise ValueError(f"$.communities[{index}].dynamicCommunityId: matched targetはsource IDを継承する必要があります")
        for item in current:
            key = (timestamp, item["communityId"])
            if key not in inherited_targets and item["dynamicCommunityId"] in used_historically:
                index = index_by_key[key]
                raise ValueError(f"$.communities[{index}].dynamicCommunityId: unmatched targetの過去ID再利用は禁止です")
        used_historically.update(seen)


def _validate_event_cardinality(event: dict[str, Any], path: str = "$.event") -> None:
    source_count = len(event["sourceCommunityIds"])
    target_count = len(event["targetCommunityIds"])
    transition_count = len(event["transitionIds"])
    flow_count = event["flowCount"]
    cardinality_is_valid = {
        "split": source_count == 1 and target_count >= 2 and transition_count >= 2 and flow_count > 0,
        "merge": source_count >= 2 and target_count == 1 and transition_count >= 2 and flow_count > 0,
        "birth": source_count == 0 and target_count == 1 and transition_count == 0 and flow_count == 0,
        "death": source_count == 1 and target_count == 0 and transition_count == 0 and flow_count == 0,
        "complex": source_count >= 2 and target_count >= 2 and transition_count >= 1 and flow_count > 0,
    }[event["eventType"]]
    if not cardinality_is_valid:
        raise ValueError(f"{path}: event cardinalityがeventTypeと一致しません")
