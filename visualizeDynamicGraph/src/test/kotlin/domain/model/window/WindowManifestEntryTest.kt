package domain.model.window

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe

class WindowManifestEntryTest : StringSpec({
    "timestamp・event ID・mode別pathを保持する" {
        val entry = manifestEntry(
            timestamps = listOf(10, 20, 40),
            eventGroupIds = listOf("event-1", "event-2"),
        )

        entry.timestamps shouldBe listOf(10, 20, 40)
        entry.containedEventGroupIds shouldBe listOf("event-1", "event-2")
        entry.layoutPaths shouldBe mapOf("overview" to "windows/window-0/overview")
    }

    "不正なstart indexとtimestampを拒否する" {
        shouldThrow<IllegalArgumentException> { manifestEntry(startIndex = -1) }
        listOf(
            emptyList(),
            listOf(-1L),
            listOf(1L, 1L),
            listOf(2L, 1L),
            (0L..5L).toList(),
        ).forEach { timestamps ->
            shouldThrow<IllegalArgumentException> { manifestEntry(timestamps = timestamps) }
        }
    }

    "event IDのblank・重複・非辞書順を拒否する" {
        listOf(
            listOf(""),
            listOf("event", "event"),
            listOf("event-z", "event-a"),
        ).forEach { eventGroupIds ->
            shouldThrow<IllegalArgumentException> { manifestEntry(eventGroupIds = eventGroupIds) }
        }
    }

    "layoutPathsの空・未知mode・blank pathを拒否する" {
        listOf(
            emptyMap(),
            mapOf("unknown" to "windows/window-0/unknown"),
            mapOf("overview" to ""),
        ).forEach { layoutPaths ->
            shouldThrow<IllegalArgumentException> { manifestEntry(layoutPaths = layoutPaths) }
        }
    }

    "constructor入力とaccessor経由でentry collectionを変更できない" {
        val inputTimestamps = mutableListOf(0L, 1L)
        val inputEventIds = mutableListOf("event-1")
        val inputPaths = linkedMapOf("overview" to "windows/window-0/overview")
        val entry = manifestEntry(inputTimestamps, inputEventIds, inputPaths)

        inputTimestamps.clear()
        inputEventIds.clear()
        inputPaths.clear()
        shouldThrow<UnsupportedOperationException> {
            @Suppress("UNCHECKED_CAST")
            (entry.timestamps as MutableList<Long>).clear()
        }
        shouldThrow<UnsupportedOperationException> {
            @Suppress("UNCHECKED_CAST")
            (entry.containedEventGroupIds as MutableList<String>).clear()
        }
        shouldThrow<UnsupportedOperationException> {
            @Suppress("UNCHECKED_CAST")
            (entry.layoutPaths as MutableMap<String, String>).clear()
        }

        entry.timestamps shouldBe listOf(0L, 1L)
        entry.containedEventGroupIds shouldBe listOf("event-1")
        entry.layoutPaths shouldBe mapOf("overview" to "windows/window-0/overview")
    }
})

private fun manifestEntry(
    timestamps: List<Long> = listOf(0),
    eventGroupIds: List<String> = emptyList(),
    layoutPaths: Map<String, String> = mapOf("overview" to "windows/window-0/overview"),
    startIndex: Int = 0,
): WindowManifestEntry = WindowManifestEntry(
    windowId = WindowId("window-0"),
    startIndex = startIndex,
    timestamps = timestamps,
    containedEventGroupIds = eventGroupIds,
    layoutPaths = layoutPaths,
)
