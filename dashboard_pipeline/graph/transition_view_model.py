from dataclasses import dataclass

import math

from dashboard_pipeline.graph.identity_palette import build_ordered_identity_gradient_color_map


@dataclass(frozen=True, order=True)
class CommunityKey:
    timestamp: int
    community_id: str


@dataclass(frozen=True)
class CommunityViewModel:
    key: CommunityKey
    dynamic_community_id: str
    node_ids: frozenset[str]
    size: int


@dataclass(frozen=True)
class TransitionViewModel:
    transition_id: str
    source: CommunityKey
    target: CommunityKey
    source_dynamic_community_id: str
    target_dynamic_community_id: str
    node_ids: frozenset[str]
    flow_count: int
    event_group_ids: tuple[str, ...]
    event_types: tuple[str, ...]
    source_inclusion: float
    target_inclusion: float
    jaccard: float


@dataclass(frozen=True)
class EventViewModel:
    event_group_id: str
    event_type: str
    source_timestamp: int
    target_timestamp: int
    source_community_ids: tuple[str, ...]
    target_community_ids: tuple[str, ...]
    transition_ids: tuple[str, ...]
    flow_count: int


@dataclass(frozen=True)
class TransitionGraphViewModel:
    timestamps: tuple[int, ...]
    communities: dict[CommunityKey, CommunityViewModel]
    transitions: tuple[TransitionViewModel, ...]
    events: tuple[EventViewModel, ...]
    identity_colors: dict[str, str]


def build_transition_view_model(transition_graph: dict) -> TransitionGraphViewModel:
    """Convert validated canonical JSON to the typed view model shared by the renderers."""
    communities = {
        CommunityKey(int(item["timestamp"]), str(item["communityId"])): CommunityViewModel(
            key=CommunityKey(int(item["timestamp"]), str(item["communityId"])),
            dynamic_community_id=str(item["dynamicCommunityId"]),
            node_ids=frozenset(str(node_id) for node_id in item["nodeIds"]),
            size=int(item["size"]),
        )
        for item in transition_graph["communities"]
    }
    event_type_by_id = {
        str(event["eventGroupId"]): str(event["eventType"])
        for event in transition_graph["events"]
    }
    transitions = tuple(
        _build_transition(item, communities, event_type_by_id)
        for item in transition_graph["transitions"]
    )
    events = tuple(
        EventViewModel(
            event_group_id=str(item["eventGroupId"]),
            event_type=str(item["eventType"]),
            source_timestamp=int(item["sourceTimestamp"]),
            target_timestamp=int(item["targetTimestamp"]),
            source_community_ids=tuple(str(value) for value in item["sourceCommunityIds"]),
            target_community_ids=tuple(str(value) for value in item["targetCommunityIds"]),
            transition_ids=tuple(str(value) for value in item["transitionIds"]),
            flow_count=int(item["flowCount"]),
        )
        for item in transition_graph["events"]
    )
    model = TransitionGraphViewModel(
        timestamps=tuple(int(value) for value in transition_graph["timestamps"]),
        communities=communities,
        transitions=transitions,
        events=events,
        identity_colors={},
    )
    colors = build_ordered_identity_gradient_color_map(
        build_initial_timestamp_identity_order(model)
    )
    return TransitionGraphViewModel(
        timestamps=model.timestamps,
        communities=model.communities,
        transitions=model.transitions,
        events=model.events,
        identity_colors=colors,
    )


def build_initial_timestamp_identity_order(model: TransitionGraphViewModel) -> tuple[str, ...]:
    """Start with the Alluvial View order at the first timestamp and append new identities as they appear."""
    order_by_timestamp = build_event_aware_order_by_timestamp(model)
    ordered_identities: list[str] = []
    seen_identities: set[str] = set()
    for timestamp in model.timestamps:
        for community_key in order_by_timestamp[timestamp]:
            identity = model.communities[community_key].dynamic_community_id
            if identity in seen_identities:
                continue
            seen_identities.add(identity)
            ordered_identities.append(identity)

    all_identities = sorted({
        community.dynamic_community_id
        for community in model.communities.values()
    })
    for identity in all_identities:
        if identity not in seen_identities:
            ordered_identities.append(identity)
    return tuple(ordered_identities)


