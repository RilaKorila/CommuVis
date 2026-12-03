package domain.service.evolution

import domain.model.DynamicGraph
import domain.model.evolution.CommunityEvolutionGraph
import domain.model.evolution.CommunityBlock
import domain.model.evolution.CommunityKey
import domain.model.evolution.EventGroup
import domain.model.evolution.TransitionEdge
import domain.model.evolution.TransitionPolicy

/**
 * Build a CommunityEvolutionGraph with transitions, lineage IDs and events from a DynamicGraph.
 */
open class CommunityEvolutionGraphFactory {
    private val transitionFactory = CommunityTransitionFactory()
    private val dynamicCommunityIdAssigner = DynamicCommunityIdAssigner()
    private val eventFactory = CommunityEventFactory()

    /**
     * Add transitions, lineage IDs and events to the DynamicGraph.
     */
    open fun create(
        dynamicGraph: DynamicGraph,
        policy: TransitionPolicy = TransitionPolicy(),
    ): CommunityEvolutionGraph {
        val snapshots = dynamicGraph.timestamps.map { timestamp ->
            dynamicGraph.graphByTimestamp.getValue(timestamp)
        }
        val communityCandidates = snapshots.flatMap { snapshot ->
            snapshot.communities.sortedBy { it.id.value }.map { community ->
                CommunityCandidate(
                    key = CommunityKey(snapshot.timestamp, community.id),
                    nodeIds = community.nodes.map { it.id }.sortedBy { it.value },
                    size = community.nodes.size,
                )
            }
        }
        val communitiesByTimestamp = communityCandidates.groupBy { it.key.timestamp }
        val transitions = snapshots.zipWithNext().flatMap { (sourceSnapshot, targetSnapshot) ->
            transitionFactory.create(
                sourceCommunities = communitiesByTimestamp[sourceSnapshot.timestamp].orEmpty(),
                targetCommunities = communitiesByTimestamp[targetSnapshot.timestamp].orEmpty(),
                policy = policy,
            )
        }
        val transitionsByTimestampPair = transitions.groupBy { it.source.timestamp to it.target.timestamp }

        // Events.
        val events = snapshots.zipWithNext().flatMap { (sourceSnapshot, targetSnapshot) ->
            eventFactory.create(
                sourceTimestamp = sourceSnapshot.timestamp,
                targetTimestamp = targetSnapshot.timestamp,
                sourceCommunities = communitiesByTimestamp[sourceSnapshot.timestamp].orEmpty(),
                targetCommunities = communitiesByTimestamp[targetSnapshot.timestamp].orEmpty(),
                transitions = transitionsByTimestampPair[sourceSnapshot.timestamp to targetSnapshot.timestamp].orEmpty(),
            )
        }

        return CommunityEvolutionGraph(
            timestamps = dynamicGraph.timestamps,
            communities = dynamicCommunityIdAssigner.assign(
                timestamps = dynamicGraph.timestamps,
                communitiesByTimestamp = communitiesByTimestamp,
                transitionsByTimestampPair = transitionsByTimestampPair,
            ),
            transitions = transitions,
            events = events,
            transitionPolicy = policy,
        )
    }

    /**
     * Internal entry point for restoring saved canonical artifacts without recomputing them.
     * Use the public [create] entry point for normal generation.
     */
    @JvmSynthetic
    internal fun restoreCanonical(
        dynamicGraph: DynamicGraph,
        communities: List<CommunityBlock>,
        transitions: List<TransitionEdge>,
        events: List<EventGroup>,
        policy: TransitionPolicy,
    ): CommunityEvolutionGraph = CommunityEvolutionGraph(
        timestamps = dynamicGraph.timestamps,
        communities = communities,
        transitions = transitions,
        events = events,
        transitionPolicy = policy,
    )
}
