package domain.service

import domain.model.DynamicGraph
import domain.model.Edge
import domain.model.GraphSnapshot
import domain.model.Node
import domain.model.Timestamp
import domain.model.bone.BoneBoundaryPolicy
import domain.model.bone.BoneElementRole
import domain.model.bone.BoneExtractionMode
import domain.model.bone.BoneExtractionOptions
import domain.model.bone.BoneSelectionReason
import domain.model.bone.TimestampRange
import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.id.MetaEdgeId
import domain.model.id.MetaNodeId
import domain.model.id.NodeId
import domain.model.evolution.CommunityEvolutionGraph
import domain.model.evolution.CommunityKey
import domain.model.evolution.EventType
import domain.model.evolution.TransitionPolicy
import domain.service.evolution.CommunityEvolutionGraphFactory
import io.kotest.core.spec.style.StringSpec
import io.kotest.assertions.throwables.shouldNotThrowAny
import io.kotest.matchers.collections.shouldContain
import io.kotest.matchers.collections.shouldContainExactlyInAnyOrder
import io.kotest.matchers.shouldBe
import kotlin.math.ln

class ExtractBoneServiceTest : StringSpec({
    "Overview optionsはselectionScoreとlayoutWeightを分離してBone metadataへ保持する" {
        val dynamicGraph = dynamicGraphOf(
            snapshot(
                timestamp = 0,
                communities = arrayOf(
                    "large" to listOf("l1", "l2", "l3"),
                    "small" to listOf("s1"),
                ),
            ),
        )
        val communityEvolutionGraph = CommunityEvolutionGraphFactory().create(dynamicGraph)
        val options = BoneExtractionOptions(
            mode = BoneExtractionMode.OVERVIEW,
            timestampRange = TimestampRange(Timestamp(0), Timestamp(0)),
            boneBudget = 1.0,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )

        val bone = ExtractBoneService().execute(dynamicGraph, communityEvolutionGraph, options)

        val dynamicIdByCommunityKey = communityEvolutionGraph.communities.associate { it.key to it.dynamicCommunityId }
        val largeMetaNodeId = MetaNodeId(requireNotNull(dynamicIdByCommunityKey[CommunityKey(Timestamp(0), CommunityId("large"))]))
        val smallMetaNodeId = MetaNodeId(requireNotNull(dynamicIdByCommunityKey[CommunityKey(Timestamp(0), CommunityId("small"))]))

        bone.extractionOptions shouldBe options
        bone.selectionScoresByMetaNodeId[largeMetaNodeId] shouldBe 3.0
        bone.selectionScoresByMetaNodeId[smallMetaNodeId] shouldBe 1.0
        bone.layoutWeightsByMetaNodeId[largeMetaNodeId] shouldBe ln(1.0 + 3.0)
        bone.layoutWeightsByMetaNodeId[smallMetaNodeId] shouldBe ln(1.0 + 1.0)
        bone.metaNodes.single { it.id == largeMetaNodeId }.weight shouldBe ln(1.0 + 3.0)
        bone.selectionReasonsByMetaNodeId[largeMetaNodeId] shouldBe setOf(BoneSelectionReason.OVERVIEW_SCORE)
        BoneElementRole.from(requireNotNull(bone.selectionReasonsByMetaNodeId[largeMetaNodeId])) shouldBe BoneElementRole.SCORED
    }

    "Overview optionsは範囲外event participantを選択してpartial timestamp rangeで失敗しない" {
        val dynamicGraph = dynamicGraphOf(
            snapshot(
                timestamp = 0,
                communities = arrayOf("source" to listOf("n1", "n2")),
            ),
            snapshot(
                timestamp = 1,
                communities = arrayOf(
                    "target-1" to listOf("n1"),
                    "target-2" to listOf("n2"),
                ),
            ),
        )
        val communityEvolutionGraph = CommunityEvolutionGraphFactory().create(dynamicGraph)
        val options = BoneExtractionOptions(
            mode = BoneExtractionMode.OVERVIEW,
            timestampRange = TimestampRange(Timestamp(0), Timestamp(0)),
            boneBudget = 1.0,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )

        val bone = shouldNotThrowAny {
            ExtractBoneService().execute(dynamicGraph, communityEvolutionGraph, options)
        }

        bone.metaNodes.map { it.id.value } shouldBe listOf(
            requireNotNull(
                communityEvolutionGraph.communities.single {
                    it.key == CommunityKey(Timestamp(0), CommunityId("source"))
                }.dynamicCommunityId
            )
        )
    }

    "Long-lived optionsは存在timestamp数をselectionScoreにしlayoutWeightはtotal volume logのままにする" {
        val dynamicGraph = dynamicGraphOf(
            snapshot(
                timestamp = 0,
                communities = arrayOf(
                    "stable" to listOf("a1", "a2"),
                    "large" to listOf("b1", "b2", "b3"),
                ),
            ),
            snapshot(
                timestamp = 1,
                communities = arrayOf(
                    "stable-next" to listOf("a1", "a2"),
                    "large-next" to listOf("b1", "b2", "b3"),
                ),
            ),
        )
        val communityEvolutionGraph = CommunityEvolutionGraphFactory().create(dynamicGraph)
        val options = BoneExtractionOptions(
            mode = BoneExtractionMode.LONG_LIVED,
            timestampRange = TimestampRange(Timestamp(0), Timestamp(1)),
            boneBudget = 1.0,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )

        val bone = ExtractBoneService().execute(dynamicGraph, communityEvolutionGraph, options)
        val stableMetaNodeId = MetaNodeId(
            communityEvolutionGraph.communities.single {
                it.key == CommunityKey(Timestamp(0), CommunityId("stable"))
            }.dynamicCommunityId
        )
        val largeMetaNodeId = MetaNodeId(
            communityEvolutionGraph.communities.single {
                it.key == CommunityKey(Timestamp(0), CommunityId("large"))
            }.dynamicCommunityId
        )

        bone.selectionScoresByMetaNodeId[stableMetaNodeId] shouldBe 2.0
        bone.selectionScoresByMetaNodeId[largeMetaNodeId] shouldBe 2.0
        bone.layoutWeightsByMetaNodeId[stableMetaNodeId] shouldBe ln(1.0 + 4.0)
        bone.layoutWeightsByMetaNodeId[largeMetaNodeId] shouldBe ln(1.0 + 6.0)
        bone.selectionReasonsByMetaNodeId[stableMetaNodeId] shouldBe setOf(BoneSelectionReason.LIFETIME_SCORE)
        bone.selectionReasonsByMetaNodeId[largeMetaNodeId] shouldBe setOf(BoneSelectionReason.LIFETIME_SCORE)
    }

    "Event-centric optionsはsplit merge complex participantをScoredにしbirth deathをBone強制追加しない" {
        val dynamicGraph = canonicalAllEventGraphWithSnapshotStructuralEdges()
        val communityEvolutionGraph = CommunityEvolutionGraphFactory().create(dynamicGraph)
        val options = BoneExtractionOptions(
            mode = BoneExtractionMode.EVENT_CENTRIC,
            timestampRange = TimestampRange(Timestamp(0), Timestamp(1)),
            boneBudget = 1.0,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )
        val dynamicIdByCommunityKey = communityEvolutionGraph.communities.associate { it.key to it.dynamicCommunityId }
        fun EventType.participantDynamicIds(): Set<String> = communityEvolutionGraph.events
            .filter { it.eventType == this }
            .flatMap { event ->
                event.sourceCommunityIds.map { CommunityKey(event.sourceTimestamp, it) } +
                    event.targetCommunityIds.map { CommunityKey(event.targetTimestamp, it) }
            }
            .map { requireNotNull(dynamicIdByCommunityKey[it]) }
            .toSet()
        val structuralEventDynamicIds = setOf(EventType.SPLIT, EventType.MERGE, EventType.COMPLEX)
            .flatMap { it.participantDynamicIds() }
            .toSet()
        val birthDeathDynamicIds = setOf(EventType.BIRTH, EventType.DEATH)
            .flatMap { it.participantDynamicIds() }
            .toSet()

        val bone = ExtractBoneService().execute(dynamicGraph, communityEvolutionGraph, options)

        val selectedDynamicIds = bone.metaNodes.map { it.id.value }.toSet()
        selectedDynamicIds.containsAll(structuralEventDynamicIds) shouldBe true
        selectedDynamicIds.intersect(birthDeathDynamicIds) shouldBe emptySet()
        structuralEventDynamicIds.forEach { dynamicId ->
            bone.selectionReasonsByMetaNodeId[MetaNodeId(dynamicId)] shouldBe setOf(BoneSelectionReason.EVENT_PARTICIPANT)
        }
    }

    "canonical transition graphのdynamic identityとflowをBoneへ投影する" {
        val t0 = Timestamp(0)
        val t1 = Timestamp(1)
        val first = GraphSnapshot(
            timestamp = t0,
            communities = listOf(
                Community(
                    CommunityId("c1"),
                    listOf(Node(NodeId("n1")), Node(NodeId("n2")), Node(NodeId("n3")), Node(NodeId("n4"))),
                )
            ),
            nodesByMetaNodeIds = emptyMap(),
            nodes = emptyList(),
            edges = emptyList(),
        )
        val second = GraphSnapshot(
            timestamp = t1,
            communities = listOf(
                Community(CommunityId("c2"), listOf(Node(NodeId("n1")), Node(NodeId("n2")))),
                Community(CommunityId("c3"), listOf(Node(NodeId("n3")), Node(NodeId("n4")))),
            ),
            nodesByMetaNodeIds = emptyMap(),
            nodes = emptyList(),
            edges = emptyList(),
        )
        val dynamicGraph = DynamicGraph(
            timestamps = listOf(t0, t1),
            graphByTimestamp = mapOf(t0 to first, t1 to second),
        )
        val communityEvolutionGraph = CommunityEvolutionGraphFactory().create(dynamicGraph)

        val bone = ExtractBoneService().execute(dynamicGraph, communityEvolutionGraph)

        bone.transitionMetaEdges.map { it.source.value to it.target.value } shouldContain ("dyn-0" to "dyn-1")
        val transitionMetaEdge = bone.transitionMetaEdges.single {
            it.source.value == "dyn-0" && it.target.value == "dyn-1"
        }
        transitionMetaEdge.id shouldBe MetaEdgeId("transition:dyn-0->dyn-1")
        transitionMetaEdge.weight shouldBe 2
        bone.metaNodes.map { it.id } shouldContain MetaNodeId("dyn-1")
    }

    "snapshot由来のstructural edgeとは分離してcanonicalのsplit merge complex event identityをBoneへ投影する" {
        val dynamicGraph = canonicalAllEventGraphWithSnapshotStructuralEdges()
        val communityEvolutionGraph = CommunityEvolutionGraphFactory().create(dynamicGraph)

        val bone = ExtractBoneService().execute(dynamicGraph, communityEvolutionGraph)

        communityEvolutionGraph.events.map { it.eventType }.toSet() shouldBe EventType.entries.toSet()
        val dynamicIdByCommunityKey = communityEvolutionGraph.communities.associate { it.key to it.dynamicCommunityId }
        val eventDynamicIds = communityEvolutionGraph.events.filter { event ->
            event.eventType in setOf(EventType.SPLIT, EventType.MERGE, EventType.COMPLEX)
        }.flatMap { event ->
            event.sourceCommunityIds.map { CommunityKey(event.sourceTimestamp, it) } +
                event.targetCommunityIds.map { CommunityKey(event.targetTimestamp, it) }
        }.map { requireNotNull(dynamicIdByCommunityKey[it]) }.toSet()
        bone.metaNodes.map { it.id.value }.toSet().containsAll(eventDynamicIds) shouldBe true

        val continuationSourceId = requireNotNull(
            dynamicIdByCommunityKey[CommunityKey(Timestamp(0), CommunityId("continuation-source"))]
        )
        val continuationTargetId = requireNotNull(
            dynamicIdByCommunityKey[CommunityKey(Timestamp(1), CommunityId("continuation-target"))]
        )
        continuationTargetId shouldBe continuationSourceId
        bone.transitionMetaEdges.none { it.source == it.target } shouldBe true

        bone.transitionWeightsByDynamicIdPair() shouldBe
            communityEvolutionGraph.acceptedTransitionWeightsByDynamicIdPair()

        val splitId = requireNotNull(
            dynamicIdByCommunityKey[CommunityKey(Timestamp(0), CommunityId("split-source"))]
        )
        val mergeId = requireNotNull(
            dynamicIdByCommunityKey[CommunityKey(Timestamp(0), CommunityId("merge-source-1"))]
        )
        val structuralSourceId = minOf(splitId, mergeId)
        val structuralTargetId = maxOf(splitId, mergeId)
        bone.structuralMetaEdges.map { edge -> Triple(edge.source.value, edge.target.value, edge.weight) }
            .shouldContainExactlyInAnyOrder(Triple(structuralSourceId, structuralTargetId, 2))
        bone.structuralMetaEdges.single().id shouldBe
            MetaEdgeId("structural:$structuralSourceId->$structuralTargetId")
    }

    "同一snapshot fixtureの弱いoverlap 1 branchはpermissive canonical transitionとBoneだけに現れstrict policyでは双方から消える" {
        val dynamicGraph = weakBranchGraphWithSnapshotStructuralEdge()
        val permissivePolicy = TransitionPolicy(
            minOverlapCount = 1,
            minDirectionalInclusion = 0.0,
            minJaccard = null,
        )
        val strictPolicy = TransitionPolicy(
            minOverlapCount = 2,
            minDirectionalInclusion = 0.0,
            minJaccard = null,
        )
        val permissiveGraph = CommunityEvolutionGraphFactory().create(
            dynamicGraph,
            permissivePolicy,
        )
        val strictGraph = CommunityEvolutionGraphFactory().create(dynamicGraph, strictPolicy)

        val permissiveBone = ExtractBoneService().execute(dynamicGraph, permissiveGraph)
        val strictBone = ExtractBoneService().execute(dynamicGraph, strictGraph)
        val weakSource = CommunityKey(Timestamp(0), CommunityId("source"))
        val weakTarget = CommunityKey(Timestamp(1), CommunityId("weak-branch"))
        val boundaryTarget = CommunityKey(Timestamp(1), CommunityId("main-target"))
        val weakDynamicPair = normalizedDynamicIdPair(
            permissiveGraph.dynamicIdOf(weakSource),
            permissiveGraph.dynamicIdOf(weakTarget),
        )

        strictPolicy.minOverlapCount shouldBe 2
        strictPolicy.minDirectionalInclusion shouldBe 0.0
        strictPolicy.minJaccard shouldBe null
        permissiveGraph.transitions.any { it.source == weakSource && it.target == weakTarget && it.overlapCount == 1 } shouldBe true
        strictGraph.transitions.none { it.source == weakSource && it.target == weakTarget } shouldBe true
        strictGraph.transitions.single { it.source == weakSource && it.target == boundaryTarget }.overlapCount shouldBe 2
        permissiveBone.transitionWeightsByDynamicIdPair()[weakDynamicPair] shouldBe 1
        strictBone.transitionWeightsByDynamicIdPair().containsKey(weakDynamicPair) shouldBe false

        // Both policies aggregate structural edges from the same snapshots, independently of the canonical transition filter.
        permissiveBone.structuralMetaEdges shouldBe strictBone.structuralMetaEdges
        permissiveBone.structuralMetaEdges.single().weight shouldBe 1
    }

    "structural MetaEdgeは同じdynamic pairのwindow外edgeをweightへ含めない" {
        val dynamicGraph = dynamicGraphOf(
            snapshot(
                timestamp = 0,
                communities = arrayOf("a0" to listOf("a1", "a2"), "b0" to listOf("b1", "b2")),
                edges = listOf("a1" to "b1"),
            ),
            snapshot(
                timestamp = 1,
                communities = arrayOf("a1" to listOf("a1", "a2"), "b1" to listOf("b1", "b2")),
                edges = listOf("a2" to "b2"),
            ),
            snapshot(
                timestamp = 2,
                communities = arrayOf("a2" to listOf("a1", "a2"), "b2" to listOf("b1", "b2")),
            ),
            snapshot(
                timestamp = 3,
                communities = arrayOf("a3" to listOf("a1", "a2"), "b3" to listOf("b1", "b2")),
                edges = listOf("a1" to "b1"),
            ),
        )
        val communityEvolutionGraph = CommunityEvolutionGraphFactory().create(dynamicGraph)
        val options = BoneExtractionOptions(
            mode = BoneExtractionMode.OVERVIEW,
            timestampRange = TimestampRange(Timestamp(1), Timestamp(2)),
            boneBudget = 1.0,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )

        val bone = ExtractBoneService().execute(dynamicGraph, communityEvolutionGraph, options)

        bone.structuralMetaEdges.single().weight shouldBe 1
    }

    "transition MetaEdgeはsourceとtargetの両方がwindow内のflowだけをweightへ含める" {
        val dynamicGraph = dynamicGraphOf(
            snapshot(
                timestamp = 0,
                communities = arrayOf("s0" to listOf("a", "b"), "x0" to listOf("c", "d")),
            ),
            snapshot(
                timestamp = 1,
                communities = arrayOf("s1" to listOf("a", "c"), "x1" to listOf("b", "d")),
            ),
            snapshot(
                timestamp = 2,
                communities = arrayOf("s2" to listOf("a", "b"), "x2" to listOf("c", "d")),
            ),
            snapshot(
                timestamp = 3,
                communities = arrayOf("s3" to listOf("a", "c"), "x3" to listOf("b", "d")),
            ),
        )
        val communityEvolutionGraph = CommunityEvolutionGraphFactory().create(
            dynamicGraph,
            TransitionPolicy(minOverlapCount = 1, minDirectionalInclusion = 0.0),
        )
        val options = BoneExtractionOptions(
            mode = BoneExtractionMode.OVERVIEW,
            timestampRange = TimestampRange(Timestamp(1), Timestamp(2)),
            boneBudget = 1.0,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )

        val bone = ExtractBoneService().execute(dynamicGraph, communityEvolutionGraph, options)

        bone.transitionMetaEdges.single().weight shouldBe 2
    }
})

