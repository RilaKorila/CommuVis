package infrastructure.repository

import domain.model.window.WindowManifest
import domain.model.window.WindowOutputNamespace
import infrastructure.serialization.WindowManifestJsonCodec
import java.nio.file.Files
import java.nio.file.LinkOption
import java.nio.file.Path
import java.nio.file.StandardCopyOption
import java.nio.file.StandardOpenOption

/** Create window-manifest.json as the bundle's completion marker. */
class WindowManifestRepository {
    fun write(
        manifest: WindowManifest,
        outputRoot: Path,
    ): Path {
        require(!Files.isSymbolicLink(outputRoot)) { "output root must not be a symbolic link: $outputRoot" }
        require(Files.isDirectory(outputRoot, LinkOption.NOFOLLOW_LINKS)) {
            "output root must be an existing directory: $outputRoot"
        }
        val manifestFile = outputRoot.resolve(WindowOutputNamespace.MANIFEST_PATH)
        require(!Files.exists(manifestFile, LinkOption.NOFOLLOW_LINKS)) { "manifest already exists: $manifestFile" }
        val temporaryManifestFile = Files.createTempFile(outputRoot, ".window-manifest-", ".tmp")
        try {
            Files.writeString(
                temporaryManifestFile,
                WindowManifestJsonCodec.encode(manifest),
                StandardOpenOption.TRUNCATE_EXISTING,
            )
            Files.move(
                temporaryManifestFile,
                manifestFile,
                StandardCopyOption.ATOMIC_MOVE,
            )
        } finally {
            Files.deleteIfExists(temporaryManifestFile)
        }
        return manifestFile
    }
}
