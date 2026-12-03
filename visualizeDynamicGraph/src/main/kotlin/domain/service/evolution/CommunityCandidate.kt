package domain.service.evolution

import domain.model.evolution.CommunityKey
import domain.model.id.NodeId

/** Internal representation of a DynamicGraph community for deriving its temporal evolution. */
internal data class CommunityCandidate(
    val key: CommunityKey,
    val nodeIds: List<NodeId>,
    val size: Int,
)
