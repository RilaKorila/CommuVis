package application.usecase

import domain.model.window.WindowManifest

/** Result of precomputing all window layouts. */
data class WindowLayoutExecutionResult(
    val outputRootPath: String,
    val manifest: WindowManifest,
) {
    init {
        require(outputRootPath.isNotBlank()) { "outputRootPath must not be blank" }
    }
}
