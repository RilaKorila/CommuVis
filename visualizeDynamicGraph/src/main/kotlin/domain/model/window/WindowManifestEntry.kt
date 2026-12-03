package domain.model.window

import domain.model.bone.BoneExtractionMode
import java.util.Collections

/** Manifest entry for a layout window and its artifact namespaces by mode. */
@ConsistentCopyVisibility
data class WindowManifestEntry private constructor(
    val windowId: WindowId,
    val startIndex: Int,
    private var timestampSnapshot: List<Long>,
    private var containedEventGroupIdSnapshot: List<String>,
    private var layoutPathSnapshot: Map<String, String>,
) {
    val timestamps: List<Long>
        get() = timestampSnapshot

    val containedEventGroupIds: List<String>
        get() = containedEventGroupIdSnapshot

    val layoutPaths: Map<String, String>
        get() = layoutPathSnapshot

    init {
        timestampSnapshot = Collections.unmodifiableList(timestampSnapshot.toList())
        containedEventGroupIdSnapshot = Collections.unmodifiableList(containedEventGroupIdSnapshot.toList())
        layoutPathSnapshot = Collections.unmodifiableMap(LinkedHashMap(layoutPathSnapshot))

        require(startIndex >= 0) { "startIndex must be non-negative" }
        require(timestamps.size in 1..MAXIMUM_SNAPSHOT_COUNT) {
            "manifest entry must contain between one and five timestamps"
        }
        require(timestamps.all { it >= 0 }) { "manifest entry timestamps must be non-negative" }
        require(timestamps == timestamps.distinct().sorted()) {
            "manifest entry timestamps must be unique and ascending"
        }
        require(containedEventGroupIds.none(String::isBlank)) {
            "containedEventGroupIds must not contain blank values"
        }
        require(containedEventGroupIds == containedEventGroupIds.distinct().sorted()) {
            "containedEventGroupIds must be unique and sorted"
        }
        require(layoutPaths.isNotEmpty()) { "layoutPaths must not be empty" }
        require(layoutPaths.keys.all(ALLOWED_BONE_MODE_SERIALIZED_NAMES::contains)) {
            "layoutPaths contains an unknown serialized bone mode name"
        }
        layoutPaths.values.forEach(WindowOutputNamespace::requireManifestRelativePath)
    }

    companion object {
        private const val MAXIMUM_SNAPSHOT_COUNT = 5
        private val ALLOWED_BONE_MODE_SERIALIZED_NAMES =
            BoneExtractionMode.entries.map(BoneExtractionMode::serializedName)

        operator fun invoke(
            windowId: WindowId,
            startIndex: Int,
            timestamps: List<Long>,
            containedEventGroupIds: List<String>,
            layoutPaths: Map<String, String>,
        ): WindowManifestEntry = WindowManifestEntry(
            windowId = windowId,
            startIndex = startIndex,
            timestampSnapshot = timestamps,
            containedEventGroupIdSnapshot = containedEventGroupIds,
            layoutPathSnapshot = layoutPaths,
        )
    }
}
