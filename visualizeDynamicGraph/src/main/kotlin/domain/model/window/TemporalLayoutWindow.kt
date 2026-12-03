package domain.model.window

import domain.model.Timestamp
import java.util.Collections

/** A layout window of at most five snapshots, generated independently of events. */
@ConsistentCopyVisibility
data class TemporalLayoutWindow private constructor(
    val windowId: WindowId,
    val startIndex: Int,
    private var timestampSnapshot: List<Timestamp>,
) {
    val timestamps: List<Timestamp>
        get() = timestampSnapshot

    init {
        timestampSnapshot = Collections.unmodifiableList(timestampSnapshot.toList())
        require(startIndex >= 0) { "startIndex must be non-negative" }
        require(timestamps.size in 1..MAXIMUM_SNAPSHOT_COUNT) {
            "temporal layout window must contain between one and five timestamps"
        }
        require(timestamps.all { it.value >= 0 }) {
            "temporal layout window timestamps must be non-negative"
        }
        require(timestamps == timestamps.distinct().sortedBy { it.value }) {
            "temporal layout window timestamps must be unique and ascending"
        }
    }

    companion object {
        operator fun invoke(
            windowId: WindowId,
            startIndex: Int,
            timestamps: List<Timestamp>,
        ): TemporalLayoutWindow = TemporalLayoutWindow(
            windowId = windowId,
            startIndex = startIndex,
            timestampSnapshot = timestamps,
        )

        private const val MAXIMUM_SNAPSHOT_COUNT = 5
    }
}
