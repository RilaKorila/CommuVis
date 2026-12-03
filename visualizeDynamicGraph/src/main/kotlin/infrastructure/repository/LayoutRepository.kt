package infrastructure.repository

import domain.model.layout.DynamicGraphLayout
import domain.model.layout.GlobalLayout
import domain.model.layout.LocalLayout
import domain.model.Timestamp
import domain.model.bone.BoneBoundaryPolicy
import domain.model.bone.BoneElementRole
import domain.model.bone.BoneExtractionMode
import domain.model.bone.BoneSelectionReason
import domain.model.evolution.CommunityEvolutionGraph
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardOpenOption

class LayoutRepository {

    /**
     * Write JSON for D3.js in the format below.
     *
     * {
     *   "nodes": [
     *     { "id": "A", "x": 120.0, "y": 80.0, "metanodeId": "metanodeA" },
     *     { "id": "B", "x": 300.0, "y": 210.0, "metanodeId": "metanodeB" }
     *   ],
     *   "links": [
     *     { "source": "A", "target": "B", "weight": 3.0 }
     *   ]
     * }
     *
     */
    fun generateD3Json(
        dynamicGraphLayout: DynamicGraphLayout,
        communityEvolutionGraph: CommunityEvolutionGraph,
        outputPath: String,
    ): String {
        require(dynamicGraphLayout.localLayoutByTimestamp.isNotEmpty()) {
            "localLayoutByTimestamp is empty."
        }
        require(dynamicGraphLayout.localLayoutByTimestamp.keys == communityEvolutionGraph.timestamps.toSet()) {
            "localLayoutByTimestamp keys must exactly match canonical timestamps"
        }

        return generateD3Json(
            dynamicGraphLayout = dynamicGraphLayout,
            communityEvolutionGraph = communityEvolutionGraph,
            outputPath = outputPath,
            createNewFiles = false,
        )
    }

    /** Save projections only for timestamps in the window. */
    fun writeWindowGraphOutputJson(
        dynamicGraphLayout: DynamicGraphLayout,
        communityEvolutionGraph: CommunityEvolutionGraph,
        windowTimestamps: List<Timestamp>,
        outputPath: String,
    ): String {
        require(windowTimestamps.isNotEmpty()) { "window timestamps must not be empty" }
        require(windowTimestamps == windowTimestamps.distinct().sortedBy(Timestamp::value)) {
            "window timestamps must be unique and ascending"
        }
        require(dynamicGraphLayout.localLayoutByTimestamp.keys == windowTimestamps.toSet()) {
            "localLayoutByTimestamp keys must exactly match window timestamps"
        }

        return generateD3Json(
            dynamicGraphLayout = dynamicGraphLayout,
            communityEvolutionGraph = communityEvolutionGraph,
            outputPath = outputPath,
            createNewFiles = true,
        )
    }

    private fun generateD3Json(
        dynamicGraphLayout: DynamicGraphLayout,
        communityEvolutionGraph: CommunityEvolutionGraph,
        outputPath: String,
        createNewFiles: Boolean,
    ): String {
        val outputDir = prepareOutputDir(outputPath)
        val json = Json { prettyPrint = true }

        dynamicGraphLayout.localLayoutByTimestamp
            .toSortedMap(compareBy { timestamp -> timestamp.value })
            .forEach { (timestamp, localLayout) ->
                val graphJson = buildGraphJson(localLayout, timestamp, communityEvolutionGraph)
                val outputFile = outputDir.resolve("graph-${timestamp.value}.json")
                writeJson(outputFile, json.encodeToString(JsonObject.serializer(), graphJson), createNewFiles)
            }

        return outputDir.toString()
    }

    /**
     * Write a single JSON file for visualizing the Global Layout during debugging.
     */
    fun generateD3JsonForDebugging(
        globalLayout: GlobalLayout,
        outputPath: String,
        fileName: String = "graph-global.json",
    ): String = generateD3JsonForDebugging(
        globalLayout = globalLayout,
        outputPath = outputPath,
        fileName = fileName,
        createNewFile = false,
    )

