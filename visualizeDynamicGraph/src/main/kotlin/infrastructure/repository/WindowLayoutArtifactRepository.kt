package infrastructure.repository

import domain.model.Timestamp
import domain.model.evolution.CommunityEvolutionGraph
import domain.model.window.WindowManifestEntry
import domain.model.window.WindowOutputNamespace
import java.nio.file.Files
import java.nio.file.LinkOption
import java.nio.file.Path

/** Write only the window-specific artifacts declared by a manifest entry. */
class WindowLayoutArtifactRepository(
    private val layoutRepository: LayoutRepository = LayoutRepository(),
) {
    fun write(
        canonicalGraph: CommunityEvolutionGraph,
        manifestEntry: WindowManifestEntry,
        artifact: WindowLayoutArtifact,
        outputRoot: Path,
    ): Path {
        require(!Files.isSymbolicLink(outputRoot)) { "output root must not be a symbolic link: $outputRoot" }
        require(Files.isDirectory(outputRoot, LinkOption.NOFOLLOW_LINKS)) {
            "output root must be an existing directory: $outputRoot"
        }
        require(artifact.windowId == manifestEntry.windowId) {
            "window artifact ID does not match manifest entry: ${artifact.windowId.value}"
        }
        val expectedRelativeDirectory = WindowOutputNamespace.layoutDirectory(
            manifestEntry.windowId,
            artifact.boneModeSerializedName,
        )
        require(manifestEntry.layoutPaths[artifact.boneModeSerializedName] == expectedRelativeDirectory) {
            "manifest layout path must use the canonical window namespace: ${manifestEntry.windowId.value}"
        }
        val expectedTimestamps = manifestEntry.timestamps.map(::Timestamp)
        require(artifact.dynamicGraphLayout.localLayoutByTimestamp.keys == expectedTimestamps.toSet()) {
            "window artifact timestamps must exactly match manifest entry: ${manifestEntry.windowId.value}"
        }

        val artifactDirectory = outputRoot.resolve(expectedRelativeDirectory).normalize()
        require(artifactDirectory.startsWith(outputRoot.normalize())) {
            "window artifact path must remain below output root"
        }
        require(!Files.exists(artifactDirectory, LinkOption.NOFOLLOW_LINKS)) {
            "window artifact directory already exists and must not be overwritten: $artifactDirectory"
        }
        createSafeParentDirectories(outputRoot.normalize(), requireNotNull(artifactDirectory.parent))
        Files.createDirectory(artifactDirectory)

        layoutRepository.writeWindowGraphOutputJson(
            dynamicGraphLayout = artifact.dynamicGraphLayout,
            communityEvolutionGraph = canonicalGraph,
            windowTimestamps = expectedTimestamps,
            outputPath = artifactDirectory.toString(),
        )
        layoutRepository.writeWindowGraphOutputJsonForDebugging(
            globalLayout = artifact.initialGlobalLayout,
            outputPath = artifactDirectory.toString(),
            fileName = WindowOutputNamespace.GLOBAL_LAYOUT_BEFORE_FILE_NAME,
        )
        layoutRepository.writeWindowGraphOutputJsonForDebugging(
            globalLayout = artifact.dynamicGraphLayout.globalLayout,
            outputPath = artifactDirectory.toString(),
            fileName = WindowOutputNamespace.GLOBAL_LAYOUT_AFTER_FILE_NAME,
        )
        return artifactDirectory
    }

    private fun createSafeParentDirectories(outputRoot: Path, targetParent: Path) {
        var currentDirectory = outputRoot
        outputRoot.relativize(targetParent).forEach { segment ->
            currentDirectory = currentDirectory.resolve(segment)
            if (Files.exists(currentDirectory, LinkOption.NOFOLLOW_LINKS)) {
                require(!Files.isSymbolicLink(currentDirectory)) {
                    "window artifact path must not contain a symbolic link: $currentDirectory"
                }
                require(Files.isDirectory(currentDirectory, LinkOption.NOFOLLOW_LINKS)) {
                    "window artifact parent must be a directory: $currentDirectory"
                }
            } else {
                Files.createDirectory(currentDirectory)
            }
        }
    }
}
