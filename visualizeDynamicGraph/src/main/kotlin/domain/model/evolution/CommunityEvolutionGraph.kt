package domain.model.evolution

import domain.model.Timestamp

/**
 * A dynamic graph enriched with temporal lineage and event semantics.
 *
 * DynamicGraph validates the observations. This model checks the consistency of
 * the transitions, dynamic community IDs and events derived by the factory.
 */
@ConsistentCopyVisibility
data class CommunityEvolutionGraph internal constructor(
    val timestamps: List<Timestamp>,
    val communities: List<CommunityBlock>,
    val transitions: List<TransitionEdge>,
    val events: List<EventGroup>,
    val transitionPolicy: TransitionPolicy,
) {
    init {
        validateCommunityReferences()
        validateTransitions()
        validateDynamicCommunityIds()
        validateEvents()
    }

    /** Check for duplicate keys and invalid timestamp references in derived communities. */
    private fun validateCommunityReferences() {
        require(communities.map { it.key }.distinct().size == communities.size) {
            "community keys must be unique"
        }
        val declaredTimestamps = timestamps.toSet()
        require(communities.all { it.key.timestamp in declaredTimestamps }) {
            "community timestamp is not declared"
        }
    }

    /**
     * Validate transition references, metrics and consistency with the acceptance policy.
     */
    private fun validateTransitions() {
        val adjacentPairs = timestamps.zipWithNext().toSet()
        val communitiesByKey = communities.associateBy { it.key }

        require(transitions.map { it.transitionId }.distinct().size == transitions.size) {
            "transition IDs must be unique"
        }
        require(transitions.map { it.source to it.target }.distinct().size == transitions.size) {
            "transition endpoint tuples must be unique"
        }
        transitions.forEach { transition ->
            require(transition.source.timestamp to transition.target.timestamp in adjacentPairs) {
                "transition timestamps must be adjacent"
            }
            val source = requireNotNull(communitiesByKey[transition.source]) {
                "transition source community is missing"
            }
            val target = requireNotNull(communitiesByKey[transition.target]) {
                "transition target community is missing"
            }
            val overlap = source.nodeIds.toSet() intersect target.nodeIds.toSet()
            require(overlap == transition.nodeIds.toSet() && overlap.size == transition.overlapCount) {
                "transition flow must equal endpoint node overlap"
            }
            require(transition.sourceInclusion == overlap.size.toDouble() / source.size) {
                "sourceInclusion is inconsistent"
            }
            require(transition.targetInclusion == overlap.size.toDouble() / target.size) {
                "targetInclusion is inconsistent"
            }
            require(transition.jaccard == overlap.size.toDouble() / (source.size + target.size - overlap.size)) {
                "jaccard is inconsistent"
            }
            require(
                transition.overlapCount >= transitionPolicy.minOverlapCount &&
                    (transition.sourceInclusion >= transitionPolicy.minDirectionalInclusion ||
                        transition.targetInclusion >= transitionPolicy.minDirectionalInclusion) &&
                    (transitionPolicy.minJaccard == null || transition.jaccard >= transitionPolicy.minJaccard)
            ) { "transition does not satisfy transitionPolicy" }
        }
    }

    /**
     * Check one-to-one lineage inheritance and prevent reuse of dynamic community IDs.
     */
    private fun validateDynamicCommunityIds() {
        communities.groupBy { it.key.timestamp }.forEach { (_, blocks) ->
            require(blocks.map { it.dynamicCommunityId }.distinct().size == blocks.size) {
                "dynamicCommunityId must be unique at each timestamp"
            }
        }

        val dynamicIdByKey = communities.associate { it.key to it.dynamicCommunityId }
        val usedDynamicIds = mutableSetOf<String>()
        timestamps.forEachIndexed { index, timestamp ->
            val inheritedTargets = mutableSetOf<CommunityKey>()
            if (index > 0) {
                val previous = timestamps[index - 1]
                val usedSources = mutableSetOf<CommunityKey>()
                transitions
                    .filter { it.source.timestamp == previous && it.target.timestamp == timestamp }
                    .sortedWith(transitionPriorityComparator())
                    .forEach { edge ->
                        if (edge.source !in usedSources && edge.target !in inheritedTargets) {
                            require(dynamicIdByKey[edge.target] == dynamicIdByKey[edge.source]) {
                                "matched target must inherit source dynamicCommunityId"
                            }
                            usedSources += edge.source
                            inheritedTargets += edge.target
                        }
                    }
            }
            communities.filter { it.key.timestamp == timestamp }.forEach { block ->
                require(block.key in inheritedTargets || block.dynamicCommunityId !in usedDynamicIds) {
                    "unmatched target must not reuse a historical dynamicCommunityId"
                }
                usedDynamicIds += block.dynamicCommunityId
            }
        }
    }

    /** Validate event references and the completeness of the events derived from accepted transitions. */
    private fun validateEvents() {
        val adjacentPairs = timestamps.zipWithNext().toSet()
        val communitiesByKey = communities.associateBy { it.key }
        val transitionsById = transitions.associateBy { it.transitionId }

        require(events.map { it.eventGroupId }.distinct().size == events.size) { "event IDs must be unique" }
        events.forEach { event ->
            require(event.sourceTimestamp to event.targetTimestamp in adjacentPairs) {
                "event timestamps must be adjacent"
            }
            event.sourceCommunityIds.forEach { communityId ->
                require(CommunityKey(event.sourceTimestamp, communityId) in communitiesByKey) {
                    "event source community is missing"
                }
            }
            event.targetCommunityIds.forEach { communityId ->
                require(CommunityKey(event.targetTimestamp, communityId) in communitiesByKey) {
                    "event target community is missing"
                }
            }
            val referenced = event.transitionIds.map { transitionId ->
                requireNotNull(transitionsById[transitionId]) { "event transition is missing: $transitionId" }
            }
            require(referenced.all {
                it.source.timestamp == event.sourceTimestamp && it.target.timestamp == event.targetTimestamp
            }) { "event transition timestamp pair is inconsistent" }
            require(referenced.sumOf { it.overlapCount } == event.flowCount) {
                "event flowCount is inconsistent"
            }
            if (referenced.isNotEmpty()) {
                require(referenced.map { it.source.communityId }.toSet() == event.sourceCommunityIds.toSet()) {
                    "event source references are inconsistent"
                }
                require(referenced.map { it.target.communityId }.toSet() == event.targetCommunityIds.toSet()) {
                    "event target references are inconsistent"
                }
            }
        }

        val expectedEvents = deriveExpectedEvents()
        val actualEvents = events.associateBy(::eventSignature)
        require(actualEvents.size == events.size && actualEvents.keys == expectedEvents.keys) {
            "event set must exactly match accepted transition components and birth/death endpoints"
        }
        expectedEvents.forEach { (signature, expected) ->
            val actual = requireNotNull(actualEvents[signature])
            require(actual.transitionIds.toSet() == expected.transitionIds && actual.flowCount == expected.flowCount) {
                "event transition component or flowCount is incomplete: ${actual.eventGroupId}"
            }
        }
    }

    /** Reconstruct expected events from connected components of accepted transitions and isolated endpoints. */
    private fun deriveExpectedEvents(): Map<String, ExpectedEvent> {
        val expected = mutableMapOf<String, ExpectedEvent>()
        timestamps.zipWithNext().forEach { (sourceTimestamp, targetTimestamp) ->
            val pairEdges = transitions.filter {
                it.source.timestamp == sourceTimestamp && it.target.timestamp == targetTimestamp
            }
            val outgoing = pairEdges.map { it.source.communityId }.toSet()
            val incoming = pairEdges.map { it.target.communityId }.toSet()

            connectedComponents(pairEdges).forEach { component ->
                val sources = component.map { it.source.communityId }.distinct().sortedBy { it.value }
                val targets = component.map { it.target.communityId }.distinct().sortedBy { it.value }
                val type = classifyEvent(sources.size, targets.size) ?: return@forEach
                val event = EventGroup(
                    eventGroupId = "derived",
                    eventType = type,
                    sourceTimestamp = sourceTimestamp,
                    targetTimestamp = targetTimestamp,
                    sourceCommunityIds = sources,
                    targetCommunityIds = targets,
                    transitionIds = component.map { it.transitionId },
                    flowCount = component.sumOf { it.overlapCount },
                )
                expected[eventSignature(event)] = ExpectedEvent(event.transitionIds.toSet(), event.flowCount)
            }

            communities.filter {
                it.key.timestamp == sourceTimestamp && it.key.communityId !in outgoing
            }.forEach { block ->
                val event = EventGroup(
                    "derived", EventType.DEATH, sourceTimestamp, targetTimestamp,
                    listOf(block.key.communityId), emptyList(), emptyList(), 0,
                )
                expected[eventSignature(event)] = ExpectedEvent(emptySet(), 0)
            }
            communities.filter {
                it.key.timestamp == targetTimestamp && it.key.communityId !in incoming
            }.forEach { block ->
                val event = EventGroup(
                    "derived", EventType.BIRTH, sourceTimestamp, targetTimestamp,
                    emptyList(), listOf(block.key.communityId), emptyList(), 0,
                )
                expected[eventSignature(event)] = ExpectedEvent(emptySet(), 0)
            }
        }
        return expected
    }

    private data class ExpectedEvent(val transitionIds: Set<String>, val flowCount: Int)

}

/** Deterministic transition priority for lineage inheritance. */
private fun transitionPriorityComparator(): Comparator<TransitionEdge> =
    compareByDescending<TransitionEdge> { it.overlapCount }
        .thenByDescending { it.sourceInclusion }
        .thenByDescending { it.targetInclusion }
        .thenByDescending { it.jaccard }
        .thenBy { it.source.communityId.value }
        .thenBy { it.target.communityId.value }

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

private fun eventSignature(event: EventGroup): String = listOf(
    event.eventType.serializedName,
    event.sourceTimestamp.value.toString(),
    event.targetTimestamp.value.toString(),
    event.sourceCommunityIds.map { it.value }.sorted().joinToString("\u0000"),
    event.targetCommunityIds.map { it.value }.sorted().joinToString("\u0000"),
).joinToString("\u0001")