def build_event_aware_order_by_timestamp(
    model: TransitionGraphViewModel,
) -> dict[int, list[CommunityKey]]:
    """Return the event-aware vertical order shared by Alluvial block rendering and color assignment."""
    order_by_timestamp = _initial_order_by_timestamp(model)
    for _ in range(4):
        for source_timestamp, target_timestamp in zip(model.timestamps, model.timestamps[1:]):
            _improve_order_by_neighbor_barycenter(
                model,
                order_by_timestamp,
                fixed_timestamp=source_timestamp,
                reordered_timestamp=target_timestamp,
                use_incoming_transitions=True,
            )
        for source_timestamp, target_timestamp in reversed(list(zip(model.timestamps, model.timestamps[1:]))):
            _improve_order_by_neighbor_barycenter(
                model,
                order_by_timestamp,
                fixed_timestamp=target_timestamp,
                reordered_timestamp=source_timestamp,
                use_incoming_transitions=False,
            )
    return order_by_timestamp


def _initial_order_by_timestamp(model: TransitionGraphViewModel) -> dict[int, list[CommunityKey]]:
    return {
        timestamp: [community.key for community in sorted(
            _communities_by_timestamp(model, timestamp),
            key=lambda community: (
                community.dynamic_community_id,
                community.key.community_id,
            ),
        )]
        for timestamp in model.timestamps
    }


def _communities_by_timestamp(model: TransitionGraphViewModel, timestamp: int):
    return [
        community
        for community in model.communities.values()
        if community.key.timestamp == timestamp
    ]


def _improve_order_by_neighbor_barycenter(
    model: TransitionGraphViewModel,
    order_by_timestamp: dict[int, list[CommunityKey]],
    *,
    fixed_timestamp: int,
    reordered_timestamp: int,
    use_incoming_transitions: bool,
) -> None:
    fixed_rank_by_key = {
        key: index
        for index, key in enumerate(order_by_timestamp[fixed_timestamp])
    }
    weighted_rank_sum_by_key: dict[CommunityKey, float] = {}
    weight_sum_by_key: dict[CommunityKey, float] = {}
    for transition in model.transitions:
        fixed_key = transition.source if use_incoming_transitions else transition.target
        reordered_key = transition.target if use_incoming_transitions else transition.source
        if fixed_key.timestamp != fixed_timestamp or reordered_key.timestamp != reordered_timestamp:
            continue
        weight = _ordering_weight(transition)
        weighted_rank_sum_by_key[reordered_key] = (
            weighted_rank_sum_by_key.get(reordered_key, 0.0)
            + fixed_rank_by_key[fixed_key] * weight
        )
        weight_sum_by_key[reordered_key] = weight_sum_by_key.get(reordered_key, 0.0) + weight

    current_order = order_by_timestamp[reordered_timestamp]
    stable_rank_by_key = {
        key: index
        for index, key in enumerate(_initial_order_by_timestamp(model)[reordered_timestamp])
    }
    order_by_timestamp[reordered_timestamp] = sorted(
        current_order,
        key=lambda key: (
            _barycenter_score(key, weighted_rank_sum_by_key, weight_sum_by_key),
            stable_rank_by_key[key],
        ),
    )


def _ordering_weight(transition: TransitionViewModel) -> float:
    base_weight = max(1.0, float(transition.flow_count))
    if {"split", "merge"}.intersection(transition.event_types):
        return base_weight * 2.0
    return base_weight


def _barycenter_score(
    key: CommunityKey,
    weighted_rank_sum_by_key: dict[CommunityKey, float],
    weight_sum_by_key: dict[CommunityKey, float],
) -> float:
    weight_sum = weight_sum_by_key.get(key)
    if weight_sum is None or weight_sum == 0:
        return math.inf
    return weighted_rank_sum_by_key[key] / weight_sum


def _build_transition(
    item: dict,
    communities: dict[CommunityKey, CommunityViewModel],
    event_type_by_id: dict[str, str],
) -> TransitionViewModel:
    source = CommunityKey(int(item["sourceTimestamp"]), str(item["sourceCommunityId"]))
    target = CommunityKey(int(item["targetTimestamp"]), str(item["targetCommunityId"]))
    event_group_ids = tuple(str(value) for value in item["eventGroupIds"])
    return TransitionViewModel(
        transition_id=str(item["transitionId"]), source=source, target=target,
        source_dynamic_community_id=communities[source].dynamic_community_id,
        target_dynamic_community_id=communities[target].dynamic_community_id,
        node_ids=frozenset(str(value) for value in item["nodeIds"]),
        flow_count=int(item["overlapCount"]), event_group_ids=event_group_ids,
        event_types=tuple(sorted(event_type_by_id[event_id] for event_id in event_group_ids)),
        source_inclusion=float(item["sourceInclusion"]), target_inclusion=float(item["targetInclusion"]),
        jaccard=float(item["jaccard"]),
    )
