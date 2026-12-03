package infrastructure.repository

import domain.model.layout.DynamicGraphLayout
import domain.model.layout.GlobalLayout
import domain.model.layout.LayoutOptimizationMetrics
import domain.model.window.WindowId

/** Reference Layout and Local Layout artifacts for one window and Bone mode. */
data class WindowLayoutArtifact(
    val windowId: WindowId,
    val boneModeSerializedName: String,
    // The field contains the Global Layout used together with the window's DynamicGraphLayout.
    val initialGlobalLayout: GlobalLayout,
    val dynamicGraphLayout: DynamicGraphLayout,
    val layoutOptimizationMetrics: List<LayoutOptimizationMetrics>,
)
