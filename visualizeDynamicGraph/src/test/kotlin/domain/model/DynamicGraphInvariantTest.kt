package domain.model

import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.id.NodeId
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe

class DynamicGraphInvariantTest : StringSpec({
    "timestampは空・負数・重複・非昇順を拒否する" {
        val first = snapshot(0, community("c0", "n0"))
        val second = snapshot(1, community("c1", "n1"))
        val negative = snapshot(-1, community("c-1", "n-1"))

        shouldThrow<IllegalArgumentException> { DynamicGraph(emptyList(), emptyMap()) }
        shouldThrow<IllegalArgumentException> {
            DynamicGraph(listOf(negative.timestamp), mapOf(negative.timestamp to negative))
        }
        shouldThrow<IllegalArgumentException> {
            DynamicGraph(listOf(second.timestamp, first.timestamp), mapOf(first.timestamp to first, second.timestamp to second))
        }
        shouldThrow<IllegalArgumentException> {
            DynamicGraph(listOf(first.timestamp, first.timestamp), mapOf(first.timestamp to first))
        }
    }

    "timestamp一覧とsnapshot mapの不一致を拒否する" {
        val first = snapshot(0, community("c0", "n0"))
        val second = snapshot(1, community("c1", "n1"))

        shouldThrow<IllegalArgumentException> {
            DynamicGraph(listOf(first.timestamp, second.timestamp), mapOf(first.timestamp to first))
        }
        shouldThrow<IllegalArgumentException> {
            DynamicGraph(listOf(first.timestamp), mapOf(first.timestamp to first, second.timestamp to second))
        }
        shouldThrow<IllegalArgumentException> {
            DynamicGraph(listOf(first.timestamp), mapOf(first.timestamp to second))
        }
    }

    "communityは空ID・空node・重複nodeを拒否する" {
        shouldThrow<IllegalArgumentException> { community(" ", "n") }
        shouldThrow<IllegalArgumentException> { Community(CommunityId("c"), emptyList()) }
        shouldThrow<IllegalArgumentException> { community("c", "n", "n") }
    }

    "snapshotはcommunity ID重複とnodeの複数community所属を拒否する" {
        shouldThrow<IllegalArgumentException> {
            snapshot(0, community("c", "n1"), community("c", "n2"))
        }
        shouldThrow<IllegalArgumentException> {
            snapshot(0, community("c1", "n"), community("c2", "n"))
        }
    }

    "sliceは指定windowのsnapshotだけを指定順序で保持する" {
        val first = snapshot(0, community("c0", "n0"))
        val second = snapshot(3, community("c3", "n3"))
        val third = snapshot(8, community("c8", "n8"))
        val graph = DynamicGraph(
            timestamps = listOf(first.timestamp, second.timestamp, third.timestamp),
            graphByTimestamp = mapOf(
                first.timestamp to first,
                second.timestamp to second,
                third.timestamp to third,
            ),
        )

        val sliced = graph.slice(listOf(second.timestamp, third.timestamp))

        sliced.timestamps shouldBe listOf(second.timestamp, third.timestamp)
        sliced.graphByTimestamp shouldBe mapOf(second.timestamp to second, third.timestamp to third)
        shouldThrow<IllegalArgumentException> { sliced.slice(listOf(first.timestamp)) }
    }
})

private fun community(id: String, vararg nodeIds: String): Community =
    Community(CommunityId(id), nodeIds.map { Node(NodeId(it)) })

private fun snapshot(timestamp: Long, vararg communities: Community): GraphSnapshot = GraphSnapshot(
    timestamp = Timestamp(timestamp),
    communities = communities.toList(),
    nodesByMetaNodeIds = emptyMap(),
    nodes = emptyList(),
    edges = emptyList(),
)
