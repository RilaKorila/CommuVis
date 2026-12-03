package domain.model.bone

enum class BoneExtractionMode(val serializedName: String) {
    OVERVIEW("overview"),
    LONG_LIVED("long-lived"),
    EVENT_CENTRIC("event-centric"),
}
