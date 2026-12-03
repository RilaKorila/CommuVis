package infrastructure.repository

import domain.model.evolution.CommunityEvolutionGraph
import domain.model.window.WindowOutputNamespace
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.nio.file.Files
import java.nio.file.LinkOption
import java.nio.file.Path
import java.nio.file.StandardOpenOption

class CommunityTransitionGraphRepository {
    /**
     * Write the canonical artifact for the window bundle once at its fixed root path.
     *
     * [WindowLayoutOutputRepository] checks the output root and controls when the manifest is published.
     */
    fun writeCanonicalArtifact(
        graph: CommunityEvolutionGraph,
        outputRoot: Path,
    ): Path {
        require(!Files.isSymbolicLink(outputRoot)) { "output root must not be a symbolic link: $outputRoot" }
        require(Files.isDirectory(outputRoot, LinkOption.NOFOLLOW_LINKS)) {
            "output root must be an existing directory: $outputRoot"
        }
        val outputFile = outputRoot.resolve(WindowOutputNamespace.CANONICAL_GRAPH_PATH)
        Files.writeString(
            outputFile,
            serialize(graph),
            StandardOpenOption.CREATE_NEW,
        )
        return outputFile
    }

    fun write(
        graph: CommunityEvolutionGraph,
        outputPath: String,
        fileName: String = "community-transition-graph.json",
    ): String {
        val outputDir = Path.of(outputPath)
        Files.createDirectories(outputDir)
        val outputFile = outputDir.resolve(fileName)
        Files.writeString(outputFile, serialize(graph))
        return outputFile.toString()
    }

    private fun serialize(graph: CommunityEvolutionGraph): String {
        val json = Json { prettyPrint = true }
        return json.encodeToString(JsonObject.serializer(), toJson(graph))
    }

    /**
     * Convert the CommunityEvolutionGraph to the JSON format defined by the manifest.
     */
    private fun toJson(graph: CommunityEvolutionGraph): JsonObject {
        val eventIdsByTransitionId = graph.events
            .flatMap { event -> event.transitionIds.map { transitionId -> transitionId to event.eventGroupId } }
            .groupBy({ it.first }, { it.second })

        return JsonObject(
            mapOf(
                "timestamps" to JsonArray(
                    graph.timestamps.map { JsonPrimitive(it.value) }
                ),
                "communities" to JsonArray(
                    graph.communities.map { community ->
                        JsonObject(
                            mapOf(
                                "timestamp" to JsonPrimitive(community.key.timestamp.value),
                                "communityId" to JsonPrimitive(community.key.communityId.value),
                                "dynamicCommunityId" to JsonPrimitive(community.dynamicCommunityId),
                                "nodeIds" to JsonArray(community.nodeIds.map { JsonPrimitive(it.value) }),
                                "size" to JsonPrimitive(community.size),
                            )
                        )
                    }
                ),
                "transitions" to JsonArray(
                    graph.transitions.map { transition ->
                        JsonObject(
                            mapOf(
                                "transitionId" to JsonPrimitive(transition.transitionId),
                                "sourceTimestamp" to JsonPrimitive(transition.source.timestamp.value),
                                "targetTimestamp" to JsonPrimitive(transition.target.timestamp.value),
                                "sourceCommunityId" to JsonPrimitive(transition.source.communityId.value),
                                "targetCommunityId" to JsonPrimitive(transition.target.communityId.value),
                                "overlapCount" to JsonPrimitive(transition.overlapCount),
                                "sourceInclusion" to JsonPrimitive(transition.sourceInclusion),
                                "targetInclusion" to JsonPrimitive(transition.targetInclusion),
                                "jaccard" to JsonPrimitive(transition.jaccard),
                                "nodeIds" to JsonArray(transition.nodeIds.map { JsonPrimitive(it.value) }),
                                "eventGroupIds" to JsonArray(
                                    eventIdsByTransitionId[transition.transitionId].orEmpty().sorted().map(::JsonPrimitive)
                                ),
                            )
                        )
                    }
                ),
                "events" to JsonArray(
                    graph.events.map { event ->
                        JsonObject(
                            mapOf(
                                "eventGroupId" to JsonPrimitive(event.eventGroupId),
                                "eventType" to JsonPrimitive(event.eventType.serializedName),
                                "sourceTimestamp" to JsonPrimitive(event.sourceTimestamp.value),
                                "targetTimestamp" to JsonPrimitive(event.targetTimestamp.value),
                                "sourceCommunityIds" to JsonArray(
                                    event.sourceCommunityIds.map { JsonPrimitive(it.value) }
                                ),
                                "targetCommunityIds" to JsonArray(
                                    event.targetCommunityIds.map { JsonPrimitive(it.value) }
                                ),
                                "transitionIds" to JsonArray(event.transitionIds.map(::JsonPrimitive)),
                                "flowCount" to JsonPrimitive(event.flowCount),
                            )
                        )
                    }
                ),
                "metadata" to JsonObject(
                    mapOf(
                        "communityIdScope" to JsonPrimitive("timestamp-local"),
                        "dynamicCommunityIdAvailable" to JsonPrimitive(true),
                        "eventClassificationBasis" to JsonPrimitive("accepted_transition_edges"),
                        "birthDeathSemantics" to JsonPrimitive("no_accepted_edge_after_transition_policy"),
                        "transitionEdgePolicy" to JsonObject(
                            mapOf(
                                "minOverlapCount" to JsonPrimitive(graph.transitionPolicy.minOverlapCount),
                                "minDirectionalInclusion" to JsonPrimitive(
                                    graph.transitionPolicy.minDirectionalInclusion
                                ),
                                "directionalInclusionMode" to JsonPrimitive("source_or_target"),
                                "minJaccard" to (
                                    graph.transitionPolicy.minJaccard?.let(::JsonPrimitive)
                                        ?: kotlinx.serialization.json.JsonNull
                                    ),
                                "jaccardMode" to JsonPrimitive(
                                    if (graph.transitionPolicy.minJaccard == null) "confidence_only" else "filter"
                                ),
                            )
                        ),
                    )
                ),
            )
        )
    }
}
