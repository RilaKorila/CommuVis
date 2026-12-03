package domain.service.evolution

import domain.model.Timestamp
import domain.model.community.CommunityId
import domain.model.evolution.EventGroup
import domain.model.evolution.EventType
import domain.model.evolution.TransitionEdge

/** Generate events from connected components of accepted transitions and isolated endpoints. */
internal class CommunityEventFactory {
    /** Generate split, merge, complex, birth and death events for a pair of adjacent timestamps. */
    fun create(
        sourceTimestamp: Timestamp,
        targetTimestamp: Timestamp,
        sourceCommunities: List<CommunityCandidate>,
        targetCommunities: List<CommunityCandidate>,
        transitions: List<TransitionEdge>,
    ): List<EventGroup> {
        val outgoing = transitions.groupBy { it.source }
        val incoming = transitions.groupBy { it.target }
        val events = mutableListOf<EventGroup>()

        connectedComponents(transitions).forEach { component ->
            val sourceIds = component.map { it.source.communityId }.distinct().sortedBy { it.value }
            val targetIds = component.map { it.target.communityId }.distinct().sortedBy { it.value }
            val eventType = classifyEvent(sourceIds.size, targetIds.size) ?: return@forEach
            events += createEvent(eventType, sourceTimestamp, targetTimestamp, sourceIds, targetIds, component)
        }

        sourceCommunities.sortedBy { it.key.communityId.value }.forEach { source ->
            if (outgoing[source.key].isNullOrEmpty()) {
                events += createEndpointEvent(
                    EventType.DEATH,
                    sourceTimestamp,
                    targetTimestamp,
                    sourceIds = listOf(source.key.communityId),
                    targetIds = emptyList(),
                )
            }
        }
        targetCommunities.sortedBy { it.key.communityId.value }.forEach { target ->
            if (incoming[target.key].isNullOrEmpty()) {
                events += createEndpointEvent(
                    EventType.BIRTH,
                    sourceTimestamp,
                    targetTimestamp,
                    sourceIds = emptyList(),
                    targetIds = listOf(target.key.communityId),
                )
            }
        }
        return events
    }

    private fun createEvent(
        eventType: EventType,
        sourceTimestamp: Timestamp,
        targetTimestamp: Timestamp,
        sourceIds: List<CommunityId>,
        targetIds: List<CommunityId>,
        transitions: Set<TransitionEdge>,
    ): EventGroup = EventGroup(
        eventGroupId = eventId(eventType, sourceTimestamp, targetTimestamp, sourceIds, targetIds),
        eventType = eventType,
        sourceTimestamp = sourceTimestamp,
        targetTimestamp = targetTimestamp,
        sourceCommunityIds = sourceIds,
        targetCommunityIds = targetIds,
        transitionIds = transitions.map { it.transitionId }.sorted(),
        flowCount = transitions.sumOf { it.overlapCount },
    )

    private fun createEndpointEvent(
        eventType: EventType,
        sourceTimestamp: Timestamp,
        targetTimestamp: Timestamp,
        sourceIds: List<CommunityId>,
        targetIds: List<CommunityId>,
    ): EventGroup = EventGroup(
        eventGroupId = eventId(eventType, sourceTimestamp, targetTimestamp, sourceIds, targetIds),
        eventType = eventType,
        sourceTimestamp = sourceTimestamp,
        targetTimestamp = targetTimestamp,
        sourceCommunityIds = sourceIds,
        targetCommunityIds = targetIds,
        transitionIds = emptyList(),
        flowCount = 0,
    )

    private fun eventId(
        type: EventType,
        sourceTimestamp: Timestamp,
        targetTimestamp: Timestamp,
        sourceIds: List<CommunityId>,
        targetIds: List<CommunityId>,
    ): String = canonicalEvolutionId(
        prefix = "event",
        fields = buildList {
            addAll(listOf("eventType", type.serializedName))
            addAll(listOf("sourceTimestamp", sourceTimestamp.value.toString()))
            addAll(listOf("sourceCommunityIdsCount", sourceIds.size.toString()))
            addAll(sourceIds.map { it.value }.sorted())
            addAll(listOf("targetTimestamp", targetTimestamp.value.toString()))
            addAll(listOf("targetCommunityIdsCount", targetIds.size.toString()))
            addAll(targetIds.map { it.value }.sorted())
        },
    )

    /** Partition accepted transitions into bipartite connected components by shared sources or targets. */
    private fun connectedComponents(transitions: List<TransitionEdge>): List<Set<TransitionEdge>> {
        val components = mutableListOf<Set<TransitionEdge>>()
        val unvisited = transitions.toMutableSet()
        while (unvisited.isNotEmpty()) {
            val component = mutableSetOf<TransitionEdge>()
            val pending = ArrayDeque<TransitionEdge>().apply { add(unvisited.minBy { it.transitionId }) }
            while (pending.isNotEmpty()) {
                val edge = pending.removeFirst()
                if (!unvisited.remove(edge)) continue
                component += edge
                unvisited.filterTo(pending) { candidate ->
                    candidate.source == edge.source || candidate.target == edge.target
                }
            }
            components += component
        }
        return components
    }

    /** Classify events by source and target counts. One-to-one continuations are omitted from the event set. */
    private fun classifyEvent(sourceCount: Int, targetCount: Int): EventType? = when {
        sourceCount == 1 && targetCount >= 2 -> EventType.SPLIT
        sourceCount >= 2 && targetCount == 1 -> EventType.MERGE
        sourceCount >= 2 && targetCount >= 2 -> EventType.COMPLEX
        else -> null
    }
}
