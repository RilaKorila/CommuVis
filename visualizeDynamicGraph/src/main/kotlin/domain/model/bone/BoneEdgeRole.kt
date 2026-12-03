package domain.model.bone

enum class BoneEdgeRole {
    SCORED_SCORED,
    SCORED_CONTEXTUAL,
    CONTEXTUAL_CONTEXTUAL;

    companion object {
        fun from(sourceRole: BoneElementRole, targetRole: BoneElementRole): BoneEdgeRole =
            when {
                sourceRole == BoneElementRole.SCORED && targetRole == BoneElementRole.SCORED -> SCORED_SCORED
                sourceRole == BoneElementRole.CONTEXTUAL && targetRole == BoneElementRole.CONTEXTUAL -> CONTEXTUAL_CONTEXTUAL
                else -> SCORED_CONTEXTUAL
            }
    }
}
