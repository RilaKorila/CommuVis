package domain.model.evolution

import domain.model.id.NodeId

/** A community with an identity that persists over time. */
data class CommunityBlock(
    val key: CommunityKey,
    val nodeIds: List<NodeId>,
    val size: Int,
    val dynamicCommunityId: String,
) {
    init {
        require(size == nodeIds.size) { "community size must equal nodeIds cardinality" }
        require(dynamicCommunityId.isNotBlank()) { "dynamicCommunityId must not be blank" }
    }
}
