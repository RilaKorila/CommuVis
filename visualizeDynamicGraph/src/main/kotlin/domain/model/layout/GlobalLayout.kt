package domain.model.layout

import domain.model.Bone
import domain.model.MetaNodeLayout
import domain.model.community.MetaEdge
import domain.model.id.MetaNodeId

/**
 * Global Layout of a dynamic graph.
 * Positions the Bone MetaNodes and the MetaEdges that connect them.
 * Use the Bone alone when computing the Global Layout to prevent less important MetaNodes from disturbing it.
 *
 * This model stores abstract MetaNodes and MetaEdges. Individual nodes and edges belong to timestamp layouts.
 */
data class GlobalLayout(
    val coordinates: Map<MetaNodeId, MetaNodeLayout>,
    val edges: List<MetaEdge>,
    val transitionEdges: List<MetaEdge>,
    val bone: Bone
)
