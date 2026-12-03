package domain.model.community

import domain.model.id.MetaNodeId

data class MetaNode(
    val id: MetaNodeId,
    val weight: Double,
)