private fun canonicalAllEventGraphWithSnapshotStructuralEdges(): DynamicGraph = dynamicGraphOf(
    snapshot(
        timestamp = 0,
        communities = arrayOf(
            "split-source" to listOf("s1", "s2", "s3", "s4"),
            "merge-source-1" to listOf("m1", "m2"),
            "merge-source-2" to listOf("m3", "m4"),
            "complex-source-1" to listOf("c1", "c2", "c3", "c4"),
            "complex-source-2" to listOf("c5", "c6", "c7", "c8"),
            "continuation-source" to listOf("k1", "k2"),
            "death-source" to listOf("d1", "d2"),
        ),
        edges = listOf("s1" to "m1"),
    ),
    snapshot(
        timestamp = 1,
        communities = arrayOf(
            "split-target-1" to listOf("s1", "s2"),
            "split-target-2" to listOf("s3", "s4"),
            "merge-target" to listOf("m1", "m2", "m3", "m4"),
            "complex-target-1" to listOf("c1", "c2", "c5", "c6"),
            "complex-target-2" to listOf("c3", "c4", "c7", "c8"),
            "continuation-target" to listOf("k1", "k2"),
            "birth-target" to listOf("b1", "b2"),
        ),
        edges = listOf("s1" to "m1"),
    ),
)

