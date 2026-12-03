package domain.service

import domain.model.Bone
import domain.model.DynamicGraph
import domain.model.Timestamp
import domain.model.bone.BoneBoundaryPolicy
import domain.model.bone.BoneExtractionMode
import domain.model.bone.BoneExtractionOptions
import domain.model.bone.BoneSelectionReason
import domain.model.bone.TimestampRange
import domain.model.community.CommunityId
import domain.model.community.MetaEdge
import domain.model.community.MetaNode
import domain.model.id.MetaEdgeId
import domain.model.id.MetaNodeId
import domain.model.evolution.CommunityEvolutionGraph
import domain.model.evolution.CommunityKey
import domain.model.evolution.EventType
import kotlin.math.ln

class ExtractBoneService {
    companion object {
        private const val TOP_RATIO = 0.9
    }

    /** Project temporal relationships onto the Bone using the canonical transition graph. */
    fun execute(
        dynamicGraph: DynamicGraph,
        communityEvolutionGraph: CommunityEvolutionGraph,
    ): Bone {
        if (communityEvolutionGraph.communities.isEmpty()) {
            return Bone(emptyList(), emptyList(), emptyList(), emptyMap())
        }
        return execute(dynamicGraph, communityEvolutionGraph, defaultOverviewOptions(dynamicGraph))
    }