    /** Create a new Global Layout debug JSON file for the window artifact. */
    fun writeWindowGraphOutputJsonForDebugging(
        globalLayout: GlobalLayout,
        outputPath: String,
        fileName: String,
    ): String = generateD3JsonForDebugging(
        globalLayout = globalLayout,
        outputPath = outputPath,
        fileName = fileName,
        createNewFile = true,
    )

    private fun generateD3JsonForDebugging(
        globalLayout: GlobalLayout,
        outputPath: String,
        fileName: String,
        createNewFile: Boolean,
    ): String {
        val outputDir = prepareOutputDir(outputPath)
        val json = Json { prettyPrint = true }

        val nodes = JsonArray(
            globalLayout.coordinates.entries.map { (metanodeId, metanodeLayout) ->
                val score = globalLayout.bone.metaNodes
                    .firstOrNull { it.id == metanodeId }
                    ?.weight
                    ?: 0.0
                val selectionReasons = globalLayout.bone.selectionReasonsByMetaNodeId[metanodeId].orEmpty()
                val role = BoneElementRole.from(selectionReasons)
                val selectionScore = globalLayout.bone.selectionScoresByMetaNodeId[metanodeId]
                val layoutWeight = globalLayout.bone.layoutWeightsByMetaNodeId[metanodeId]
                JsonObject(
                    mapOf(
                        "id" to JsonPrimitive(metanodeId.value),
                        "x" to JsonPrimitive(metanodeLayout.coordinate.x),
                        "y" to JsonPrimitive(metanodeLayout.coordinate.y),
                        "metanodeId" to JsonPrimitive(metanodeId.value),
                        "score" to JsonPrimitive(score),
                        "role" to JsonPrimitive(role.serializedName),
                        "selectionReasons" to JsonArray(
                            selectionReasons.sortedBy { it.name }.map { reason ->
                                JsonPrimitive(reason.serializedName)
                            }
                        ),
                        "selectionScore" to JsonPrimitive(selectionScore ?: score),
                        "layoutWeight" to JsonPrimitive(layoutWeight ?: score),
                    )
                )
            }
        )

        val structuralLinks = JsonArray(
            globalLayout.edges.map { edge ->
                JsonObject(
                    mapOf(
                        "source" to JsonPrimitive(edge.source.value),
                        "target" to JsonPrimitive(edge.target.value),
                    )
                )
            }
        )

        val coordinateIds = globalLayout.coordinates.keys
        val rawTransitionEdges = globalLayout.transitionEdges
        val drawableTransitionEdges = rawTransitionEdges
            .filter { edge ->
                edge.source in coordinateIds && edge.target in coordinateIds
            }
        val transitionLinks = JsonArray(
            drawableTransitionEdges
                .map { edge ->
                    JsonObject(
                        mapOf(
                            "source" to JsonPrimitive(edge.source.value),
                            "target" to JsonPrimitive(edge.target.value),
                        )
                    )
                }
        )

        val graphJson = JsonObject(
            mapOf(
                "metadata" to buildGlobalMetadata(globalLayout),
                "nodes" to nodes,
                "structural_links" to structuralLinks,
                "transition_links" to transitionLinks,
            )
        )

        val outputFile = outputDir.resolve(fileName)
        writeJson(outputFile, json.encodeToString(JsonObject.serializer(), graphJson), createNewFile)
        if (rawTransitionEdges.isNotEmpty()) {
            println(
                "[debug:$fileName] transitionMetaEdges raw=${rawTransitionEdges.size}, " +
                    "with_coordinates=${drawableTransitionEdges.size}"
            )
        } else {
            println("[debug:$fileName] transitionMetaEdges raw=0")
        }
        return outputDir.toString()
    }

