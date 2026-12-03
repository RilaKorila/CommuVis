package domain.model

/**
 * Holds the observed graph snapshots for all timestamps.
 */
data class DynamicGraph(
    val timestamps: List<Timestamp>,
    val graphByTimestamp: Map<Timestamp, GraphSnapshot>,
) {
    /**
     * Validate the correspondence between timestamps and snapshots.
     */
    init {

        // Validate the timestamps.
        require(timestamps.isNotEmpty()) { "timestamps must not be empty" }
        require(timestamps == timestamps.distinct().sortedBy { it.value }) {
            "timestamps must be sorted and unique"
        }
        require(timestamps.all { it.value >= 0 }) {
            "timestamps must be non-negative"
        }
        require(graphByTimestamp.keys == timestamps.toSet()) {
            "graphByTimestamp keys must exactly match timestamps"
        }

        // Validate the snapshots.
        graphByTimestamp.forEach { (timestamp, snapshot) ->
            require(snapshot.timestamp == timestamp) {
                "snapshot timestamp ${snapshot.timestamp.value} does not match key ${timestamp.value}"
            }
        }
    }

    /** Return a window-specific dynamic graph containing the requested snapshots in the requested order. */
    fun slice(selectedTimestamps: List<Timestamp>): DynamicGraph {
        require(selectedTimestamps.isNotEmpty()) { "selectedTimestamps must not be empty" }
        require(selectedTimestamps == selectedTimestamps.distinct().sortedBy(Timestamp::value)) {
            "selectedTimestamps must be sorted and unique"
        }
        require(selectedTimestamps.all(graphByTimestamp::containsKey)) {
            "selectedTimestamps contains an unknown timestamp"
        }
        return DynamicGraph(
            timestamps = selectedTimestamps,
            graphByTimestamp = selectedTimestamps.associateWith(graphByTimestamp::getValue),
        )
    }
}
