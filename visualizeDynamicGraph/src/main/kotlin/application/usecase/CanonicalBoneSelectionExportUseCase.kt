package application.usecase

import domain.model.DynamicGraph
import domain.model.Edge
import domain.model.GraphSnapshot
import domain.model.Node
import domain.model.Timestamp
import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.id.MetaNodeId
import domain.model.id.NodeId
import domain.model.evolution.CommunityBlock
import domain.model.evolution.CommunityKey
import domain.model.evolution.EventGroup
import domain.model.evolution.EventType
import domain.model.evolution.TransitionEdge
import domain.model.evolution.TransitionPolicy
import domain.service.evolution.CommunityEvolutionGraphFactory
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.double
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import java.nio.file.Files
import java.nio.file.Path

/**
 * Read a validated canonical topology bundle and run the production ExtractBoneService directly.
 * Reuse the production selection algorithm while avoiding expensive transition detection on large corpora.
 */
class CanonicalBoneSelectionExportUseCase {
    fun execute(canonicalDirectory: String, outputPath: String, budgets: List<Double>): String {
        val directory = Path.of(canonicalDirectory)
        println("C1 canonical adapter: reading ${directory.resolve("community-transition-graph.json")}")
        val root = Json.parseToJsonElement(Files.readString(directory.resolve("community-transition-graph.json"))).jsonObject
        val timestamps = root.getValue("timestamps").jsonArray.map { Timestamp(it.jsonPrimitive.long) }
        val blocks = root.getValue("communities").jsonArray.map { item ->
            val value = item.jsonObject
            CommunityBlock(
                CommunityKey(Timestamp(value.getValue("timestamp").jsonPrimitive.long), CommunityId(value.getValue("communityId").jsonPrimitive.content)),
                value.getValue("nodeIds").jsonArray.map { NodeId(it.jsonPrimitive.content) },
                value.getValue("size").jsonPrimitive.int,
                value.getValue("dynamicCommunityId").jsonPrimitive.content,
            )
        }
        val policyJson = root.getValue("metadata").jsonObject.getValue("transitionEdgePolicy").jsonObject
        val policy = TransitionPolicy(policyJson.getValue("minOverlapCount").jsonPrimitive.int, policyJson.getValue("minDirectionalInclusion").jsonPrimitive.double, policyJson["minJaccard"]?.jsonPrimitive?.doubleOrNull)
        val transitions = root.getValue("transitions").jsonArray.map { item ->
            val value = item.jsonObject
            TransitionEdge(value.getValue("transitionId").jsonPrimitive.content,
                CommunityKey(Timestamp(value.getValue("sourceTimestamp").jsonPrimitive.long), CommunityId(value.getValue("sourceCommunityId").jsonPrimitive.content)),
                CommunityKey(Timestamp(value.getValue("targetTimestamp").jsonPrimitive.long), CommunityId(value.getValue("targetCommunityId").jsonPrimitive.content)),
                value.getValue("overlapCount").jsonPrimitive.int, value.getValue("sourceInclusion").jsonPrimitive.double,
                value.getValue("targetInclusion").jsonPrimitive.double, value.getValue("jaccard").jsonPrimitive.double,
                value.getValue("nodeIds").jsonArray.map { NodeId(it.jsonPrimitive.content) })
        }
        val events = root.getValue("events").jsonArray.map { item ->
            val value = item.jsonObject
            EventGroup(value.getValue("eventGroupId").jsonPrimitive.content,
                EventType.entries.first { it.serializedName == value.getValue("eventType").jsonPrimitive.content },
                Timestamp(value.getValue("sourceTimestamp").jsonPrimitive.long), Timestamp(value.getValue("targetTimestamp").jsonPrimitive.long),
                value.getValue("sourceCommunityIds").jsonArray.map { CommunityId(it.jsonPrimitive.content) },
                value.getValue("targetCommunityIds").jsonArray.map { CommunityId(it.jsonPrimitive.content) },
                value.getValue("transitionIds").jsonArray.map { it.jsonPrimitive.content }, value.getValue("flowCount").jsonPrimitive.int)
        }
        println("C1 canonical adapter: canonical graph read; rebuilding ${timestamps.size} snapshots")
        val dynamic = DynamicGraph(timestamps, timestamps.associateWith { timestamp ->
            val projection = Json.parseToJsonElement(Files.readString(directory.resolve("graph-${timestamp.value}.json"))).jsonObject
            val localBlocks = blocks.filter { it.key.timestamp == timestamp }
            GraphSnapshot(timestamp,
                localBlocks.map { Community(it.key.communityId, it.nodeIds.map(::Node)) },
                localBlocks.associate { MetaNodeId(it.key.communityId.value) to it.nodeIds },
                localBlocks.flatMap { it.nodeIds }.distinct().map(::Node),
                projection.getValue("links").jsonArray.map { link -> Edge(NodeId(link.jsonObject.getValue("source").jsonPrimitive.content), NodeId(link.jsonObject.getValue("target").jsonPrimitive.content)) })
        })
        println("C1 canonical adapter: snapshots rebuilt; validating canonical domain graph")
        val graph = CommunityEvolutionGraphFactory().restoreCanonical(
            dynamicGraph = dynamic,
            communities = blocks,
            transitions = transitions,
            events = events,
            policy = policy,
        )
        println("C1 canonical adapter: domain graph validated; calling ExtractBoneService")
        return ExportBoneSelectionUseCase().executeGraphs(dynamic, graph, outputPath, budgets)
    }
}