private fun weakBranchGraphWithSnapshotStructuralEdge(): DynamicGraph = dynamicGraphOf(
    snapshot(
        timestamp = 0,
        communities = arrayOf(
            "source" to listOf("shared-1", "shared-2", "weak"),
            "structural-neighbor" to listOf("neighbor-1", "neighbor-2"),
        ),
        edges = listOf("shared-1" to "neighbor-1"),
    ),
    snapshot(
        timestamp = 1,
        communities = arrayOf(
            "main-target" to listOf("shared-1", "shared-2"),
            "weak-branch" to listOf("weak"),
            "structural-neighbor-target" to listOf("neighbor-1", "neighbor-2"),
        ),
    ),
)

private fun dynamicGraphOf(vararg snapshots: GraphSnapshot): DynamicGraph {
    val orderedSnapshots = snapshots.sortedBy { it.timestamp.value }
    return DynamicGraph(
        timestamps = orderedSnapshots.map { it.timestamp },
        graphByTimestamp = orderedSnapshots.associateBy { it.timestamp },
    )
}

private fun snapshot(
    timestamp: Long,
    communities: Array<Pair<String, List<String>>>,
    edges: List<Pair<String, String>> = emptyList(),
): GraphSnapshot = GraphSnapshot(
    timestamp = Timestamp(timestamp),
    communities = communities.map { (communityId, nodeIds) ->
        Community(CommunityId(communityId), nodeIds.map { Node(NodeId(it)) })
    },
    nodesByMetaNodeIds = emptyMap(),
    nodes = emptyList(),
    edges = edges.map { (source, target) -> Edge(NodeId(source), NodeId(target)) },
)

