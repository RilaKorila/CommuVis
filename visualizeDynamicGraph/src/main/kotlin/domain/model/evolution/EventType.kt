package domain.model.evolution

/** Type of temporal community evolution event. */
enum class EventType(val serializedName: String) {
    SPLIT("split"),
    MERGE("merge"),
    BIRTH("birth"),
    DEATH("death"),
    COMPLEX("complex"),
}
