package domain.model

import domain.model.community.CommunityId
import domain.model.community.MetaEdge
import domain.model.community.MetaNode
import domain.model.bone.BoneExtractionOptions
import domain.model.bone.BoneSelectionReason
import domain.model.id.MetaNodeId

/**
 * The Bone of a dynamic graph.
 */
data class Bone(
    val metaNodes: List<MetaNode>,
    val structuralMetaEdges: List<MetaEdge>,
    val transitionMetaEdges: List<MetaEdge>,
    val scores: Map<CommunityId, Double>,
    val extractionOptions: BoneExtractionOptions? = null,
    val selectionReasonsByMetaNodeId: Map<MetaNodeId, Set<BoneSelectionReason>> = emptyMap(),
    val selectionScoresByMetaNodeId: Map<MetaNodeId, Double> = emptyMap(),
    val layoutWeightsByMetaNodeId: Map<MetaNodeId, Double> = emptyMap(),
)
