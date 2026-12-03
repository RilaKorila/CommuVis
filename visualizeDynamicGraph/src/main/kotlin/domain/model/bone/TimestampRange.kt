package domain.model.bone

import domain.model.Timestamp

data class TimestampRange(
    val startTimestamp: Timestamp,
    val endTimestamp: Timestamp,
) {
    init {
        require(startTimestamp.value <= endTimestamp.value) {
            "startTimestamp must be less than or equal to endTimestamp"
        }
    }

    fun contains(timestamp: Timestamp): Boolean =
        timestamp.value in startTimestamp.value..endTimestamp.value
}
