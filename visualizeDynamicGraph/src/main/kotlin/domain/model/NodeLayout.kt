package domain.model

import domain.model.id.NodeId
import domain.model.layout.Coordinate

/**
 * The layout coordinates of a node.
 */
data class NodeLayout (
    val id: NodeId,
    val coordinate: Coordinate
)