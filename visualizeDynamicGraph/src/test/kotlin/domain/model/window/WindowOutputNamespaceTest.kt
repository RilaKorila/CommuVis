package domain.model.window

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe

class WindowOutputNamespaceTest : StringSpec({
    "root canonical pathとmanifest pathを固定する" {
        WindowOutputNamespace.CANONICAL_GRAPH_PATH shouldBe "community-transition-graph.json"
        WindowOutputNamespace.MANIFEST_PATH shouldBe "window-manifest.json"
    }

    "window IDとmodeからlayout directoryを決定的に生成する" {
        WindowOutputNamespace.layoutDirectory(
            WindowId("window-index-0__range-0-4"),
            "overview",
        ) shouldBe "windows/window-index-0__range-0-4/overview"
    }

    "未知のserialized mode nameを拒否する" {
        shouldThrow<IllegalArgumentException> {
            WindowOutputNamespace.layoutDirectory(WindowId("window-0"), "unknown")
        }
    }

    "manifestからの安全な相対pathを許可する" {
        WindowOutputNamespace.requireManifestRelativePath(
            "windows/window-index-0__range-0-4/overview"
        ) shouldBe "windows/window-index-0__range-0-4/overview"
    }

    "absolute path・逆slash・relative segment・空segmentを拒否する" {
        listOf(
            "/absolute/path",
            "C:/absolute/path",
            "C:\\absolute\\path",
            "../outside",
            "windows/../outside",
            "./windows/window-0",
            "windows//window-0",
            "windows/window 0/overview",
        ).forEach { path ->
            shouldThrow<IllegalArgumentException> {
                WindowOutputNamespace.requireManifestRelativePath(path)
            }
        }
    }

    "manifest entryもunsafe layout pathを拒否する" {
        shouldThrow<IllegalArgumentException> {
            WindowManifestEntry(
                windowId = WindowId("window-0"),
                startIndex = 0,
                timestamps = listOf(0),
                containedEventGroupIds = emptyList(),
                layoutPaths = mapOf("overview" to "windows/../outside"),
            )
        }
    }
})
