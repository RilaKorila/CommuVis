package domain.model

import domain.model.id.NodeId

data class Edge(
    val source: NodeId,
    val target: NodeId,
)
