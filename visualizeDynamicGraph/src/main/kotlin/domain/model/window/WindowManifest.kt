package domain.model.window

import domain.model.bone.BoneExtractionMode
import java.util.Collections

/** Catalog of precomputed layout windows. */
@ConsistentCopyVisibility
data class WindowManifest private constructor(
    private var boneModeSnapshot: List<String>,
    private var windowSnapshot: List<WindowManifestEntry>,
) {
    val boneModes: List<String>
        get() = boneModeSnapshot

    val windows: List<WindowManifestEntry>
        get() = windowSnapshot

    init {
        boneModeSnapshot = Collections.unmodifiableList(boneModeSnapshot.toList())
        windowSnapshot = Collections.unmodifiableList(windowSnapshot.toList())

        require(boneModes.isNotEmpty()) { "boneModes must not be empty" }
        require(boneModes == boneModes.distinct()) { "boneModes must not contain duplicates" }
        require(boneModes.all(ALLOWED_BONE_MODE_SERIALIZED_NAMES::contains)) {
            "boneModes contains an unknown serialized bone mode name"
        }
        require(boneModes == boneModes.sortedBy(ALLOWED_BONE_MODE_SERIALIZED_NAMES::indexOf)) {
            "boneModes must use the deterministic mode order"
        }
        require(windows.map { it.windowId }.distinct().size == windows.size) {
            "windowId must be unique in a manifest"
        }
        require(windows == windows.sortedWith(compareBy(WindowManifestEntry::startIndex).thenBy { it.windowId.value })) {
            "windows must use deterministic startIndex and windowId order"
        }
        windows.forEach { entry ->
            require(entry.layoutPaths.keys == boneModes.toSet()) {
                "layoutPaths keys must exactly match boneModes for ${entry.windowId.value}"
            }
        }
    }

    companion object {
        val ALLOWED_BONE_MODE_SERIALIZED_NAMES: List<String> = Collections.unmodifiableList(
            BoneExtractionMode.entries.map(BoneExtractionMode::serializedName)
        )

        operator fun invoke(
            boneModes: List<String>,
            windows: List<WindowManifestEntry>,
        ): WindowManifest = WindowManifest(
            boneModeSnapshot = boneModes,
            windowSnapshot = windows,
        )
    }
}
