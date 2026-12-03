package infrastructure.serialization

import java.util.Collections

/** Exact JSON object fields shared by the Kotlin writer and the downstream Python loader. */
object SerializedArtifactContract {
    val CANONICAL_GRAPH_FIELDS: List<String> = fields(
        "timestamps",
        "communities",
        "transitions",
        "events",
        "metadata",
    )
    val CANONICAL_COMMUNITY_FIELDS: List<String> = fields(
        "timestamp", "communityId", "dynamicCommunityId", "nodeIds", "size"
    )
    val CANONICAL_TRANSITION_FIELDS: List<String> = fields(
        "transitionId",
        "sourceTimestamp",
        "targetTimestamp",
        "sourceCommunityId",
        "targetCommunityId",
        "overlapCount",
        "sourceInclusion",
        "targetInclusion",
        "jaccard",
        "nodeIds",
        "eventGroupIds",
    )
    val CANONICAL_EVENT_FIELDS: List<String> = fields(
        "eventGroupId",
        "eventType",
        "sourceTimestamp",
        "targetTimestamp",
        "sourceCommunityIds",
        "targetCommunityIds",
        "transitionIds",
        "flowCount",
    )
    val WINDOW_MANIFEST_FIELDS: List<String> = fields("boneModes", "windows")
    val WINDOW_MANIFEST_ENTRY_FIELDS: List<String> = fields(
        "windowId",
        "startIndex",
        "timestamps",
        "containedEventGroupIds",
        "layoutPaths",
    )
    val GRAPH_PROJECTION_FIELDS: List<String> = fields("nodes", "links")
    val GRAPH_PROJECTION_NODE_FIELDS: List<String> = fields(
        "id", "x", "y", "metanodeId", "communityId", "dynamicCommunityId", "eventGroupIds"
    )
    val GRAPH_PROJECTION_LINK_FIELDS: List<String> = fields("id", "source", "target")
    val GLOBAL_LAYOUT_FIELDS: List<String> = fields(
        "metadata",
        "nodes",
        "structural_links",
        "transition_links",
    )
    val GLOBAL_LAYOUT_NODE_FIELDS: List<String> = fields(
        "id",
        "x",
        "y",
        "metanodeId",
        "score",
        "role",
        "selectionReasons",
        "selectionScore",
        "layoutWeight",
    )
    val GLOBAL_LAYOUT_LINK_FIELDS: List<String> = fields("source", "target")

    private fun fields(vararg names: String): List<String> = Collections.unmodifiableList(names.toList())
}
