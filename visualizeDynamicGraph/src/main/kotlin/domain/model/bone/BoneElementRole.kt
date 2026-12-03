package domain.model.bone

enum class BoneElementRole {
    SCORED,
    CONTEXTUAL;

    companion object {
        fun from(selectionReasons: Set<BoneSelectionReason>): BoneElementRole =
            if (selectionReasons.any { it.isScoredReason }) SCORED else CONTEXTUAL
    }
}

val BoneSelectionReason.isScoredReason: Boolean
    get() = when (this) {
        BoneSelectionReason.OVERVIEW_SCORE,
        BoneSelectionReason.LIFETIME_SCORE,
        BoneSelectionReason.EVENT_PARTICIPANT,
        -> true
        BoneSelectionReason.SPLIT_MERGE_COMPLEX_PROTECTION,
        BoneSelectionReason.TRANSITION_CONTEXT,
        -> false
    }
