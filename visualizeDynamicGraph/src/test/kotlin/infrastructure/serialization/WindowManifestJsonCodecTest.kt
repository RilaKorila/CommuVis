package infrastructure.serialization

import domain.model.window.WindowId
import domain.model.window.WindowManifest
import domain.model.window.WindowManifestEntry
import domain.model.window.WindowOutputNamespace
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject

class WindowManifestJsonCodecTest : StringSpec({
    "共有fixtureとexact schemaが一致しschemaVersionやunknown fieldを出力しない" {
        val manifest = contractManifest()
        val actualJson = Json.parseToJsonElement(WindowManifestJsonCodec.encode(manifest)).jsonObject
        val fixtureJson = Json.parseToJsonElement(
            checkNotNull(
                WindowManifestJsonCodecTest::class.java.getResource(
                    "/contracts/window-layout-bundle/window-manifest.json"
                )
            ).readText()
        ).jsonObject

        actualJson shouldBe fixtureJson
        actualJson.keys.toList() shouldBe SerializedArtifactContract.WINDOW_MANIFEST_FIELDS
        actualJson.containsKey("schemaVersion") shouldBe false
        actualJson.getValue("windows").jsonArray.single().jsonObject.keys.toList() shouldBe
            SerializedArtifactContract.WINDOW_MANIFEST_ENTRY_FIELDS
    }

    "manifestをdomain modelへround-tripする" {
        val manifest = contractManifest()

        WindowManifestJsonCodec.decode(WindowManifestJsonCodec.encode(manifest)) shouldBe manifest
    }

    "manifest rootとwindow entryのunknown fieldを拒否する" {
        val serializedManifest = WindowManifestJsonCodec.encode(contractManifest())
        val rootWithUnknownField = serializedManifest.replaceFirst(
            "\"boneModes\"",
            "\"unknown\": true,\n  \"boneModes\"",
        )
        val entryWithUnknownField = serializedManifest.replaceFirst(
            "\"windowId\"",
            "\"unknown\": true,\n      \"windowId\"",
        )

        shouldThrow<IllegalArgumentException> {
            WindowManifestJsonCodec.decode(rootWithUnknownField)
        }
        shouldThrow<IllegalArgumentException> {
            WindowManifestJsonCodec.decode(entryWithUnknownField)
        }
    }

    "layoutPathsはcaller mapの挿入順でなくboneModes順にserializeする" {
        val manifest = WindowManifest(
            boneModes = listOf("overview", "long-lived"),
            windows = listOf(
                WindowManifestEntry(
                    windowId = WindowId("window-index-0__range-0-4"),
                    startIndex = 0,
                    timestamps = (0L..4L).toList(),
                    containedEventGroupIds = emptyList(),
                    layoutPaths = linkedMapOf(
                        "long-lived" to "windows/window-index-0__range-0-4/long-lived",
                        "overview" to "windows/window-index-0__range-0-4/overview",
                    ),
                )
            ),
        )

        val layoutPathKeys = Json.parseToJsonElement(WindowManifestJsonCodec.encode(manifest))
            .jsonObject.getValue("windows").jsonArray.single().jsonObject
            .getValue("layoutPaths").jsonObject.keys.toList()

        layoutPathKeys shouldBe listOf("overview", "long-lived")
    }

    "各windowとmodeに必要な固定artifact pathを列挙する" {
        val entry = contractManifest().windows.single()

        WindowOutputNamespace.requiredLayoutArtifactPaths(entry, "overview") shouldBe listOf(
            "windows/window-index-0__range-0-0/overview/graph-global-before.json",
            "windows/window-index-0__range-0-0/overview/graph-global-after.json",
            "windows/window-index-0__range-0-0/overview/graph-0.json",
        )
    }

    "既存canonical・projection・global JSONのexact top-level fieldを固定する" {
        SerializedArtifactContract.CANONICAL_GRAPH_FIELDS shouldBe listOf(
            "timestamps", "communities", "transitions", "events", "metadata"
        )
        SerializedArtifactContract.GRAPH_PROJECTION_FIELDS shouldBe listOf("nodes", "links")
        SerializedArtifactContract.GLOBAL_LAYOUT_FIELDS shouldBe listOf(
            "metadata", "nodes", "structural_links", "transition_links"
        )
    }
})

private fun contractManifest(): WindowManifest = WindowManifest(
    boneModes = listOf("overview"),
    windows = listOf(
        WindowManifestEntry(
            windowId = WindowId("window-index-0__range-0-0"),
            startIndex = 0,
            timestamps = listOf(0L),
            containedEventGroupIds = emptyList(),
            layoutPaths = mapOf(
                "overview" to "windows/window-index-0__range-0-0/overview"
            ),
        )
    ),
)