    fun execute(
        dynamicGraph: DynamicGraph,
        communityEvolutionGraph: CommunityEvolutionGraph,
        options: BoneExtractionOptions,
    ): Bone {
        if (communityEvolutionGraph.communities.isEmpty()) {
            return Bone(
                metaNodes = emptyList(),
                structuralMetaEdges = emptyList(),
                transitionMetaEdges = emptyList(),
                scores = emptyMap(),
                extractionOptions = options,
            )
        }
        val dynamicIdByCommunityKey = communityEvolutionGraph.communities.associate { community ->
            community.key to community.dynamicCommunityId
        }
        val communitiesByDynamicId = communityEvolutionGraph.communities
            .filter { community -> options.timestampRange.contains(community.key.timestamp) }
            .groupBy { it.dynamicCommunityId }
        val totalVolumeByDynamicId = communitiesByDynamicId
            .mapValues { (_, communities) -> communities.sumOf { it.size }.toDouble() }
        val protectedEventDynamicIdOccurrences = communityEvolutionGraph.events
            .filter { event ->
                event.eventType in LAYOUT_PRESERVING_EVENT_TYPES &&
                    options.timestampRange.contains(event.sourceTimestamp) &&
                    options.timestampRange.contains(event.targetTimestamp)
            }
            .flatMap { event ->
                event.sourceCommunityIds.map { communityId ->
                    requireNotNull(dynamicIdByCommunityKey[CommunityKey(event.sourceTimestamp, communityId)])
                } + event.targetCommunityIds.map { communityId ->
                    requireNotNull(dynamicIdByCommunityKey[CommunityKey(event.targetTimestamp, communityId)])
                }
            }
        val protectedEventCountByDynamicId = protectedEventDynamicIdOccurrences
            .groupingBy { it }
            .eachCount()
        val selectionScoreByDynamicId = when (options.mode) {
            BoneExtractionMode.OVERVIEW -> totalVolumeByDynamicId
            BoneExtractionMode.LONG_LIVED -> communitiesByDynamicId
                .mapValues { (_, communities) -> communities.map { it.key.timestamp }.distinct().size.toDouble() }
            BoneExtractionMode.EVENT_CENTRIC -> totalVolumeByDynamicId.keys.associateWith { dynamicId ->
                protectedEventCountByDynamicId[dynamicId]?.toDouble() ?: 0.0
            }
        }
        val layoutWeightByDynamicId = totalVolumeByDynamicId
            .mapValues { (_, totalVolume) -> ln(1.0 + totalVolume) }
        val protectedEventDynamicIds = protectedEventDynamicIdOccurrences.toSet()
        val scoreSelectedIds = when (options.mode) {
            BoneExtractionMode.OVERVIEW,
            BoneExtractionMode.LONG_LIVED,
            -> pickSkeleton(
                scores = selectionScoreByDynamicId.mapKeys { CommunityId(it.key) },
                topRatio = options.boneBudget,
            ).map { it.first.value }.toSet()
            BoneExtractionMode.EVENT_CENTRIC -> protectedEventDynamicIds
        }
        val contextualDynamicIds = when (options.mode) {
            BoneExtractionMode.OVERVIEW,
            BoneExtractionMode.LONG_LIVED,
            -> protectedEventDynamicIds
            BoneExtractionMode.EVENT_CENTRIC -> communityEvolutionGraph.transitions
                .filter { transition ->
                    options.timestampRange.contains(transition.source.timestamp) &&
                        options.timestampRange.contains(transition.target.timestamp)
                }
                .flatMap { transition ->
                    val sourceDynamicId = requireNotNull(dynamicIdByCommunityKey[transition.source])
                    val targetDynamicId = requireNotNull(dynamicIdByCommunityKey[transition.target])
                    when {
                        sourceDynamicId in scoreSelectedIds && targetDynamicId !in scoreSelectedIds -> listOf(targetDynamicId)
                        targetDynamicId in scoreSelectedIds && sourceDynamicId !in scoreSelectedIds -> listOf(sourceDynamicId)
                        else -> emptyList()
                    }
                }.toSet()
        }
        val selectedIds = scoreSelectedIds + contextualDynamicIds

        // Aggregate node-level edges in the window into structural MetaEdges between selected dynamic communities.
        val structuralWeights = mutableMapOf<Pair<MetaNodeId, MetaNodeId>, Int>()
        dynamicGraph.timestamps
            .filter(options.timestampRange::contains)
            .sortedBy(Timestamp::value)
            .forEach { timestamp ->
                val snapshot = requireNotNull(dynamicGraph.graphByTimestamp[timestamp]) {
                    "snapshot is missing for timestamp ${timestamp.value}"
                }
                // Index the local community of each node in the snapshot.
                val localCommunityByNode = snapshot.communities.flatMap { community ->
                    community.nodes.map { it.id to community.id }
                }.toMap()
                snapshot.edges.forEach edgeLoop@ { edge ->
                    // Look up the communities of both endpoints. Skip edges with an unassigned endpoint.
                    val sourceCommunity = localCommunityByNode[edge.source] ?: return@edgeLoop
                    val targetCommunity = localCommunityByNode[edge.target] ?: return@edgeLoop
                    // Look up the dynamic community ID that identifies this timestamped local community across snapshots.
                    val sourceDynamicId = dynamicIdByCommunityKey[CommunityKey(timestamp, sourceCommunity)] ?: return@edgeLoop
                    val targetDynamicId = dynamicIdByCommunityKey[CommunityKey(timestamp, targetCommunity)] ?: return@edgeLoop

                    // Skip edges within a dynamic community and edges incident to communities outside the Bone.
                    if (sourceDynamicId == targetDynamicId) return@edgeLoop
                    if (sourceDynamicId !in selectedIds || targetDynamicId !in selectedIds) return@edgeLoop

                    // Order the endpoints by ID and add edge counts across snapshots.
                    val pair = normalizeMetaNodePair(MetaNodeId(sourceDynamicId), MetaNodeId(targetDynamicId))
                    structuralWeights[pair] = (structuralWeights[pair] ?: 0) + 1
                }
            }

        // Aggregate canonical transitions within the window into transition MetaEdges between selected dynamic communities.
        val transitionWeights = mutableMapOf<Pair<MetaNodeId, MetaNodeId>, Int>()
        communityEvolutionGraph.transitions
            // Only consider transitions whose source and target snapshots are both in this window.
            .filter { transition ->
                options.timestampRange.contains(transition.source.timestamp) &&
                    options.timestampRange.contains(transition.target.timestamp)
            }
            .forEach { transition ->
                // Map the local communities at both endpoints to their dynamic community IDs.
                val sourceDynamicId = requireNotNull(dynamicIdByCommunityKey[transition.source])
                val targetDynamicId = requireNotNull(dynamicIdByCommunityKey[transition.target])

                // Skip transitions within a dynamic community and transitions with an endpoint outside the Bone.
                if (sourceDynamicId == targetDynamicId) return@forEach
                if (sourceDynamicId !in selectedIds || targetDynamicId !in selectedIds) return@forEach
                
                // Order the undirected pair and add the number of shared nodes as its weight.
                val pair = normalizeMetaNodePair(MetaNodeId(sourceDynamicId), MetaNodeId(targetDynamicId))
                transitionWeights[pair] = (transitionWeights[pair] ?: 0) + transition.overlapCount
            }

        return Bone(
            metaNodes = selectedIds.sorted().map { dynamicId ->
                MetaNode(MetaNodeId(dynamicId), requireNotNull(layoutWeightByDynamicId[dynamicId]))
            },
            structuralMetaEdges = structuralWeights.toMetaStructuralEdges(),
            transitionMetaEdges = transitionWeights.toMetaTransitionEdges(),
            scores = layoutWeightByDynamicId.mapKeys { CommunityId(it.key) },
            extractionOptions = options,
            selectionReasonsByMetaNodeId = selectedIds.associate { dynamicId ->
                val reasons = buildSet {
                    if (dynamicId in scoreSelectedIds) add(options.scoreSelectionReason)
                    if (dynamicId in contextualDynamicIds) add(options.contextualSelectionReason)
                }
                MetaNodeId(dynamicId) to reasons
            },
            selectionScoresByMetaNodeId = selectedIds.associate { dynamicId ->
                MetaNodeId(dynamicId) to requireNotNull(selectionScoreByDynamicId[dynamicId])
            },
            layoutWeightsByMetaNodeId = selectedIds.associate { dynamicId ->
                MetaNodeId(dynamicId) to requireNotNull(layoutWeightByDynamicId[dynamicId])
            },
        )
    }

