package domain.service.evolution

import domain.model.evolution.CommunityKey
import domain.model.evolution.TransitionEdge
import domain.model.evolution.TransitionPolicy
import domain.model.id.NodeId

/** Generate transitions from overlaps between communities at adjacent timestamps that satisfy the policy. */
internal class CommunityTransitionFactory {
    /** Return the transitions between source and target communities that meet the acceptance criteria. */
    fun create(
        sourceCommunities: List<CommunityCandidate>,
        targetCommunities: List<CommunityCandidate>,
        policy: TransitionPolicy,
    ): List<TransitionEdge> {
        val sourceByNode = sourceCommunities.flatMap { community ->
            community.nodeIds.map { it to community.key }
        }.toMap()
        val targetByNode = targetCommunities.flatMap { community ->
            community.nodeIds.map { it to community.key }
        }.toMap()
        val sourceSize = sourceCommunities.associate { it.key to it.size }
        val targetSize = targetCommunities.associate { it.key to it.size }
        val nodesByPair = mutableMapOf<Pair<CommunityKey, CommunityKey>, MutableList<NodeId>>()

        (sourceByNode.keys intersect targetByNode.keys)
            .sortedBy { it.value }
            .forEach { nodeId ->
                val source = requireNotNull(sourceByNode[nodeId])
                val target = requireNotNull(targetByNode[nodeId])
                nodesByPair.getOrPut(source to target) { mutableListOf() }.add(nodeId)
            }

        return nodesByPair.entries
            .map { (pair, nodeIds) -> createEdge(pair.first, pair.second, nodeIds, sourceSize, targetSize) }
            .filter { edge -> policy.accepts(edge) }
            .sortedWith(
                compareBy<TransitionEdge> { it.source.timestamp.value }
                    .thenBy { it.source.communityId.value }
                    .thenBy { it.target.timestamp.value }
                    .thenBy { it.target.communityId.value }
            )
    }

    private fun createEdge(
        source: CommunityKey,
        target: CommunityKey,
        nodeIds: List<NodeId>,
        sourceSize: Map<CommunityKey, Int>,
        targetSize: Map<CommunityKey, Int>,
    ): TransitionEdge {
        val overlapCount = nodeIds.size
        val sourceCommunitySize = requireNotNull(sourceSize[source])
        val targetCommunitySize = requireNotNull(targetSize[target])
        val unionSize = sourceCommunitySize + targetCommunitySize - overlapCount
        return TransitionEdge(
            transitionId = canonicalEvolutionId(
                prefix = "transition",
                fields = listOf(
                    "sourceTimestamp", source.timestamp.value.toString(),
                    "sourceCommunityId", source.communityId.value,
                    "targetTimestamp", target.timestamp.value.toString(),
                    "targetCommunityId", target.communityId.value,
                ),
            ),
            source = source,
            target = target,
            overlapCount = overlapCount,
            sourceInclusion = overlapCount.toDouble() / sourceCommunitySize,
            targetInclusion = overlapCount.toDouble() / targetCommunitySize,
            jaccard = overlapCount.toDouble() / unionSize,
            nodeIds = nodeIds.sortedBy { it.value },
        )
    }

    private fun TransitionPolicy.accepts(edge: TransitionEdge): Boolean =
        edge.overlapCount >= minOverlapCount &&
            (edge.sourceInclusion >= minDirectionalInclusion || edge.targetInclusion >= minDirectionalInclusion) &&
            (minJaccard == null || edge.jaccard >= minJaccard)
}
