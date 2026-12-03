package domain.model.community

import domain.model.id.MetaEdgeId
import domain.model.id.MetaNodeId

data class MetaEdge(
    val id: MetaEdgeId,
    val source: MetaNodeId,
    val target: MetaNodeId,
    val weight: Int,
)
