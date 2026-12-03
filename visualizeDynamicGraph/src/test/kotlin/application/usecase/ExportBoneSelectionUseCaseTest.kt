package application.usecase

import domain.model.DynamicGraph
import domain.model.GraphSnapshot
import domain.model.Node
import domain.model.Timestamp
import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.id.NodeId
import domain.service.evolution.CommunityEvolutionGraphFactory
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import java.nio.file.Files

class ExportBoneSelectionUseCaseTest : StringSpec({
    "evaluation exporter delegates to production Bone service and emits no layout payload" {
        val first = Timestamp(0)
        val second = Timestamp(1)
        val graph = DynamicGraph(
            listOf(first, second),
            mapOf(
                first to snapshot(first, "before"),
                second to snapshot(second, "after"),
            ),
        )
        val canonical = CommunityEvolutionGraphFactory().create(graph)
        val output = Files.createTempFile("c1-bone-selection", ".json")
        ExportBoneSelectionUseCase().executeGraphs(graph, canonical, output.toString(), listOf(0.9))
        val document = Json.parseToJsonElement(Files.readString(output)).jsonObject

        document.getValue("noLayoutOrOptimisationInvoked").toString() shouldBe "true"
        document.getValue("selections").jsonArray.size shouldBe 3
        document.getValue("canonical").jsonObject.getValue("timestamps").jsonArray.size shouldBe 2
    }
})

private fun snapshot(timestamp: Timestamp, communityId: String): GraphSnapshot {
    val nodes = listOf(Node(NodeId("n1")), Node(NodeId("n2")))
    return GraphSnapshot(timestamp, listOf(Community(CommunityId(communityId), nodes)), emptyMap(), nodes, emptyList())
}
