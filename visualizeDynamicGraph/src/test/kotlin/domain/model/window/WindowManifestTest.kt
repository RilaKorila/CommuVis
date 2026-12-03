package domain.model.window

import domain.model.bone.BoneExtractionMode
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe

class WindowManifestTest : StringSpec({
    "全serialized mode nameを決定順に定義する" {
        WindowManifest.ALLOWED_BONE_MODE_SERIALIZED_NAMES shouldBe
            listOf("overview", "long-lived", "event-centric")
        BoneExtractionMode.entries.map(BoneExtractionMode::serializedName) shouldBe
            listOf("overview", "long-lived", "event-centric")
    }

    "window catalogをstart index順で保持する" {
        val manifest = WindowManifest(
            boneModes = listOf("overview"),
            windows = listOf(manifestEntry(0, "window-0"), manifestEntry(1, "window-1")),
        )

        manifest.windows.map { it.windowId.value } shouldBe listOf("window-0", "window-1")
        manifest.windows.single { it.windowId.value == "window-0" }.containedEventGroupIds shouldBe
            listOf("event-1", "event-2")
    }

    "boneModesの空・重複・未知serialized name・非決定順を拒否する" {
        listOf(
            emptyList(),
            listOf("overview", "overview"),
            listOf("unknown"),
            listOf("long-lived", "overview"),
        ).forEach { boneModes ->
            shouldThrow<IllegalArgumentException> { WindowManifest(boneModes, emptyList()) }
        }
    }

    "window ID重複・window非決定順・mode key不一致を拒否する" {
        shouldThrow<IllegalArgumentException> {
            WindowManifest(
                listOf("overview"),
                listOf(manifestEntry(0, "same"), manifestEntry(1, "same")),
            )
        }
        shouldThrow<IllegalArgumentException> {
            WindowManifest(
                listOf("overview"),
                listOf(manifestEntry(1, "window-1"), manifestEntry(0, "window-0")),
            )
        }
        shouldThrow<IllegalArgumentException> {
            WindowManifest(
                listOf("overview", "long-lived"),
                listOf(manifestEntry(0, "window-0")),
            )
        }
    }

    "constructor入力とaccessor経由でmanifest collectionを変更できない" {
        val inputModes = mutableListOf("overview")
        val inputWindows = mutableListOf(manifestEntry(0, "window-0"))
        val manifest = WindowManifest(inputModes, inputWindows)

        inputModes.clear()
        inputWindows.clear()
        shouldThrow<UnsupportedOperationException> {
            @Suppress("UNCHECKED_CAST")
            (manifest.boneModes as MutableList<String>).clear()
        }
        shouldThrow<UnsupportedOperationException> {
            @Suppress("UNCHECKED_CAST")
            (manifest.windows as MutableList<WindowManifestEntry>).clear()
        }

        manifest.boneModes shouldBe listOf("overview")
        manifest.windows.size shouldBe 1
    }
})

private fun manifestEntry(startIndex: Int, windowId: String): WindowManifestEntry = WindowManifestEntry(
    windowId = WindowId(windowId),
    startIndex = startIndex,
    timestamps = listOf(startIndex.toLong()),
    containedEventGroupIds = listOf("event-1", "event-2"),
    layoutPaths = mapOf("overview" to "windows/$windowId/overview"),
)
