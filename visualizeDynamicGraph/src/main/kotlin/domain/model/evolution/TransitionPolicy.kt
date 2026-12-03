package domain.model.evolution

/** Criteria for accepting the overlap between communities as a transition. */
data class TransitionPolicy(
    val minOverlapCount: Int = 2,
    val minDirectionalInclusion: Double = 0.1,
    val minJaccard: Double? = null,
) {
    init {
        require(minOverlapCount >= 1) { "minOverlapCount must be at least 1" }
        require(minDirectionalInclusion.isFinite() && minDirectionalInclusion in 0.0..1.0) {
            "minDirectionalInclusion must be finite and in [0, 1]"
        }
        require(minJaccard == null || minJaccard.isFinite() && minJaccard in 0.0..1.0) {
            "minJaccard must be null or a finite value in [0, 1]"
        }
    }
}
