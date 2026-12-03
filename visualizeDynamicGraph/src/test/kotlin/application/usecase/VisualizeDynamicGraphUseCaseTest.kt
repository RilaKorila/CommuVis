package application.usecase

import domain.model.DynamicGraph
import domain.model.evolution.CommunityEvolutionGraph
import domain.model.evolution.TransitionPolicy
import domain.service.evolution.CommunityEvolutionGraphFactory
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.nio.file.Files
import java.nio.file.Path
import kotlin.io.path.exists
import kotlin.io.path.name
import kotlin.io.path.pathString
import kotlin.io.path.writeText

class VisualizeDynamicGraphUseCaseTest : StringSpec({
    "全期間Factoryを一度だけ実行して全windowと有効modeの組を保存する" {
        val inputDirectory = Files.createTempDirectory("window-layout-input")
        val outputRoot = Files.createTempDirectory("window-layout-output").resolve("bundle")
        writeSplitAndMergeFixture(inputDirectory)
        val countingFactory = CountingCommunityEvolutionGraphFactory()

        val executionResult = VisualizeDynamicGraphUseCase(countingFactory).execute(
            inputPath = inputDirectory.pathString,
            outputRootPath = outputRoot.pathString,
            boneBudget = 1.0,
        )

        countingFactory.createInvocationCount shouldBe 1
        executionResult.manifest.boneModes shouldBe listOf("overview", "long-lived")
        executionResult.manifest.windows.map { entry -> entry.windowId.value } shouldBe listOf(
            "window-index-0__range-0-4",
            "window-index-1__range-1-5",
            "window-index-2__range-2-6",
        )
        executionResult.manifest.windows.map { entry -> entry.timestamps } shouldBe listOf(
            (0L..4L).toList(),
            (1L..5L).toList(),
            (2L..6L).toList(),
        )
        Files.walk(outputRoot).use { paths ->
            paths.filter { path -> path.name == "graph-global-before.json" }.count()
        } shouldBe 6L
        Files.walk(outputRoot).use { paths ->
            paths.filter { path -> path.name == "graph-global-after.json" }.count()
        } shouldBe 6L

        executionResult.manifest.windows.forEach { entry ->
            executionResult.manifest.boneModes.forEach { mode ->
                val modeDirectory = outputRoot.resolve(entry.layoutPaths.getValue(mode))
                modeDirectory.resolve("graph-global-before.json").exists() shouldBe true
                modeDirectory.resolve("graph-global-after.json").exists() shouldBe true
                entry.timestamps.forEach { timestamp ->
                    modeDirectory.resolve("graph-$timestamp.json").exists() shouldBe true
                }
            }
        }
        outputRoot.resolve("windows/window-index-0__range-0-4/overview/graph-5.json").exists() shouldBe false
        outputRoot.resolve("windows/window-index-2__range-2-6/overview/graph-1.json").exists() shouldBe false
    }

    "manifestはcanonical eventを両端包含windowだけへ完全一致で記録しprojectionは全期間identityを保持する" {
        val inputDirectory = Files.createTempDirectory("window-event-input")
        val outputRoot = Files.createTempDirectory("window-event-output").resolve("bundle")
        writeSplitAndMergeFixture(inputDirectory)

        val executionResult = VisualizeDynamicGraphUseCase().execute(
            inputPath = inputDirectory.pathString,
            outputRootPath = outputRoot.pathString,
            transitionPolicy = TransitionPolicy(),
            boneBudget = 1.0,
        )

        val canonicalGraph = Json.parseToJsonElement(
            outputRoot.resolve("community-transition-graph.json").toFile().readText()
        ).jsonObject
        val eventIdByTimestampPair = canonicalGraph.getValue("events").jsonArray
            .map { it.jsonObject }
            .associate { event ->
                event.getValue("sourceTimestamp").jsonPrimitive.content.toLong() to
                    event.getValue("targetTimestamp").jsonPrimitive.content.toLong() to
                    event.getValue("eventGroupId").jsonPrimitive.content
            }
        val splitEventId = eventIdByTimestampPair.getValue(0L to 1L)
        val mergeEventId = eventIdByTimestampPair.getValue(4L to 5L)

        executionResult.manifest.windows.associateBy { it.startIndex }.let { entriesByStartIndex ->
            entriesByStartIndex.getValue(0).containedEventGroupIds shouldBe listOf(splitEventId)
            entriesByStartIndex.getValue(1).containedEventGroupIds shouldBe listOf(mergeEventId)
            entriesByStartIndex.getValue(2).containedEventGroupIds shouldBe listOf(mergeEventId)
        }

        val canonicalDynamicIdByTimestampAndCommunity = canonicalGraph.getValue("communities").jsonArray
            .map { it.jsonObject }
            .associate { community ->
                community.getValue("timestamp").jsonPrimitive.content.toLong() to
                    community.getValue("communityId").jsonPrimitive.content to
                    community.getValue("dynamicCommunityId").jsonPrimitive.content
            }
        executionResult.manifest.windows.forEach { entry ->
            executionResult.manifest.boneModes.forEach { mode ->
                val modeDirectory = outputRoot.resolve(entry.layoutPaths.getValue(mode))
                entry.timestamps.forEach { timestamp ->
                    val projection = Json.parseToJsonElement(
                        modeDirectory.resolve("graph-$timestamp.json").toFile().readText()
                    ).jsonObject
                    val dynamicIdsByCommunity = projection.getValue("nodes").jsonArray
                        .map { it.jsonObject }
                        .groupBy { node -> node.getValue("communityId").jsonPrimitive.content }
                        .mapValues { (_, nodes) ->
                            nodes.map { node -> node.getValue("dynamicCommunityId").jsonPrimitive.content }.toSet()
                        }
                    dynamicIdsByCommunity.forEach { (communityId, dynamicIds) ->
                        dynamicIds.size shouldBe 1
                        dynamicIds.single() shouldBe canonicalDynamicIdByTimestampAndCommunity.getValue(
                            timestamp to communityId
                        )
                    }
                }
            }
        }

        val firstWindowProjection = Json.parseToJsonElement(
            outputRoot.resolve("windows/window-index-0__range-0-4/overview/graph-0.json").toFile().readText()
        ).jsonObject
        firstWindowProjection.getValue("nodes").jsonArray
            .map { node -> node.jsonObject.getValue("id").jsonPrimitive.content }
            .toSet() shouldBe setOf("a", "b", "c", "d")
        firstWindowProjection.getValue("links").jsonArray
            .map { link ->
                link.jsonObject.getValue("source").jsonPrimitive.content to
                    link.jsonObject.getValue("target").jsonPrimitive.content
            }
            .toSet() shouldBe setOf("a" to "b", "c" to "d")
    }

    "event participantがないwindowではEVENT_CENTRICを有効化せず空Boneを生成しない" {
        val inputDirectory = Files.createTempDirectory("window-no-event-input")
        val outputRoot = Files.createTempDirectory("window-no-event-output").resolve("bundle")
        (0L..5L).forEach { timestamp ->
            writeSnapshot(
                inputDirectory = inputDirectory,
                timestamp = timestamp,
                communities = listOf("stable" to listOf("a", "b", "c", "d")),
            )
        }

        val executionResult = VisualizeDynamicGraphUseCase().execute(
            inputPath = inputDirectory.pathString,
            outputRootPath = outputRoot.pathString,
            boneBudget = 1.0,
        )

        executionResult.manifest.boneModes shouldBe listOf("overview", "long-lived")
        executionResult.manifest.windows.size shouldBe 2
        executionResult.manifest.windows.forEach { entry ->
            entry.layoutPaths.keys shouldBe setOf("overview", "long-lived")
            outputRoot.resolve("windows/${entry.windowId.value}/event-centric").exists() shouldBe false
        }
    }

    "birthとdeathだけのwindowでもEVENT_CENTRICを有効化しない" {
        val inputDirectory = Files.createTempDirectory("window-birth-death-input")
        val outputRoot = Files.createTempDirectory("window-birth-death-output").resolve("bundle")
        writeSnapshot(
            inputDirectory = inputDirectory,
            timestamp = 0,
            communities = listOf("old" to listOf("a", "b")),
        )
        writeSnapshot(
            inputDirectory = inputDirectory,
            timestamp = 1,
            communities = listOf("new" to listOf("b", "c")),
        )

        val executionResult = VisualizeDynamicGraphUseCase().execute(
            inputPath = inputDirectory.pathString,
            outputRootPath = outputRoot.pathString,
            boneBudget = 1.0,
        )

        val canonicalGraph = Json.parseToJsonElement(
            outputRoot.resolve("community-transition-graph.json").toFile().readText()
        ).jsonObject
        canonicalGraph.getValue("transitions").jsonArray.size shouldBe 0
        canonicalGraph.getValue("events").jsonArray
            .map { event -> event.jsonObject.getValue("eventType").jsonPrimitive.content }
            .toSet() shouldBe setOf("birth", "death")
        executionResult.manifest.boneModes shouldBe listOf("overview", "long-lived")
        executionResult.manifest.windows.single().let { entry ->
            entry.layoutPaths.keys shouldBe setOf("overview", "long-lived")
            outputRoot.resolve("windows/${entry.windowId.value}/event-centric").exists() shouldBe false
        }
    }
})

