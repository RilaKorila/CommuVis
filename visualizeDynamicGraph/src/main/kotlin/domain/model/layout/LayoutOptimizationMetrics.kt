package domain.model.layout

/** Global Layout metrics measured at one iteration of gradient descent. */
data class LayoutOptimizationMetrics(
    val iteration: Int,
    val stress: Double,
    val crossingLoss: Double,
    val overlapPenalty: Double,
    val angularLoss: Double,
    val edgeLengthDeviation: Double,
    val transitionDisplacement: Double,
    val totalLoss: Double,
) {
    init {
        require(iteration >= 0) { "iteration must not be negative" }
    }
}

/** The optimized layout and metrics for each iteration, including the initial state. */
data class LayoutOptimizationResult(
    val globalLayout: GlobalLayout,
    val metrics: List<LayoutOptimizationMetrics>,
)
