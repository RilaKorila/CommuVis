package domain.service.evolution

import domain.model.DynamicGraph
import domain.model.GraphSnapshot
import domain.model.Node
import domain.model.Timestamp
import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.id.NodeId
import domain.model.evolution.CommunityKey
import domain.model.evolution.EventType
import domain.model.evolution.TransitionPolicy
import io.kotest.assertions.withClue
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.collections.shouldContainExactly
import io.kotest.matchers.shouldBe
import io.kotest.matchers.string.shouldStartWith

class CommunityEvolutionGraphFactoryTest : StringSpec({
    "project defaultは1-node overlapをtransitionにしない" {
        val graph = dynamicGraphOf(
            snapshot(0, "old" to listOf("shared", "a")),
            snapshot(1, "new" to listOf("shared", "b")),
        )

        val actual = CommunityEvolutionGraphFactory().create(graph)

        actual.transitionPolicy shouldBe TransitionPolicy(
            minOverlapCount = 2,
            minDirectionalInclusion = 0.1,
            minJaccard = null,
        )
        actual.transitions shouldContainExactly emptyList()
        actual.events.map { it.eventType } shouldContainExactly listOf(EventType.DEATH, EventType.BIRTH)
    }

    "project defaultは両方向の包含率が弱いcross-flowを除外する" {
        val shared = listOf("shared-1", "shared-2")
        val graph = dynamicGraphOf(
            snapshot(0, "source" to (shared + (1..98).map { "s$it" })),
            snapshot(1, "target" to (shared + (1..98).map { "t$it" })),
        )

        CommunityEvolutionGraphFactory().create(graph).transitions shouldContainExactly emptyList()
    }

    "多数の1-node弱edgeからsplit merge eventを生成しない" {
        val sourceCommunities = (1..20).map { index -> "s$index" to listOf("n$index", "sx$index") }.toTypedArray()
        val targetCommunities = (1..20).map { index -> "t$index" to listOf("n$index", "tx$index") }.toTypedArray()
        val graph = dynamicGraphOf(snapshot(0, *sourceCommunities), snapshot(1, *targetCommunities))

        val actual = CommunityEvolutionGraphFactory().create(graph)

        actual.transitions shouldContainExactly emptyList()
        actual.events.count { it.eventType == EventType.SPLIT || it.eventType == EventType.MERGE } shouldBe 0
    }

    "明示policyではsourceまたはtargetの包含率を使って1-node transitionを保持する" {
        val graph = dynamicGraphOf(
            snapshot(0, "small" to listOf("n1")),
            snapshot(1, "large" to (1..10).map { "n$it" }),
        )

        val actual = CommunityEvolutionGraphFactory().create(
            graph,
            TransitionPolicy(minOverlapCount = 1, minDirectionalInclusion = 0.5),
        )

        actual.transitions.size shouldBe 1
        actual.transitions.single().sourceInclusion shouldBe 1.0
        actual.transitions.single().targetInclusion shouldBe 0.1
        actual.transitions.single().transitionId.shouldStartWith("transition-sha256:")
    }

    "directional inclusionの境界とsource-or-targetをtable drivenで判定する" {
        data class Case(val name: String, val sourceSize: Int, val targetSize: Int, val accepted: Boolean)
        listOf(
            Case("0.1直下", 11, 11, false),
            Case("0.1一致", 10, 11, true),
            Case("0.1直上", 9, 11, true),
            Case("target側だけ一致", 11, 10, true),
        ).forEach { case ->
            val graph = dynamicGraphOf(
                snapshot(0, "source" to (listOf("shared") + (1 until case.sourceSize).map { "s$it" })),
                snapshot(1, "target" to (listOf("shared") + (1 until case.targetSize).map { "t$it" })),
            )

            val transitions = CommunityEvolutionGraphFactory().create(
                graph,
                TransitionPolicy(minOverlapCount = 1, minDirectionalInclusion = 0.1),
            ).transitions

            withClue(case.name) { transitions.isNotEmpty() shouldBe case.accepted }
        }
    }

    "overlapCountの閾値直下・一致・直上を判定する" {
        val graph = dynamicGraphOf(
            snapshot(0, "s1" to listOf("a"), "s2" to listOf("b", "c"), "s3" to listOf("d", "e", "f")),
            snapshot(1, "t1" to listOf("a"), "t2" to listOf("b", "c"), "t3" to listOf("d", "e", "f")),
        )

        val actual = CommunityEvolutionGraphFactory().create(
            graph,
            TransitionPolicy(minOverlapCount = 2, minDirectionalInclusion = 0.0),
        )

        actual.transitions.map { it.overlapCount } shouldContainExactly listOf(2, 3)
    }

    "Jaccardはnullなら低値を採用し数値なら一致・直上を含む境界filterになる" {
        val graph = dynamicGraphOf(
            snapshot(0, "source" to (listOf("shared") + (1..9).map { "s$it" })),
            snapshot(1, "target" to (listOf("shared") + (1..9).map { "t$it" })),
        )
        val exactJaccard = 1.0 / 19.0

        listOf(
            null to true,
            (exactJaccard + 0.0001) to false,
            exactJaccard to true,
            (exactJaccard - 0.0001) to true,
        ).forEach { (minimum, accepted) ->
            val transitions = CommunityEvolutionGraphFactory().create(
                graph,
                TransitionPolicy(minOverlapCount = 1, minDirectionalInclusion = 0.0, minJaccard = minimum),
            ).transitions
            transitions.isNotEmpty() shouldBe accepted
        }
    }

    "同一pairの独立split merge complex 1対1成分を分類し入力順反転でも完全に決定的である" {
        val sourceCommunities = arrayOf(
            "split-source" to listOf("a1", "a2"),
            "merge-source-1" to listOf("b1"),
            "merge-source-2" to listOf("b2"),
            "complex-source-1" to listOf("c1", "c2"),
            "complex-source-2" to listOf("c3", "c4"),
            "continuation-source" to listOf("d1", "d2"),
        )
        val targetCommunities = arrayOf(
            "split-target-1" to listOf("a1"),
            "split-target-2" to listOf("a2"),
            "merge-target" to listOf("b1", "b2"),
            "complex-target-1" to listOf("c1", "c3"),
            "complex-target-2" to listOf("c2", "c4"),
            "continuation-target" to listOf("d1", "d2"),
        )
        val policy = TransitionPolicy(minOverlapCount = 1, minDirectionalInclusion = 0.0)
        val forward = CommunityEvolutionGraphFactory().create(
            dynamicGraphOf(snapshot(0, *sourceCommunities), snapshot(1, *targetCommunities)),
            policy,
        )
        val reversed = CommunityEvolutionGraphFactory().create(
            dynamicGraphOf(snapshot(0, *sourceCommunities.reversedArray()), snapshot(1, *targetCommunities.reversedArray())),
            policy,
        )

        forward.events.map { it.eventType }.toSet() shouldBe setOf(EventType.SPLIT, EventType.MERGE, EventType.COMPLEX)
        forward.events.size shouldBe 3
        forward.transitions.size shouldBe 9
        forward.events shouldBe reversed.events
        forward.transitions shouldBe reversed.transitions
        forward.events.associate { it.eventGroupId to it.flowCount } shouldBe
            reversed.events.associate { it.eventGroupId to it.flowCount }
        val eventGroupIdsByTransition = forward.transitions.associate { transition ->
            transition.transitionId to forward.events.filter { transition.transitionId in it.transitionIds }.map { it.eventGroupId }
        }
        eventGroupIdsByTransition shouldBe reversed.transitions.associate { transition ->
            transition.transitionId to reversed.events.filter { transition.transitionId in it.transitionIds }.map { it.eventGroupId }
        }
    }

    "accepted edge二部グラフのmany-to-many連結成分をcomplexだけに分類する" {
        val graph = dynamicGraphOf(
            snapshot(0, "s1" to listOf("a", "b"), "s2" to listOf("c", "d")),
            snapshot(1, "t1" to listOf("a", "c"), "t2" to listOf("b", "d")),
        )

        val actual = CommunityEvolutionGraphFactory().create(
            graph,
            TransitionPolicy(minOverlapCount = 1, minDirectionalInclusion = 0.0),
        )

        actual.events.map { it.eventType } shouldContainExactly listOf(EventType.COMPLEX)
        actual.events.single().sourceCommunityIds.map { it.value } shouldContainExactly listOf("s1", "s2")
        actual.events.single().targetCommunityIds.map { it.value } shouldContainExactly listOf("t1", "t2")
        actual.events.single().transitionIds.size shouldBe 4
        actual.transitions.all { transition ->
            actual.events.count { transition.transitionId in it.transitionIds } == 1
        } shouldBe true
    }

    "filter後のaccepted edgeだけでeventを再分類し孤立endpointをbirth deathにする" {
        val graph = dynamicGraphOf(
            snapshot(0,
                "s1" to listOf("a1", "a2", "x"),
                "s2" to listOf("b1", "b2", "y"),
            ),
            snapshot(1,
                "t1" to listOf("a1", "a2", "b1", "b2"),
                "t2" to listOf("x", "y"),
            ),
        )

        val before = CommunityEvolutionGraphFactory().create(
            graph,
            TransitionPolicy(minOverlapCount = 1, minDirectionalInclusion = 0.0),
        )
        val after = CommunityEvolutionGraphFactory().create(graph)

        before.events.map { it.eventType } shouldContainExactly listOf(EventType.COMPLEX)
        after.events.map { it.eventType } shouldContainExactly listOf(EventType.MERGE, EventType.BIRTH)
        after.events.none { it.eventType == EventType.SPLIT || it.eventType == EventType.COMPLEX } shouldBe true
    }

    "splitとmergeをcanonical transitionから構築する" {
        val graph = dynamicGraphOf(
            snapshot(0, "c1" to listOf("n1", "n2", "n3", "n4")),
            snapshot(1, "c2" to listOf("n1", "n2"), "c3" to listOf("n3", "n4")),
            snapshot(2, "c4" to listOf("n1", "n2", "n3", "n4")),
        )

        val actual = CommunityEvolutionGraphFactory().create(graph)

        actual.transitions.size shouldBe 4
        actual.events.map { it.eventType } shouldContainExactly listOf(EventType.SPLIT, EventType.MERGE)
        actual.events.all { it.eventGroupId.startsWith("event-sha256:") } shouldBe true
        actual.events[0].flowCount shouldBe 4
        actual.events[1].flowCount shouldBe 4
        actual.communities.associate { it.key to it.dynamicCommunityId } shouldBe mapOf(
            CommunityKey(Timestamp(0), CommunityId("c1")) to "dyn-0",
            CommunityKey(Timestamp(1), CommunityId("c2")) to "dyn-0",
            CommunityKey(Timestamp(1), CommunityId("c3")) to "dyn-1",
            CommunityKey(Timestamp(2), CommunityId("c4")) to "dyn-0",
        )
    }

    "区切り文字を含むcommunity IDでもtransition IDは衝突しない" {
        val graph = dynamicGraphOf(
            snapshot(0, "a->1:b" to listOf("x"), "a" to listOf("y")),
            snapshot(1, "c" to listOf("x"), "b->1:c" to listOf("y")),
        )
        val policy = TransitionPolicy(minOverlapCount = 1, minDirectionalInclusion = 0.0)

        val first = CommunityEvolutionGraphFactory().create(graph, policy)
        val second = CommunityEvolutionGraphFactory().create(graph, policy)

        first.transitions.map { it.transitionId }.toSet().size shouldBe 2
        first.transitions.map { it.transitionId } shouldBe second.transitions.map { it.transitionId }
    }

    "空snapshotをtimestampsに保持する" {
        val empty = snapshot(1)
        val graph = CommunityEvolutionGraphFactory().create(dynamicGraphOf(snapshot(0, "c" to listOf("n")), empty))
        graph.timestamps shouldBe listOf(Timestamp(0), Timestamp(1))
        graph.communities.map { it.key.timestamp }.distinct() shouldBe listOf(Timestamp(0))
    }
})

private fun dynamicGraphOf(vararg snapshots: GraphSnapshot): DynamicGraph {
    val ordered = snapshots.sortedBy { it.timestamp.value }
    return DynamicGraph(ordered.map { it.timestamp }, ordered.associateBy { it.timestamp })
}

private fun snapshot(timestamp: Long, vararg communities: Pair<String, List<String>>): GraphSnapshot {
    val t = Timestamp(timestamp)
    return GraphSnapshot(
        timestamp = t,
        communities = communities.map { (communityId, nodeIds) ->
            Community(CommunityId(communityId), nodeIds.map { Node(NodeId(it)) })
        },
        nodesByMetaNodeIds = emptyMap(),
        nodes = emptyList(),
        edges = emptyList(),
    )
}
