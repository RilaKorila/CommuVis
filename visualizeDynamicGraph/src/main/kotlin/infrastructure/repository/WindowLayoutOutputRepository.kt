package infrastructure.repository

import domain.model.evolution.CommunityEvolutionGraph
import domain.model.window.WindowId
import domain.model.window.WindowManifest
import domain.model.window.WindowOutputNamespace
import infrastructure.serialization.WindowManifestJsonCodec
import java.nio.file.Files
import java.nio.file.LinkOption
import java.nio.file.Path

/**
 * Persist the canonical root artifact, the window artifacts and the manifest as a bundle.
 *
 * Accept only a missing or empty output root. The writer does not roll back or resume partial runs.
 * After a failure, rerun with an empty output root. The manifest is written last,
 * so an output root without a manifest is incomplete.
 */
class WindowLayoutOutputRepository(
    private val canonicalGraphRepository: CommunityTransitionGraphRepository = CommunityTransitionGraphRepository(),
    private val windowLayoutArtifactRepository: WindowLayoutArtifactRepository = WindowLayoutArtifactRepository(),
    private val windowManifestRepository: WindowManifestRepository = WindowManifestRepository(),
    private val layoutOptimizationMetricsWriter: LayoutOptimizationMetricsWriter = LayoutOptimizationMetricsWriter(),
) {
    fun write(
        canonicalGraph: CommunityEvolutionGraph,
        manifest: WindowManifest,
        windowLayoutArtifacts: List<WindowLayoutArtifact>,
        outputRootPath: String,
    ): WindowLayoutOutputWriteResult {
        require(outputRootPath.isNotBlank()) { "output root path must not be blank" }
        val outputRoot = Path.of(outputRootPath)
        requireEmptyOrMissingOutputRoot(outputRoot)
        validateManifestArtifactCompleteness(manifest, windowLayoutArtifacts)

        val canonicalGraphPath = canonicalGraphRepository.writeCanonicalArtifact(canonicalGraph, outputRoot)
        val artifactByKey = windowLayoutArtifacts.associateBy { artifact ->
            ArtifactKey(artifact.windowId, artifact.boneModeSerializedName)
        }
        val layoutDirectoryPaths = manifest.windows.flatMap { manifestEntry ->
            manifest.boneModes.map { boneModeSerializedName ->
                try {
                    windowLayoutArtifactRepository.write(
                        canonicalGraph = canonicalGraph,
                        manifestEntry = manifestEntry,
                        artifact = artifactByKey.getValue(
                            ArtifactKey(manifestEntry.windowId, boneModeSerializedName)
                        ),
                        outputRoot = outputRoot,
                    )
                } catch (exception: IllegalArgumentException) {
                    throw IllegalArgumentException(
                        "window layout artifact write failed for ${manifestEntry.windowId.value}",
                        exception,
                    )
                } catch (exception: Exception) {
                    throw IllegalStateException(
                        "window layout artifact write failed for ${manifestEntry.windowId.value}",
                        exception,
                    )
                }
            }
        }
        layoutOptimizationMetricsWriter.write(outputRoot, manifest, windowLayoutArtifacts)
        val manifestPath = windowManifestRepository.write(manifest, outputRoot)
        return WindowLayoutOutputWriteResult(
            canonicalGraphPath = canonicalGraphPath,
            manifestPath = manifestPath,
            layoutDirectoryPaths = layoutDirectoryPaths,
        )
    }

    /** Treat a bundle as complete only when its manifest and every declared artifact are present. */
    fun isComplete(outputRootPath: String): Boolean {
        if (outputRootPath.isBlank()) return false
        val outputRoot = Path.of(outputRootPath)
        val manifestPath = outputRoot.resolve(WindowOutputNamespace.MANIFEST_PATH)
        if (
            Files.isSymbolicLink(outputRoot) ||
            !Files.isDirectory(outputRoot, LinkOption.NOFOLLOW_LINKS) ||
            !Files.isRegularFile(manifestPath, LinkOption.NOFOLLOW_LINKS)
        ) {
            return false
        }
        return runCatching {
            val manifest = WindowManifestJsonCodec.decode(Files.readString(manifestPath))
            val requiredArtifactPaths = listOf(WindowOutputNamespace.CANONICAL_GRAPH_PATH) +
                manifest.boneModes.map(WindowOutputNamespace::optimizationMetricsPath) +
                manifest.windows.flatMap { entry ->
                    manifest.boneModes.flatMap { boneModeSerializedName ->
                        WindowOutputNamespace.requiredLayoutArtifactPaths(
                            entry,
                            boneModeSerializedName,
                        )
                    }
                }
            requiredArtifactPaths.all { relativePath ->
                Files.isRegularFile(outputRoot.resolve(relativePath), LinkOption.NOFOLLOW_LINKS)
            }
        }.getOrDefault(false)
    }

    private fun requireEmptyOrMissingOutputRoot(outputRoot: Path) {
        if (!Files.exists(outputRoot, LinkOption.NOFOLLOW_LINKS)) {
            Files.createDirectories(outputRoot)
        }
        require(!Files.isSymbolicLink(outputRoot)) { "output root must not be a symbolic link: $outputRoot" }
        require(Files.isDirectory(outputRoot, LinkOption.NOFOLLOW_LINKS)) {
            "output root must be a directory: $outputRoot"
        }
        Files.newDirectoryStream(outputRoot).use { contents ->
            require(!contents.iterator().hasNext()) {
                "output root must be empty and will not be reused: $outputRoot"
            }
        }
    }

    private fun validateManifestArtifactCompleteness(
        manifest: WindowManifest,
        windowLayoutArtifacts: List<WindowLayoutArtifact>,
    ) {
        val expectedArtifactKeys = manifest.windows.flatMap { entry ->
            manifest.boneModes.map { boneModeSerializedName ->
                ArtifactKey(entry.windowId, boneModeSerializedName)
            }
        }
        val actualArtifactKeys = windowLayoutArtifacts.map { artifact ->
            ArtifactKey(artifact.windowId, artifact.boneModeSerializedName)
        }
        require(actualArtifactKeys.distinct().size == actualArtifactKeys.size) {
            "window artifacts must not contain duplicate window ID and mode pairs"
        }
        require(actualArtifactKeys.toSet() == expectedArtifactKeys.toSet()) {
            "window artifacts must exactly match every manifest window and bone mode"
        }
        manifest.windows.forEach { entry ->
            manifest.boneModes.forEach { boneModeSerializedName ->
                require(
                    entry.layoutPaths[boneModeSerializedName] ==
                        WindowOutputNamespace.layoutDirectory(entry.windowId, boneModeSerializedName)
                ) {
                    "manifest layout path must use the canonical window namespace: ${entry.windowId.value}"
                }
            }
        }
    }

    private data class ArtifactKey(
        val windowId: WindowId,
        val boneModeSerializedName: String,
    )
}

/** Absolute paths of the artifacts written by the bundle repository. */
data class WindowLayoutOutputWriteResult(
    val canonicalGraphPath: Path,
    val manifestPath: Path,
    val layoutDirectoryPaths: List<Path>,
)
