package domain.model.bone

data class BoneExtractionOptions(
    val mode: BoneExtractionMode,
    val timestampRange: TimestampRange,
    val boneBudget: Double,
    val boundaryPolicy: BoneBoundaryPolicy,
) {
    init {
        require(boneBudget > 0.0 && boneBudget <= 1.0) {
            "boneBudget must be greater than 0.0 and less than or equal to 1.0"
        }
    }
}