    private val BoneExtractionOptions.scoreSelectionReason: BoneSelectionReason
        get() = when (mode) {
            BoneExtractionMode.OVERVIEW -> BoneSelectionReason.OVERVIEW_SCORE
            BoneExtractionMode.LONG_LIVED -> BoneSelectionReason.LIFETIME_SCORE
            BoneExtractionMode.EVENT_CENTRIC -> BoneSelectionReason.EVENT_PARTICIPANT
        }

    private val BoneExtractionOptions.contextualSelectionReason: BoneSelectionReason
        get() = when (mode) {
            BoneExtractionMode.OVERVIEW,
            BoneExtractionMode.LONG_LIVED,
            -> BoneSelectionReason.SPLIT_MERGE_COMPLEX_PROTECTION
            BoneExtractionMode.EVENT_CENTRIC -> BoneSelectionReason.TRANSITION_CONTEXT
        }

    private val LAYOUT_PRESERVING_EVENT_TYPES = setOf(
        EventType.SPLIT,
        EventType.MERGE,
        EventType.COMPLEX,
    )

    private fun defaultOverviewOptions(dynamicGraph: DynamicGraph): BoneExtractionOptions {
        val timestamps = dynamicGraph.timestamps.sortedBy { it.value }
        val firstTimestamp = timestamps.firstOrNull() ?: Timestamp(0)
        val lastTimestamp = timestamps.lastOrNull() ?: firstTimestamp
        return BoneExtractionOptions(
            mode = BoneExtractionMode.OVERVIEW,
            timestampRange = TimestampRange(firstTimestamp, lastTimestamp),
            boneBudget = TOP_RATIO,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )
    }

    private fun Map<Pair<MetaNodeId, MetaNodeId>, Int>.toMetaStructuralEdges(): List<MetaEdge> =
        entries.sortedWith(compareBy({ it.key.first.value }, { it.key.second.value })).map { (pair, weight) ->
            MetaEdge(
                id = MetaEdgeId("structural:${pair.first.value}->${pair.second.value}"),
                source = pair.first,
                target = pair.second,
                weight = weight,
            )
        }

    private fun Map<Pair<MetaNodeId, MetaNodeId>, Int>.toMetaTransitionEdges(): List<MetaEdge> =
        entries.sortedWith(compareBy({ it.key.first.value }, { it.key.second.value })).map { (pair, weight) ->
            MetaEdge(
                id = MetaEdgeId("transition:${pair.first.value}->${pair.second.value}"),
                source = pair.first,
                target = pair.second,
                weight = weight,
            )
        }

    private fun normalizeMetaNodePair(first: MetaNodeId, second: MetaNodeId): Pair<MetaNodeId, MetaNodeId> =
        if (first.value <= second.value) first to second else second to first

    private fun pickSkeleton(
        scores: Map<CommunityId, Double>,
        topRatio: Double,
    ): List<Pair<CommunityId, Double>> {
        if (scores.isEmpty()) return emptyList()
        val sorted = scores.entries
            .sortedWith(compareByDescending<Map.Entry<CommunityId, Double>> { it.value }.thenBy { it.key.value })
            .map { it.key to it.value }
        return sorted.take(maxOf(1, (sorted.size * topRatio).toInt()))
    }
}
