package domain.model.evolution

import domain.model.Timestamp
import domain.model.community.CommunityId
import domain.model.id.NodeId
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.nio.file.Path
import kotlin.io.path.readText

class CommunityEvolutionGraphInvariantTest : StringSpec({
    "transition policyの範囲外値と非有限値を拒否する" {
        listOf<() -> TransitionPolicy>(
            { TransitionPolicy(minOverlapCount = 0) },
            { TransitionPolicy(minDirectionalInclusion = -0.1) },
            { TransitionPolicy(minDirectionalInclusion = 1.1) },
            { TransitionPolicy(minDirectionalInclusion = Double.NaN) },
            { TransitionPolicy(minJaccard = Double.POSITIVE_INFINITY) },
            { TransitionPolicy(minJaccard = -0.1) },
            { TransitionPolicy(minJaccard = 1.1) },
        ).forEach { constructor -> shouldThrow<IllegalArgumentException> { constructor() } }
    }

    "community blockのsize不一致と空dynamic IDを拒否する" {
        val key = CommunityKey(Timestamp(0), CommunityId("c"))
        shouldThrow<IllegalArgumentException> {
            CommunityBlock(key, listOf(NodeId("n")), size = 2, dynamicCommunityId = "dyn")
        }
        shouldThrow<IllegalArgumentException> {
            CommunityBlock(key, listOf(NodeId("n")), size = 1, dynamicCommunityId = " ")
        }
    }

    "transitionの有限値・範囲・flow cardinalityを拒否する" {
        val source = CommunityKey(Timestamp(0), CommunityId("s"))
        val target = CommunityKey(Timestamp(1), CommunityId("t"))
        shouldThrow<IllegalArgumentException> {
            TransitionEdge("id", source, target, 2, Double.NaN, 1.0, 1.0, listOf(NodeId("n")))
        }
        shouldThrow<IllegalArgumentException> {
            TransitionEdge("id", source, target, 2, 1.0, 1.0, 1.0, listOf(NodeId("n")))
        }
    }

    "complex eventはsourceとtargetが各2以上でなければ拒否する" {
        shouldThrow<IllegalArgumentException> {
            EventGroup(
                eventGroupId = "event",
                eventType = EventType.COMPLEX,
                sourceTimestamp = Timestamp(0),
                targetTimestamp = Timestamp(1),
                sourceCommunityIds = listOf(CommunityId("s")),
                targetCommunityIds = listOf(CommunityId("t")),
                transitionIds = listOf("tr"),
                flowCount = 1,
            )
        }
    }

    "schema Python Kotlin共通fixtureのcomplex条件を受理し空transitionとflow zeroを拒否する" {
        val fixture = Json.parseToJsonElement(
            Path.of("..", "spec", "fixtures", "complex-event-contract.json").readText()
        ).jsonObject.getValue("events").jsonArray.single().jsonObject
        val sourceIds = fixture.getValue("sourceCommunityIds").jsonArray.map {
            CommunityId(it.jsonPrimitive.content)
        }
        val targetIds = fixture.getValue("targetCommunityIds").jsonArray.map {
            CommunityId(it.jsonPrimitive.content)
        }
        val transitionIds = fixture.getValue("transitionIds").jsonArray.map { it.jsonPrimitive.content }
        val flowCount = fixture.getValue("flowCount").jsonPrimitive.int

        EventGroup(
            eventGroupId = fixture.getValue("eventGroupId").jsonPrimitive.content,
            eventType = EventType.COMPLEX,
            sourceTimestamp = Timestamp(0),
            targetTimestamp = Timestamp(1),
            sourceCommunityIds = sourceIds,
            targetCommunityIds = targetIds,
            transitionIds = transitionIds,
            flowCount = flowCount,
        )
        shouldThrow<IllegalArgumentException> {
            EventGroup("empty-transition", EventType.COMPLEX, Timestamp(0), Timestamp(1), sourceIds, targetIds, emptyList(), flowCount)
        }
        shouldThrow<IllegalArgumentException> {
            EventGroup("zero-flow", EventType.COMPLEX, Timestamp(0), Timestamp(1), sourceIds, targetIds, transitionIds, 0)
        }
    }

    "graphは不正なcommunity参照とevent flowを拒否する" {
        val sourceKey = CommunityKey(Timestamp(0), CommunityId("s"))
        val targetKey = CommunityKey(Timestamp(1), CommunityId("t"))
        val source = CommunityBlock(sourceKey, listOf(NodeId("n1"), NodeId("n2")), 2, "dyn-0")
        val target = CommunityBlock(targetKey, listOf(NodeId("n1"), NodeId("n2")), 2, "dyn-0")
        val transition = TransitionEdge("tr", sourceKey, targetKey, 2, 1.0, 1.0, 1.0, listOf(NodeId("n1"), NodeId("n2")))

        shouldThrow<IllegalArgumentException> {
            CommunityEvolutionGraph(
                timestamps = listOf(Timestamp(0), Timestamp(1)),
                communities = listOf(source),
                transitions = listOf(transition),
                events = emptyList(),
                transitionPolicy = TransitionPolicy(),
            )
        }
        shouldThrow<IllegalArgumentException> {
            CommunityEvolutionGraph(
                timestamps = listOf(Timestamp(0), Timestamp(1)),
                communities = listOf(source, target),
                transitions = listOf(transition),
                events = listOf(
                    EventGroup(
                        eventGroupId = "event",
                        eventType = EventType.COMPLEX,
                        sourceTimestamp = Timestamp(0),
                        targetTimestamp = Timestamp(1),
                        sourceCommunityIds = listOf(CommunityId("s")),
                        targetCommunityIds = listOf(CommunityId("t")),
                        transitionIds = listOf("tr"),
                        flowCount = 1,
                    )
                ),
                transitionPolicy = TransitionPolicy(),
            )
        }
    }

    "graphは別IDでも重複transition endpointを拒否する" {
        val sourceKey = CommunityKey(Timestamp(0), CommunityId("s"))
        val targetKey = CommunityKey(Timestamp(1), CommunityId("t"))
        val nodes = listOf(NodeId("n1"), NodeId("n2"))
        val source = CommunityBlock(sourceKey, nodes, 2, "opaque-A")
        val target = CommunityBlock(targetKey, nodes, 2, "opaque-A")
        val first = TransitionEdge("first", sourceKey, targetKey, 2, 1.0, 1.0, 1.0, nodes)
        val second = first.copy(transitionId = "second")
        shouldThrow<IllegalArgumentException> {
            CommunityEvolutionGraph(
                timestamps = listOf(Timestamp(0), Timestamp(1)), communities = listOf(source, target),
                transitions = listOf(first, second), events = emptyList(), transitionPolicy = TransitionPolicy(),
            )
        }
    }

    "graphは重複community keyと未宣言timestamp参照を拒否する" {
        val key = CommunityKey(Timestamp(0), CommunityId("c"))
        val first = CommunityBlock(key, listOf(NodeId("n1")), 1, "dyn-0")
        val duplicate = CommunityBlock(key, listOf(NodeId("n2")), 1, "dyn-1")
        shouldThrow<IllegalArgumentException> {
            CommunityEvolutionGraph(
                timestamps = listOf(Timestamp(0)),
                communities = listOf(first, duplicate),
                transitions = emptyList(),
                events = emptyList(),
                transitionPolicy = TransitionPolicy(),
            )
        }

        val orphan = CommunityBlock(
            CommunityKey(Timestamp(1), CommunityId("orphan")),
            listOf(NodeId("n")),
            1,
            "dyn-0",
        )
        shouldThrow<IllegalArgumentException> {
            CommunityEvolutionGraph(
                timestamps = listOf(Timestamp(0)),
                communities = listOf(orphan),
                transitions = emptyList(),
                events = emptyList(),
                transitionPolicy = TransitionPolicy(),
            )
        }
    }

    "graphは同時刻dynamic ID衝突と途切れた過去ID再利用を拒否する" {
        val first = CommunityBlock(CommunityKey(Timestamp(0), CommunityId("a")), listOf(NodeId("a")), 1, "opaque")
        val collision = CommunityBlock(CommunityKey(Timestamp(0), CommunityId("b")), listOf(NodeId("b")), 1, "opaque")
        shouldThrow<IllegalArgumentException> {
            CommunityEvolutionGraph(
                timestamps = listOf(Timestamp(0)), communities = listOf(first, collision), transitions = emptyList(),
                events = emptyList(), transitionPolicy = TransitionPolicy(),
            )
        }
        val reused = CommunityBlock(CommunityKey(Timestamp(2), CommunityId("c")), listOf(NodeId("c")), 1, "opaque")
        shouldThrow<IllegalArgumentException> {
            CommunityEvolutionGraph(
                timestamps = listOf(Timestamp(0), Timestamp(1), Timestamp(2)), communities = listOf(first, reused),
                transitions = emptyList(), events = emptyList(), transitionPolicy = TransitionPolicy(),
            )
        }
    }
})
