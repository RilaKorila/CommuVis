from collections.abc import Mapping
from typing import Any


_REQUIRED_FIELD_ALTERNATIVES_BY_KIND: dict[str, tuple[tuple[str, ...], ...]] = {
    "graph-nodes": (("nodeId", "communityId", "dynamicCommunityId", "eventGroupIds"),),
    "graph-edges": (("sourceNodeId", "targetNodeId"),),
    "alluvial-transition": ((
        "transitionId", "eventGroupIds", "sourceTimestamp", "targetTimestamp",
        "sourceDynamicCommunityId", "targetDynamicCommunityId",
    ),),
    "alluvial-event": ((
        "eventGroupId", "eventType", "sourceTimestamp", "targetTimestamp",
        "sourceCommunityIds", "targetCommunityIds", "transitionIds", "dynamicCommunityIds",
    ),),
    "alluvial-community": (("timestamp", "communityId", "dynamicCommunityId"),),
    "alluvial-timestamp": (("timestamp",),),
    # A Sankey trace contains both nodes and links, so allow both payload forms for its kind.
    "alluvial-sankey": (
        ("timestamp", "communityId", "dynamicCommunityId"),
        ("transitionId", "eventGroupIds", "sourceTimestamp", "targetTimestamp",
         "sourceDynamicCommunityId", "targetDynamicCommunityId"),
    ),
}
_ARRAY_FIELDS = {
    "eventGroupIds", "transitionIds", "sourceCommunityIds", "targetCommunityIds",
    "linkedSourceCommunityIds", "linkedSourceDynamicCommunityIds",
    "linkedTargetCommunityIds", "linkedTargetDynamicCommunityIds", "dynamicCommunityIds",
}
_TIMESTAMP_FIELDS = {"timestamp", "sourceTimestamp", "targetTimestamp", "linkedSourceTimestamp", "linkedTargetTimestamp"}


def build_interaction_payload(kind: str, **named_fields: Any) -> dict[str, Any]:
    """Build lossless object-valued customdata for use across renderers."""
    payload = {"kind": kind, **named_fields}
    validate_interaction_payload(payload, raise_on_error=True)
    return payload


def validate_interaction_payload(payload: object, *, raise_on_error: bool = False) -> bool:
    """Validate known kinds, required fields, and value types without side effects."""
    error = _interaction_payload_error(payload)
    if error is not None and raise_on_error:
        raise ValueError(error)
    return error is None


def _interaction_payload_error(payload: object) -> str | None:
    if not isinstance(payload, Mapping):
        return "interaction payloadはobjectである必要があります"
    kind = payload.get("kind")
    if not isinstance(kind, str) or kind not in _REQUIRED_FIELD_ALTERNATIVES_BY_KIND:
        return "interaction payload.kindが未定義です"
    alternatives = _REQUIRED_FIELD_ALTERNATIVES_BY_KIND[kind]
    required_fields = next(
        (fields for fields in alternatives if all(field in payload for field in fields)),
        None,
    )
    if required_fields is None:
        return f"{kind}の必須fieldが不足しています"
    for field in required_fields:
        value = payload[field]
        if field in _ARRAY_FIELDS:
            if not isinstance(value, (list, tuple)) or any(not isinstance(item, str) for item in value):
                return f"{field}はstring arrayである必要があります"
        elif field in _TIMESTAMP_FIELDS:
            if isinstance(value, bool) or not isinstance(value, int):
                return f"{field}はinteger timestampである必要があります"
        elif not isinstance(value, str) or not value:
            return f"{field}は空でないstringである必要があります"
    return None
