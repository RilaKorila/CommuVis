package domain.service.window

import domain.model.DynamicGraph
import domain.model.GraphSnapshot
import domain.model.Timestamp
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.collections.shouldContainExactly
import io.kotest.matchers.shouldBe

class TemporalLayoutWindowPlannerTest : StringSpec({
    "eventを持たない7 snapshotから幅5・stride 1の全windowを生成する" {
        val graph = dynamicGraphWithTimestamps(0L, 1L, 2L, 3L, 4L, 5L, 6L)

        val windows = TemporalLayoutWindowPlanner().plan(graph.timestamps)

        windows.map { it.startIndex } shouldContainExactly listOf(0, 1, 2)
        windows.map { window -> window.timestamps.map(Timestamp::value) } shouldContainExactly listOf(
            listOf(0L, 1L, 2L, 3L, 4L),
            listOf(1L, 2L, 3L, 4L, 5L),
            listOf(2L, 3L, 4L, 5L, 6L),
        )
        windows.map { it.windowId.value } shouldContainExactly listOf(
            "window-index-0__range-0-4",
            "window-index-1__range-1-5",
            "window-index-2__range-2-6",
        )
    }

    "1〜4 snapshotでは全timestampを含むwindowを1件だけ生成する" {
        (1..4).forEach { timestampCount ->
            val graph = dynamicGraphWithTimestamps(*(0 until timestampCount).map(Int::toLong).toLongArray())

            val windows = TemporalLayoutWindowPlanner().plan(graph.timestamps)

            windows.size shouldBe 1
            windows.single().startIndex shouldBe 0
            windows.single().timestamps shouldContainExactly graph.timestamps
            windows.single().windowId.value shouldBe "window-index-0__range-0-${timestampCount - 1}"
        }
    }

    "ちょうど5 snapshotでは全timestampを含む幅5のwindowを1件生成する" {
        val graph = dynamicGraphWithTimestamps(0L, 1L, 2L, 3L, 4L)

        val windows = TemporalLayoutWindowPlanner().plan(graph.timestamps)

        windows.size shouldBe 1
        windows.single().startIndex shouldBe 0
        windows.single().timestamps shouldContainExactly graph.timestamps
        windows.single().windowId.value shouldBe "window-index-0__range-0-4"
    }

    "window数はsnapshot数に対してmax(1, count - 4)と一致する" {
        (1..8).forEach { timestampCount ->
            val graph = dynamicGraphWithTimestamps(*(0 until timestampCount).map(Int::toLong).toLongArray())

            TemporalLayoutWindowPlanner().plan(graph.timestamps).size shouldBe maxOf(1, timestampCount - 4)
        }
    }

    "非連続timestampをsnapshot index基準でwindow化し、系列端を保持する" {
        val graph = dynamicGraphWithTimestamps(10L, 50L, 55L, 900L, 1200L, 5000L)

        val windows = TemporalLayoutWindowPlanner().plan(graph.timestamps)

        windows.size shouldBe 2
        windows.first().timestamps.map(Timestamp::value) shouldContainExactly listOf(10L, 50L, 55L, 900L, 1200L)
        windows.last().timestamps.map(Timestamp::value) shouldContainExactly listOf(50L, 55L, 900L, 1200L, 5000L)
        windows.last().windowId.value shouldBe "window-index-1__range-50-5000"
    }

    "同じtimestamp列から決定的でfilesystem-safeなwindow IDを生成する" {
        val timestamps = listOf(1L, 3L, 8L, 20L, 21L, 34L).map(::Timestamp)

        val firstPlan = TemporalLayoutWindowPlanner().plan(timestamps)
        val secondPlan = TemporalLayoutWindowPlanner().plan(timestamps)

        firstPlan.map { it.windowId } shouldContainExactly secondPlan.map { it.windowId }
        firstPlan.map { it.windowId.value }.all { it.matches(Regex("[A-Za-z0-9._-]+")) } shouldBe true
    }
})

private fun dynamicGraphWithTimestamps(vararg timestampValues: Long): DynamicGraph {
    val timestamps = timestampValues.map(::Timestamp)
    return DynamicGraph(
        timestamps = timestamps,
        graphByTimestamp = timestamps.associateWith { timestamp ->
            GraphSnapshot(
                timestamp = timestamp,
                communities = emptyList(),
                nodesByMetaNodeIds = emptyMap(),
                nodes = emptyList(),
                edges = emptyList(),
            )
        },
    )
}
