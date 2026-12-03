package domain.service.window

import domain.model.Timestamp
import domain.model.window.TemporalLayoutWindow
import domain.model.window.WindowId

/** Generate fixed-width layout windows from the snapshot sequence independently of events. */
class TemporalLayoutWindowPlanner {
    fun plan(timestamps: List<Timestamp>): List<TemporalLayoutWindow> {
        require(timestamps.isNotEmpty()) { "timestamps must not be empty" }
        require(timestamps == timestamps.distinct().sortedBy { it.value }) {
            "timestamps must be sorted and unique"
        }
        require(timestamps.all { it.value >= 0 }) { "timestamps must be non-negative" }

        // Near the start of the sequence, make the window start at the first timestamp.
        if (timestamps.size < WINDOW_SIZE) {
            return listOf(createWindow(startIndex = 0, timestamps = timestamps))
        }

        // If taking WINDOW_SIZE snapshots from the selected position would exceed the sequence, end the window at the last timestamp.
        return (0..timestamps.size - WINDOW_SIZE).map { startIndex ->
            createWindow(
                startIndex = startIndex,
                timestamps = timestamps.subList(startIndex, startIndex + WINDOW_SIZE),
            )
        }
    }

    /**
     * Create a TemporalLayoutWindow.
     */
    private fun createWindow(
        startIndex: Int,
        timestamps: List<Timestamp>,
    ): TemporalLayoutWindow {
        val firstTimestamp = timestamps.first().value
        val lastTimestamp = timestamps.last().value
        return TemporalLayoutWindow(
            windowId = WindowId("window-index-${startIndex}__range-$firstTimestamp-$lastTimestamp"),
            startIndex = startIndex,
            timestamps = timestamps,
        )
    }

    private companion object {
        const val WINDOW_SIZE = 5
    }
}
