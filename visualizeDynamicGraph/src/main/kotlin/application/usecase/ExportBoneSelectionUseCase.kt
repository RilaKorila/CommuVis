package application.usecase

import domain.model.DynamicGraph
import domain.model.bone.BoneBoundaryPolicy
import domain.model.bone.BoneExtractionMode
import domain.model.bone.BoneExtractionOptions
import domain.model.bone.TimestampRange
import domain.model.evolution.CommunityEvolutionGraph
import domain.model.evolution.TransitionPolicy
import domain.service.DynamicGraphService
import domain.service.ExtractBoneService
import domain.service.evolution.CommunityEvolutionGraphFactory
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.nio.file.Files
import java.nio.file.Path

/**
 * Export Bone selections produced by [ExtractBoneService] in a batch.
 *
 * Build canonical transitions and extract the Bone without invoking layout or optimization.
 * Export the selected dynamic community IDs and MetaEdge weights directly from the implementation under evaluation.
 */
class ExportBoneSelectionUseCase(
    private val dynamicGraphService: DynamicGraphService = DynamicGraphService(),
    private val communityEvolutionGraphFactory: CommunityEvolutionGraphFactory = CommunityEvolutionGraphFactory(),
    private val extractBoneService: ExtractBoneService = ExtractBoneService(),
) {
    fun execute(
        inputPath: String,
        outputPath: String,
        transitionPolicy: TransitionPolicy,
        budgets: List<Double>,
    ): String {
        val dynamicGraph: DynamicGraph = dynamicGraphService.getData(inputPath)
        val communityEvolutionGraph = communityEvolutionGraphFactory.create(dynamicGraph, transitionPolicy)
        return executeGraphs(dynamicGraph, communityEvolutionGraph, outputPath, budgets)
    }

    /** Expose this entry point for canonical bundles and delegate extraction to [ExtractBoneService]. */
    fun executeGraphs(
        dynamicGraph: DynamicGraph,
        communityEvolutionGraph: CommunityEvolutionGraph,
        outputPath: String,
        budgets: List<Double>,
    ): String {
        val timestamps = dynamicGraph.timestamps.sortedBy { it.value }
        require(timestamps.isNotEmpty()) { "cannot export Bone selection for empty dynamic graph" }
        val range = TimestampRange(timestamps.first(), timestamps.last())
        val modes = listOf(BoneExtractionMode.OVERVIEW, BoneExtractionMode.LONG_LIVED, BoneExtractionMode.EVENT_CENTRIC)
        val selections = modes.flatMap { mode ->
            // The production Event-centric mode uses no budget, so avoid rescanning the same large corpus.
            val modeBudgets = if (mode == BoneExtractionMode.EVENT_CENTRIC) listOf(0.9) else budgets
            modeBudgets.map { budget ->
                println("C1 Bone export: mode=${mode.name} budget=$budget: begin")
                val options = BoneExtractionOptions(mode, range, budget, BoneBoundaryPolicy.STRICT)
                val bone = extractBoneService.execute(dynamicGraph, communityEvolutionGraph, options)
                val result = JsonObject(mapOf(
                    "mode" to JsonPrimitive(mode.name),
                    "budget" to JsonPrimitive(budget),
                    "selectedDynamicCommunityIds" to JsonArray(bone.metaNodes.map { JsonPrimitive(it.id.value) }),
                    "selection" to JsonArray(bone.metaNodes.map { node -> JsonObject(mapOf(
                        "dynamicCommunityId" to JsonPrimitive(node.id.value),
                        "selectionScore" to JsonPrimitive(requireNotNull(bone.selectionScoresByMetaNodeId[node.id])),
                        "layoutWeight" to JsonPrimitive(requireNotNull(bone.layoutWeightsByMetaNodeId[node.id])),
                        "reasons" to JsonArray(requireNotNull(bone.selectionReasonsByMetaNodeId[node.id]).map { JsonPrimitive(it.name) }.sortedBy { it.content }),
                    )) }),
                    "structuralMetaEdges" to JsonArray(bone.structuralMetaEdges.map { edge -> JsonObject(mapOf(
                        "sourceDynamicCommunityId" to JsonPrimitive(edge.source.value),
                        "targetDynamicCommunityId" to JsonPrimitive(edge.target.value),
                        "weight" to JsonPrimitive(edge.weight),
                    )) }),
                    "transitionMetaEdges" to JsonArray(bone.transitionMetaEdges.map { edge -> JsonObject(mapOf(
                        "sourceDynamicCommunityId" to JsonPrimitive(edge.source.value),
                        "targetDynamicCommunityId" to JsonPrimitive(edge.target.value),
                        "weight" to JsonPrimitive(edge.weight),
                    )) }),
                ))
                println("C1 Bone export: mode=${mode.name} budget=$budget: complete selected=${bone.metaNodes.size}")
                result
            }
        }
        val document = JsonObject(mapOf(
            "artifact" to JsonPrimitive("C1 production ExtractBoneService selection export"),
            "timestampRange" to JsonObject(mapOf("start" to JsonPrimitive(range.startTimestamp.value), "end" to JsonPrimitive(range.endTimestamp.value))),
            "transitionPolicy" to JsonObject(mapOf(
                "minOverlapCount" to JsonPrimitive(communityEvolutionGraph.transitionPolicy.minOverlapCount),
                "minDirectionalInclusion" to JsonPrimitive(communityEvolutionGraph.transitionPolicy.minDirectionalInclusion),
                "minJaccard" to (communityEvolutionGraph.transitionPolicy.minJaccard?.let(::JsonPrimitive) ?: kotlinx.serialization.json.JsonNull),
            )),
            "canonical" to canonicalJson(dynamicGraph, communityEvolutionGraph),
            "selections" to JsonArray(selections),
            "noLayoutOrOptimisationInvoked" to JsonPrimitive(true),
        ))
        val path = Path.of(outputPath)
        path.parent?.let(Files::createDirectories)
        Files.writeString(path, Json { prettyPrint = true }.encodeToString(JsonObject.serializer(), document))
        return path.toString()
    }

    private fun canonicalJson(dynamicGraph: DynamicGraph, graph: CommunityEvolutionGraph): JsonObject = JsonObject(mapOf(
        "timestamps" to JsonArray(dynamicGraph.timestamps.sortedBy { it.value }.map { JsonPrimitive(it.value) }),
        "communities" to JsonArray(graph.communities.map { item -> JsonObject(mapOf(
            "timestamp" to JsonPrimitive(item.key.timestamp.value), "communityId" to JsonPrimitive(item.key.communityId.value),
            "dynamicCommunityId" to JsonPrimitive(item.dynamicCommunityId), "size" to JsonPrimitive(item.size),
        )) }),
        "transitions" to JsonArray(graph.transitions.map { item -> JsonObject(mapOf(
            "transitionId" to JsonPrimitive(item.transitionId), "sourceTimestamp" to JsonPrimitive(item.source.timestamp.value),
            "sourceCommunityId" to JsonPrimitive(item.source.communityId.value), "targetTimestamp" to JsonPrimitive(item.target.timestamp.value),
            "targetCommunityId" to JsonPrimitive(item.target.communityId.value), "overlapCount" to JsonPrimitive(item.overlapCount),
        )) }),
        "events" to JsonArray(graph.events.map { item -> JsonObject(mapOf(
            "eventGroupId" to JsonPrimitive(item.eventGroupId), "eventType" to JsonPrimitive(item.eventType.serializedName),
            "sourceTimestamp" to JsonPrimitive(item.sourceTimestamp.value), "targetTimestamp" to JsonPrimitive(item.targetTimestamp.value),
            "sourceCommunityIds" to JsonArray(item.sourceCommunityIds.map { JsonPrimitive(it.value) }),
            "targetCommunityIds" to JsonArray(item.targetCommunityIds.map { JsonPrimitive(it.value) }),
            "transitionIds" to JsonArray(item.transitionIds.map(::JsonPrimitive)),
        )) }),
    ))
}
