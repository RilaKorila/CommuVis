package domain.model.evolution

import domain.model.Timestamp
import domain.model.community.CommunityId

/** A community event derived from accepted transitions. */
data class EventGroup(
    val eventGroupId: String,
    val eventType: EventType,
    val sourceTimestamp: Timestamp,
    val targetTimestamp: Timestamp,
    val sourceCommunityIds: List<CommunityId>,
    val targetCommunityIds: List<CommunityId>,
    val transitionIds: List<String>,
    val flowCount: Int,
) {
    init {
        require(eventGroupId.isNotBlank()) { "eventGroupId must not be blank" }
        require(sourceTimestamp.value < targetTimestamp.value) { "event must move forward in time" }
        require(sourceCommunityIds.distinct().size == sourceCommunityIds.size) {
            "event source IDs must be unique"
        }
        require(targetCommunityIds.distinct().size == targetCommunityIds.size) {
            "event target IDs must be unique"
        }
        require(transitionIds.distinct().size == transitionIds.size && transitionIds.none { it.isBlank() }) {
            "event transition IDs must be unique and non-blank"
        }
        require(flowCount >= 0) { "event flowCount must not be negative" }
        validateCardinality()
    }

    /** Validate source, target and transition counts for each event type. */
    private fun validateCardinality() {
        when (eventType) {
            EventType.SPLIT -> require(
                sourceCommunityIds.size == 1 && targetCommunityIds.size >= 2 &&
                    transitionIds.size >= 2 && flowCount > 0
            ) { "split cardinality is invalid" }
            EventType.MERGE -> require(
                sourceCommunityIds.size >= 2 && targetCommunityIds.size == 1 &&
                    transitionIds.size >= 2 && flowCount > 0
            ) { "merge cardinality is invalid" }
            EventType.BIRTH -> require(
                sourceCommunityIds.isEmpty() && targetCommunityIds.size == 1 &&
                    transitionIds.isEmpty() && flowCount == 0
            ) { "birth cardinality is invalid" }
            EventType.DEATH -> require(
                sourceCommunityIds.size == 1 && targetCommunityIds.isEmpty() &&
                    transitionIds.isEmpty() && flowCount == 0
            ) { "death cardinality is invalid" }
            EventType.COMPLEX -> require(
                sourceCommunityIds.size >= 2 && targetCommunityIds.size >= 2 &&
                    transitionIds.isNotEmpty() && flowCount > 0
            ) { "complex event cardinality is invalid" }
        }
    }
}
