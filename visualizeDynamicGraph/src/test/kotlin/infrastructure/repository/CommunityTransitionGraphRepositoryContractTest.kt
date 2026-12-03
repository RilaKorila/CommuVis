package infrastructure.repository

import domain.model.DynamicGraph
import domain.model.GraphSnapshot
import domain.model.Node
import domain.model.Timestamp
import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.id.NodeId
import domain.model.evolution.EventType
import domain.model.evolution.TransitionPolicy
import domain.service.evolution.CommunityEvolutionGraphFactory
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.collections.shouldContainExactly
import io.kotest.matchers.shouldBe
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.nio.file.Files

class CommunityTransitionGraphRepositoryContractTest : StringSpec({
    "filterされたoverlapをbirth deathとして出力し分類basisと意味をmetadataへ記録する" {
        val source = snapshot(0, "old" to listOf("shared", "old-only"))
        val target = snapshot(1, "new" to listOf("shared", "new-only"))
        val dynamicGraph = DynamicGraph(
            timestamps = listOf(source.timestamp, target.timestamp),
            graphByTimestamp = mapOf(source.timestamp to source, target.timestamp to target),
        )
        val graph = CommunityEvolutionGraphFactory().create(dynamicGraph)
        val output = Files.createTempDirectory("transition-repository-contract")

        val path = CommunityTransitionGraphRepository().write(graph, output.toString())
        val json = Json.parseToJsonElement(Files.readString(java.nio.file.Path.of(path))).jsonObject
        val metadata = json.getValue("metadata").jsonObject
        val policy = metadata.getValue("transitionEdgePolicy").jsonObject

        json.getValue("transitions").jsonArray.size shouldBe 0
        json.getValue("events").jsonArray.map {
            it.jsonObject.getValue("eventType").jsonPrimitive.content
        } shouldContainExactly listOf(EventType.DEATH.serializedName, EventType.BIRTH.serializedName)
        metadata.getValue("eventClassificationBasis").jsonPrimitive.content shouldBe "accepted_transition_edges"
        metadata.getValue("birthDeathSemantics").jsonPrimitive.content shouldBe
            "no_accepted_edge_after_transition_policy"
        policy.getValue("minOverlapCount").jsonPrimitive.content shouldBe "2"
        policy.getValue("minDirectionalInclusion").jsonPrimitive.content shouldBe "0.1"
        policy.getValue("directionalInclusionMode").jsonPrimitive.content shouldBe "source_or_target"
        policy.getValue("minJaccard").toString() shouldBe "null"
        policy.getValue("jaccardMode").jsonPrimitive.content shouldBe "confidence_only"
    }

    "minJaccard nullと数値をjaccardMode両方としてserializeする" {
        listOf(
            TransitionPolicy(minJaccard = null) to "confidence_only",
            TransitionPolicy(minJaccard = 0.25) to "filter",
        ).forEach { (policy, expectedMode) ->
            val source = snapshot(0, "c" to listOf("n1", "n2"))
            val graph = CommunityEvolutionGraphFactory().create(
                DynamicGraph(listOf(source.timestamp), mapOf(source.timestamp to source)),
                policy,
            )
            val output = Files.createTempDirectory("transition-policy-contract")

            val path = CommunityTransitionGraphRepository().write(graph, output.toString())
            val policyJson = Json.parseToJsonElement(Files.readString(java.nio.file.Path.of(path)))
                .jsonObject.getValue("metadata").jsonObject
                .getValue("transitionEdgePolicy").jsonObject

            policyJson.getValue("jaccardMode").jsonPrimitive.content shouldBe expectedMode
        }
    }

    "canonical artifact writerはsymbolic link output rootを拒否する" {
        val snapshot = snapshot(0, "c" to listOf("n1", "n2"))
        val graph = CommunityEvolutionGraphFactory().create(
            DynamicGraph(listOf(snapshot.timestamp), mapOf(snapshot.timestamp to snapshot))
        )
        val parent = Files.createTempDirectory("canonical-symlink-root-contract")
        val externalDirectory = parent.resolve("external")
        val outputRootLink = parent.resolve("output-link")
        Files.createDirectory(externalDirectory)
        Files.createSymbolicLink(outputRootLink, externalDirectory)

        io.kotest.assertions.throwables.shouldThrow<IllegalArgumentException> {
            CommunityTransitionGraphRepository().writeCanonicalArtifact(graph, outputRootLink)
        }

        Files.list(externalDirectory).use { entries -> entries.count() shouldBe 0L }
    }
})

private fun snapshot(timestamp: Long, vararg communities: Pair<String, List<String>>): GraphSnapshot {
    val value = Timestamp(timestamp)
    return GraphSnapshot(
        timestamp = value,
        communities = communities.map { (id, nodes) ->
            Community(CommunityId(id), nodes.map { Node(NodeId(it)) })
        },
        nodesByMetaNodeIds = emptyMap(),
        nodes = emptyList(),
        edges = emptyList(),
    )
}