private class CountingCommunityEvolutionGraphFactory : CommunityEvolutionGraphFactory() {
    var createInvocationCount: Int = 0
        private set

    override fun create(
        dynamicGraph: DynamicGraph,
        policy: TransitionPolicy,
    ): CommunityEvolutionGraph {
        createInvocationCount += 1
        return super.create(dynamicGraph, policy)
    }
}

private fun writeSplitAndMergeFixture(inputDirectory: Path) {
    writeSnapshot(
        inputDirectory = inputDirectory,
        timestamp = 0,
        communities = listOf("source" to listOf("a", "b", "c", "d")),
    )
    (1L..4L).forEach { timestamp ->
        writeSnapshot(
            inputDirectory = inputDirectory,
            timestamp = timestamp,
            communities = listOf(
                "left" to listOf("a", "b"),
                "right" to listOf("c", "d"),
            ),
        )
    }
    (5L..6L).forEach { timestamp ->
        writeSnapshot(
            inputDirectory = inputDirectory,
            timestamp = timestamp,
            communities = listOf("merged" to listOf("a", "b", "c", "d")),
        )
    }
}

private fun writeSnapshot(
    inputDirectory: Path,
    timestamp: Long,
    communities: List<Pair<String, List<String>>>,
) {
    inputDirectory.resolve("communities-$timestamp.txt").writeText(
        communities.joinToString(separator = "\n", postfix = "\n") { (communityId, nodeIds) ->
            "$communityId\t[${nodeIds.joinToString(", ") { nodeId -> "\"$nodeId\"" }}]"
        }
    )
    inputDirectory.resolve("graph-$timestamp.txt").writeText("a\tb\nc\td\n")
}
