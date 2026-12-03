package infrastructure.repository

import domain.model.layout.LayoutOptimizationMetrics
import domain.model.window.WindowManifest
import domain.model.window.WindowOutputNamespace
import java.nio.file.Files
import java.nio.file.LinkOption
import java.nio.file.Path
import java.nio.file.StandardCopyOption

/** Aggregate and save optimization metrics for each window by Bone mode. */
class LayoutOptimizationMetricsWriter {
    /**
     * Write one CSV for each manifest Bone mode, ordered by window and iteration.
     *
     * [WindowOutputNamespace.optimizationMetricsPath] defines the destination
     * at optimization-metrics/<bone-mode>/layout-optimization-metrics.csv.
     */
    fun write(
        outputRoot: Path,
        manifest: WindowManifest,
        windowLayoutArtifacts: List<WindowLayoutArtifact>,
    ): List<Path> {
        require(!Files.isSymbolicLink(outputRoot)) { "output root must not be a symbolic link: $outputRoot" }
        require(Files.isDirectory(outputRoot, LinkOption.NOFOLLOW_LINKS)) {
            "output root must be an existing directory: $outputRoot"
        }
        val artifactsByKey = windowLayoutArtifacts.associateBy { artifact ->
            artifact.windowId to artifact.boneModeSerializedName
        }
        return manifest.boneModes.map { boneModeSerializedName ->
            val metricsPath = outputRoot.resolve(
                WindowOutputNamespace.optimizationMetricsPath(boneModeSerializedName)
            ).normalize()
            require(metricsPath.startsWith(outputRoot.normalize())) {
                "optimization metrics path must remain below output root"
            }
            createSafeParentDirectories(outputRoot.normalize(), requireNotNull(metricsPath.parent))
            require(!Files.exists(metricsPath, LinkOption.NOFOLLOW_LINKS)) {
                "optimization metrics file already exists and must not be overwritten: $metricsPath"
            }
            val rows = manifest.windows.flatMap { manifestEntry ->
                val artifact = artifactsByKey.getValue(manifestEntry.windowId to boneModeSerializedName)
                require(artifact.layoutOptimizationMetrics.isNotEmpty()) {
                    "optimization metrics must not be empty: ${manifestEntry.windowId.value} $boneModeSerializedName"
                }
                require(artifact.layoutOptimizationMetrics.map(LayoutOptimizationMetrics::iteration) ==
                    (0..artifact.layoutOptimizationMetrics.last().iteration).toList()) {
                    "optimization metrics iterations must start at zero and be contiguous: ${manifestEntry.windowId.value} $boneModeSerializedName"
                }
                artifact.layoutOptimizationMetrics.map { metrics ->
                    csvRow(manifestEntry.windowId.value, metrics)
                }
            }
            writeAtomically(metricsPath, HEADER + rows.joinToString(separator = "", postfix = "") { "$it\n" })
            metricsPath
        }
    }

    private fun csvRow(windowId: String, metrics: LayoutOptimizationMetrics): String = listOf(
        windowId,
        metrics.iteration.toString(),
        metrics.stress.toString(),
        metrics.crossingLoss.toString(),
        metrics.overlapPenalty.toString(),
        metrics.angularLoss.toString(),
        metrics.edgeLengthDeviation.toString(),
        metrics.transitionDisplacement.toString(),
        metrics.totalLoss.toString(),
    ).joinToString(separator = ",")

    private fun writeAtomically(targetPath: Path, content: String) {
        val temporaryPath = Files.createTempFile(targetPath.parent, ".layout-optimization-metrics-", ".tmp")
        try {
            Files.writeString(temporaryPath, content)
            Files.move(
                temporaryPath,
                targetPath,
                StandardCopyOption.ATOMIC_MOVE,
            )
        } finally {
            Files.deleteIfExists(temporaryPath)
        }
    }

    private fun createSafeParentDirectories(outputRoot: Path, targetParent: Path) {
        var currentDirectory = outputRoot
        outputRoot.relativize(targetParent).forEach { segment ->
            currentDirectory = currentDirectory.resolve(segment)
            if (Files.exists(currentDirectory, LinkOption.NOFOLLOW_LINKS)) {
                require(!Files.isSymbolicLink(currentDirectory)) {
                    "optimization metrics path must not contain a symbolic link: $currentDirectory"
                }
                require(Files.isDirectory(currentDirectory, LinkOption.NOFOLLOW_LINKS)) {
                    "optimization metrics parent must be a directory: $currentDirectory"
                }
            } else {
                Files.createDirectory(currentDirectory)
            }
        }
    }

    private companion object {
        const val HEADER =
            "window_id,iteration,stress,crossing_loss,overlap_penalty,angular_loss," +
                "edge_length_deviation,transition_displacement,total_loss\n"
    }
}
