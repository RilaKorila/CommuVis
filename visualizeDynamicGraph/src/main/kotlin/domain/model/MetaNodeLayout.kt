package domain.model

import domain.model.id.MetaNodeId
import domain.model.layout.Coordinate

/**
 * The layout coordinates of a MetaNode.
 */
data class MetaNodeLayout(
    val id: MetaNodeId,
    val coordinate: Coordinate
)