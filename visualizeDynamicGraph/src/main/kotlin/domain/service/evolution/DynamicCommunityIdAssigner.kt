package domain.service.evolution

import domain.model.Timestamp
import domain.model.evolution.CommunityBlock
import domain.model.evolution.CommunityKey
import domain.model.evolution.TransitionEdge

/** Assign temporal lineage IDs to communities in the priority order of accepted transitions. */
internal class DynamicCommunityIdAssigner {
    /** Choose one-to-one successors in timestamp order and assign fresh IDs to communities without a predecessor. */
    fun assign(
        timestamps: List<Timestamp>,
        communitiesByTimestamp: Map<Timestamp, List<CommunityCandidate>>,
        transitionsByTimestampPair: Map<Pair<Timestamp, Timestamp>, List<TransitionEdge>>,
    ): List<CommunityBlock> {
        val dynamicIdByKey = mutableMapOf<CommunityKey, String>()
        var nextDynamicId = 0
        timestamps.forEachIndexed { timestampIndex, timestamp ->
            val currentCommunities = communitiesByTimestamp[timestamp].orEmpty()
                .sortedBy { it.key.communityId.value }

            if (timestampIndex > 0) {
                val previousTimestamp = timestamps[timestampIndex - 1]
                val usedSources = mutableSetOf<CommunityKey>()
                val usedTargets = mutableSetOf<CommunityKey>()
                transitionsByTimestampPair[previousTimestamp to timestamp].orEmpty()
                    .sortedWith(transitionPriorityComparator())
                    .forEach { transition ->
                        if (transition.source in usedSources || transition.target in usedTargets) return@forEach
                        val inheritedId = dynamicIdByKey[transition.source] ?: return@forEach
                        dynamicIdByKey[transition.target] = inheritedId
                        usedSources += transition.source
                        usedTargets += transition.target
                    }
            }

            currentCommunities.forEach { community ->
                if (community.key !in dynamicIdByKey) {
                    dynamicIdByKey[community.key] = "dyn-${nextDynamicId++}"
                }
            }
        }

        return timestamps.flatMap { timestamp -> communitiesByTimestamp[timestamp].orEmpty() }
            .map { community ->
                CommunityBlock(
                    key = community.key,
                    nodeIds = community.nodeIds,
                    size = community.size,
                    dynamicCommunityId = requireNotNull(dynamicIdByKey[community.key]),
                )
            }
    }

    /** Deterministic transition priority for lineage inheritance. */
    private fun transitionPriorityComparator(): Comparator<TransitionEdge> =
        compareByDescending<TransitionEdge> { it.overlapCount }
            .thenByDescending { it.sourceInclusion }
            .thenByDescending { it.targetInclusion }
            .thenByDescending { it.jaccard }
            .thenBy { it.source.communityId.value }
            .thenBy { it.target.communityId.value }
}
