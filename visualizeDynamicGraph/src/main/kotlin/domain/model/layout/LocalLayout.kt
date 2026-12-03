package domain.model.layout

import domain.model.Edge
import domain.model.NodeLayout
import domain.model.id.MetaNodeId
import domain.model.id.NodeId

/**
 * Graph layout for one timestamp of a dynamic graph.
 */
data class LocalLayout(
    val nodeLayouts: List<NodeLayout>,
    val metanodeCoordinates: Map<MetaNodeId, Coordinate>,
    val edges: List<Edge>,
    val metanodeIdByNodeId: Map<NodeId, MetaNodeId>
)