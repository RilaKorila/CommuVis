package domain.model.evolution

import domain.model.id.NodeId

/** An accepted community transition between adjacent timestamps. */
data class TransitionEdge(
    val transitionId: String,
    val source: CommunityKey,
    val target: CommunityKey,
    val overlapCount: Int,
    val sourceInclusion: Double,
    val targetInclusion: Double,
    val jaccard: Double,
    val nodeIds: List<NodeId>,
) {
    init {
        require(transitionId.isNotBlank()) { "transitionId must not be blank" }
        require(source.timestamp.value < target.timestamp.value) { "transition must move forward in time" }
        require(nodeIds.isNotEmpty() && nodeIds.distinct().size == nodeIds.size) {
            "transition nodeIds must be non-empty and unique"
        }
        require(overlapCount == nodeIds.size) { "overlapCount must equal nodeIds cardinality" }
        listOf(sourceInclusion, targetInclusion, jaccard).forEach { value ->
            require(value.isFinite() && value in 0.0..1.0) {
                "transition ratios must be finite values in [0, 1]"
            }
        }
    }
}