private fun CommunityEvolutionGraph.dynamicIdOf(key: CommunityKey): String =
    communities.single { it.key == key }.dynamicCommunityId

private fun CommunityEvolutionGraph.acceptedTransitionWeightsByDynamicIdPair(): Map<Pair<String, String>, Int> {
    val dynamicIdByCommunityKey = communities.associate { it.key to it.dynamicCommunityId }
    return transitions.mapNotNull { transition ->
        val sourceDynamicId = requireNotNull(dynamicIdByCommunityKey[transition.source])
        val targetDynamicId = requireNotNull(dynamicIdByCommunityKey[transition.target])
        if (sourceDynamicId == targetDynamicId) null
        else normalizedDynamicIdPair(sourceDynamicId, targetDynamicId) to transition.overlapCount
    }.groupingBy { it.first }.fold(0) { weight, transition -> weight + transition.second }
}

private fun domain.model.Bone.transitionWeightsByDynamicIdPair(): Map<Pair<String, String>, Int> {
    val edgesByDynamicIdPair = transitionMetaEdges.groupBy { edge ->
        normalizedDynamicIdPair(edge.source.value, edge.target.value)
    }
    edgesByDynamicIdPair.values.forEach { edges -> edges.size shouldBe 1 }
    return edgesByDynamicIdPair.mapValues { (_, edges) -> edges.single().weight }
}

private fun normalizedDynamicIdPair(first: String, second: String): Pair<String, String> =
    if (first <= second) first to second else second to first