    private fun buildGlobalMetadata(globalLayout: GlobalLayout): JsonObject {
        val options = globalLayout.bone.extractionOptions
        val boneExtraction = if (options == null) {
            JsonObject(emptyMap())
        } else {
            JsonObject(
                mapOf(
                    "mode" to JsonPrimitive(options.mode.serializedName),
                    "selectedTimestampRange" to JsonObject(
                        mapOf(
                            "startTimestamp" to JsonPrimitive(options.timestampRange.startTimestamp.value),
                            "endTimestamp" to JsonPrimitive(options.timestampRange.endTimestamp.value),
                        )
                    ),
                    "boneBudget" to JsonPrimitive(options.boneBudget),
                    "boundaryPolicy" to JsonPrimitive(options.boundaryPolicy.serializedName),
                    "protectedEventTypes" to JsonArray(
                        listOf("split", "merge", "complex").map(::JsonPrimitive)
                    ),
                )
            )
        }
        return JsonObject(mapOf("boneExtraction" to boneExtraction))
    }



    /**
     * Prepare the output directory.
     */
    private fun prepareOutputDir(outputPath: String): Path {
        val outputDir = Path.of(outputPath)
        Files.createDirectories(outputDir)
        return outputDir
    }

    private fun writeJson(outputFile: Path, serializedJson: String, createNewFile: Boolean) {
        if (createNewFile) {
            Files.writeString(outputFile, serializedJson, StandardOpenOption.CREATE_NEW)
        } else {
            Files.writeString(outputFile, serializedJson)
        }
    }


    private val BoneBoundaryPolicy.serializedName: String
        get() = name.lowercase()

    private val BoneElementRole.serializedName: String
        get() = name.lowercase()

    private val BoneSelectionReason.serializedName: String
        get() = name.lowercase()

    private fun buildGraphJson(
        localLayout: LocalLayout,
        timestamp: Timestamp,
        communityEvolutionGraph: CommunityEvolutionGraph,
    ): JsonObject {
        val metanodeIdByNodeId = localLayout.metanodeIdByNodeId
        val communityById = communityEvolutionGraph.communities
            .filter { it.key.timestamp == timestamp }
            .associateBy { it.key.communityId.value }
        val eventGroupIdsByCommunityId = communityById.keys.associateWith { communityId ->
            communityEvolutionGraph.events.filter { event ->
                (event.sourceTimestamp == timestamp && event.sourceCommunityIds.any { it.value == communityId }) ||
                    (event.targetTimestamp == timestamp && event.targetCommunityIds.any { it.value == communityId })
            }.map { it.eventGroupId }.sorted()
        }

        val nodes = JsonArray(
            localLayout.nodeLayouts.map { nodeLayout ->
                val communityId = requireNotNull(metanodeIdByNodeId[nodeLayout.id]?.value) {
                    "node ${nodeLayout.id.value} has no community at timestamp ${timestamp.value}"
                }
                val community = requireNotNull(communityById[communityId]) {
                    "canonical community is missing: timestamp=${timestamp.value}, communityId=$communityId"
                }
                JsonObject(
                    mapOf(
                        "id" to JsonPrimitive(nodeLayout.id.value),
                        "x" to JsonPrimitive(nodeLayout.coordinate.x),
                        "y" to JsonPrimitive(nodeLayout.coordinate.y),
                        "metanodeId" to JsonPrimitive(communityId),
                        "communityId" to JsonPrimitive(communityId),
                        "dynamicCommunityId" to JsonPrimitive(community.dynamicCommunityId),
                        "eventGroupIds" to JsonArray(
                            eventGroupIdsByCommunityId[communityId].orEmpty().map(::JsonPrimitive)
                        ),
                    )
                )
            }
        )

        val links = JsonArray(
            localLayout.edges.mapIndexed { index, edge ->
                JsonObject(
                    mapOf(
                        "id" to JsonPrimitive("edge:$index:${edge.source.value}->${edge.target.value}"),
                        "source" to JsonPrimitive(edge.source.value),
                        "target" to JsonPrimitive(edge.target.value),
                    )
                )
            }
        )

        return JsonObject(
            mapOf(
                "nodes" to nodes,
                "links" to links,
            )
        )
    }
}
