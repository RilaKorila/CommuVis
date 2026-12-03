package domain.model.window

/** Relative namespaces for root and window artifacts resolved from the manifest. */
object WindowOutputNamespace {
    const val CANONICAL_GRAPH_PATH = "community-transition-graph.json"
    const val MANIFEST_PATH = "window-manifest.json"
    const val GLOBAL_LAYOUT_BEFORE_FILE_NAME = "graph-global-before.json"
    const val GLOBAL_LAYOUT_AFTER_FILE_NAME = "graph-global-after.json"
    const val OPTIMIZATION_METRICS_DIRECTORY = "optimization-metrics"
    const val OPTIMIZATION_METRICS_FILE_NAME = "layout-optimization-metrics.csv"

    fun layoutDirectory(windowId: WindowId, boneModeSerializedName: String): String {
        require(boneModeSerializedName in WindowManifest.ALLOWED_BONE_MODE_SERIALIZED_NAMES) {
            "unknown serialized bone mode name: $boneModeSerializedName"
        }
        return requireManifestRelativePath("windows/${windowId.value}/$boneModeSerializedName")
    }

    /** Return the relative path of the optimization metrics CSV aggregated by Bone mode. */
    fun optimizationMetricsPath(boneModeSerializedName: String): String {
        require(boneModeSerializedName in WindowManifest.ALLOWED_BONE_MODE_SERIALIZED_NAMES) {
            "unknown serialized bone mode name: $boneModeSerializedName"
        }
        return requireManifestRelativePath(
            "$OPTIMIZATION_METRICS_DIRECTORY/$boneModeSerializedName/$OPTIMIZATION_METRICS_FILE_NAME"
        )
    }

    fun requireManifestRelativePath(path: String): String {
        require(path.isNotBlank()) { "manifest path must not be blank" }
        require(!path.startsWith('/') && !WINDOWS_ABSOLUTE_PATH.matches(path)) {
            "manifest path must be relative"
        }
        require('\\' !in path) { "manifest path must use forward slash separators" }
        val segments = path.split('/')
        require(segments.none { it.isBlank() || it == "." || it == ".." }) {
            "manifest path must not contain empty or relative path segments"
        }
        require(segments.all { SAFE_PATH_SEGMENT.matches(it) }) {
            "manifest path contains an unsafe character"
        }
        return path
    }

    fun localLayoutFileName(timestamp: Long): String {
        require(timestamp >= 0) { "local layout timestamp must be non-negative" }
        return "graph-$timestamp.json"
    }

    fun requiredLayoutArtifactPaths(
        entry: WindowManifestEntry,
        boneModeSerializedName: String,
    ): List<String> {
        val layoutDirectory = requireNotNull(entry.layoutPaths[boneModeSerializedName]) {
            "layout path is missing for mode: $boneModeSerializedName"
        }
        return listOf(
            "$layoutDirectory/$GLOBAL_LAYOUT_BEFORE_FILE_NAME",
            "$layoutDirectory/$GLOBAL_LAYOUT_AFTER_FILE_NAME",
        ) + entry.timestamps.map { timestamp ->
            "$layoutDirectory/${localLayoutFileName(timestamp)}"
        }
    }

    private val WINDOWS_ABSOLUTE_PATH = Regex("[A-Za-z]:[/\\\\].*")
    private val SAFE_PATH_SEGMENT = Regex("[A-Za-z0-9._-]+")
}
