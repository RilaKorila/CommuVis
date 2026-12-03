package infrastructure.serialization

import domain.model.window.WindowId
import domain.model.window.WindowManifest
import domain.model.window.WindowManifestEntry
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long

/** Codec that fixes the field names and order in window-manifest.json. */
object WindowManifestJsonCodec {
    private val json = Json { prettyPrint = true }

    fun encode(manifest: WindowManifest): String = json.encodeToString(
        JsonObject.serializer(),
        JsonObject(
            linkedMapOf(
                "boneModes" to JsonArray(manifest.boneModes.map(::JsonPrimitive)),
                "windows" to JsonArray(manifest.windows.map { entry -> toJson(entry, manifest.boneModes) }),
            )
        ),
    )

    internal fun decode(serializedManifest: String): WindowManifest {
        val root = Json.parseToJsonElement(serializedManifest).jsonObject
        requireExactFields(
            root,
            SerializedArtifactContract.WINDOW_MANIFEST_FIELDS,
            "window manifest root",
        )
        val boneModes = root.getValue("boneModes").jsonArray.map { it.jsonPrimitive.content }
        val windows = root.getValue("windows").jsonArray.map { element -> fromJson(element) }
        return WindowManifest(boneModes = boneModes, windows = windows)
    }

    private fun toJson(entry: WindowManifestEntry, boneModes: List<String>): JsonObject = JsonObject(
        linkedMapOf(
            "windowId" to JsonPrimitive(entry.windowId.value),
            "startIndex" to JsonPrimitive(entry.startIndex),
            "timestamps" to JsonArray(entry.timestamps.map(::JsonPrimitive)),
            "containedEventGroupIds" to JsonArray(entry.containedEventGroupIds.map(::JsonPrimitive)),
            "layoutPaths" to JsonObject(
                linkedMapOf<String, JsonElement>().apply {
                    boneModes.forEach { mode -> put(mode, JsonPrimitive(entry.layoutPaths.getValue(mode))) }
                }
            ),
        )
    )

    private fun fromJson(element: JsonElement): WindowManifestEntry {
        val entry = element.jsonObject
        requireExactFields(
            entry,
            SerializedArtifactContract.WINDOW_MANIFEST_ENTRY_FIELDS,
            "window manifest entry",
        )
        return WindowManifestEntry(
            windowId = WindowId(entry.getValue("windowId").jsonPrimitive.content),
            startIndex = entry.getValue("startIndex").jsonPrimitive.content.toInt(),
            timestamps = entry.getValue("timestamps").jsonArray.map { it.jsonPrimitive.long },
            containedEventGroupIds = entry.getValue("containedEventGroupIds").jsonArray.map {
                it.jsonPrimitive.content
            },
            layoutPaths = entry.getValue("layoutPaths").jsonObject.mapValues { (_, value) ->
                value.jsonPrimitive.content
            },
        )
    }

    private fun requireExactFields(
        value: JsonObject,
        expectedFields: List<String>,
        objectName: String,
    ) {
        require(value.keys == expectedFields.toSet()) {
            val missingFields = expectedFields.toSet() - value.keys
            val unknownFields = value.keys - expectedFields.toSet()
            "$objectName fields must exactly match the artifact contract: " +
                "missing=$missingFields, unknown=$unknownFields"
        }
    }
}
