package infrastructure.repository

import domain.model.Bone
import domain.model.DynamicGraph
import domain.model.GraphSnapshot
import domain.model.MetaNodeLayout
import domain.model.Node
import domain.model.NodeLayout
import domain.model.Timestamp
import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.id.MetaNodeId
import domain.model.id.NodeId
import domain.model.layout.Coordinate
import domain.model.layout.DynamicGraphLayout
import domain.model.layout.GlobalLayout
import domain.model.layout.LayoutOptimizationMetrics
import domain.model.layout.LocalLayout
import domain.model.window.WindowId
import domain.model.window.WindowManifest
import domain.model.window.WindowManifestEntry
import domain.model.window.WindowOutputNamespace
import domain.service.evolution.CommunityEvolutionGraphFactory
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.collections.shouldContainExactly
import io.kotest.matchers.shouldBe
import java.nio.file.Files

class WindowLayoutOutputRepositoryContractTest : StringSpec({
    "固定ダミーLayoutをwindowId overview directoryへ保存しmanifestだけでwindow artifactを解決する" {
        val outputRoot = Files.createTempDirectory("window-layout-output-contract").resolve("new-output")
        val bundle = fixedDummyBundle()

        val result = WindowLayoutOutputRepository().write(
            canonicalGraph = bundle.canonicalGraph,
            manifest = bundle.manifest,
            windowLayoutArtifacts = bundle.artifacts.reversed(),
            outputRootPath = outputRoot.toString(),
        )

        result.canonicalGraphPath shouldBe outputRoot.resolve(WindowOutputNamespace.CANONICAL_GRAPH_PATH)
        result.manifestPath shouldBe outputRoot.resolve(WindowOutputNamespace.MANIFEST_PATH)
        result.layoutDirectoryPaths shouldContainExactly listOf(
            outputRoot.resolve("windows/window-index-0__range-0-0/overview"),
            outputRoot.resolve("windows/window-index-1__range-1-1/overview"),
        )
        Files.list(outputRoot).use { entries ->
            entries.map { it.fileName.toString() }.sorted().toList() shouldContainExactly listOf(
                WindowOutputNamespace.CANONICAL_GRAPH_PATH,
                WindowOutputNamespace.OPTIMIZATION_METRICS_DIRECTORY,
                WindowOutputNamespace.MANIFEST_PATH,
                "windows",
            )
        }
        bundle.manifest.windows.forEach { entry ->
            WindowOutputNamespace.requiredLayoutArtifactPaths(entry, "overview").forEach { relativePath ->
                Files.isRegularFile(outputRoot.resolve(relativePath)) shouldBe true
            }
        }
        Files.exists(outputRoot.resolve("graph-0.json")) shouldBe false
        Files.readString(outputRoot.resolve("windows/window-index-0__range-0-0/overview/graph-0.json"))
            .contains("n0") shouldBe true
        Files.readString(outputRoot.resolve("windows/window-index-1__range-1-1/overview/graph-1.json"))
            .contains("n1") shouldBe true
        Files.readString(outputRoot.resolve("windows/window-index-0__range-0-0/overview/graph-global-before.json"))
            .contains("30.0") shouldBe true
        Files.readString(outputRoot.resolve("windows/window-index-0__range-0-0/overview/graph-global-after.json"))
            .contains("10.0") shouldBe true
        Files.readString(outputRoot.resolve("optimization-metrics/overview/layout-optimization-metrics.csv")) shouldBe
            "window_id,iteration,stress,crossing_loss,overlap_penalty,angular_loss,edge_length_deviation,transition_displacement,total_loss\n" +
                "window-index-0__range-0-0,0,1.0,2.0,3.0,4.0,5.0,6.0,7.0\n" +
                "window-index-1__range-1-1,0,1.0,2.0,3.0,4.0,5.0,6.0,7.0\n"
        WindowLayoutOutputRepository().isComplete(outputRoot.toString()) shouldBe true
    }

    "存在しないまたは空のoutput rootだけを受け入れ、非空rootを破壊せず拒否する" {
        val bundle = fixedDummyBundle()
        val repository = WindowLayoutOutputRepository()
        val missingOutputRoot = Files.createTempDirectory("window-layout-missing-root").resolve("missing")

        repository.write(
            canonicalGraph = bundle.canonicalGraph,
            manifest = bundle.manifest,
            windowLayoutArtifacts = bundle.artifacts,
            outputRootPath = missingOutputRoot.toString(),
        )
        repository.isComplete(missingOutputRoot.toString()) shouldBe true

        val emptyOutputRoot = Files.createTempDirectory("window-layout-empty-root")
        repository.write(
            canonicalGraph = bundle.canonicalGraph,
            manifest = bundle.manifest,
            windowLayoutArtifacts = bundle.artifacts,
            outputRootPath = emptyOutputRoot.toString(),
        )
        repository.isComplete(emptyOutputRoot.toString()) shouldBe true

        val nonEmptyOutputRoot = Files.createTempDirectory("window-layout-non-empty-root")
        val preservedFile = nonEmptyOutputRoot.resolve("preserve-me.txt")
        Files.writeString(preservedFile, "do not replace")

        shouldThrow<IllegalArgumentException> {
            repository.write(
                canonicalGraph = bundle.canonicalGraph,
                manifest = bundle.manifest,
                windowLayoutArtifacts = bundle.artifacts,
                outputRootPath = nonEmptyOutputRoot.toString(),
            )
        }
        Files.readString(preservedFile) shouldBe "do not replace"
        Files.exists(nonEmptyOutputRoot.resolve(WindowOutputNamespace.CANONICAL_GRAPH_PATH)) shouldBe false
    }

    "全window artifactの成功前にはmanifestを保存せず、manifestなしrootを未完了として扱う" {
        val outputRoot = Files.createTempDirectory("window-layout-incomplete-output")
        val bundle = fixedDummyBundle()
        val artifactWithMismatchedTimestamp = bundle.artifacts.last().copy(
            dynamicGraphLayout = bundle.artifacts.first().dynamicGraphLayout,
        )
        val repository = WindowLayoutOutputRepository()

        shouldThrow<IllegalArgumentException> {
            repository.write(
                canonicalGraph = bundle.canonicalGraph,
                manifest = bundle.manifest,
                windowLayoutArtifacts = listOf(bundle.artifacts.first(), artifactWithMismatchedTimestamp),
                outputRootPath = outputRoot.toString(),
            )
        }

        Files.isRegularFile(outputRoot.resolve(WindowOutputNamespace.CANONICAL_GRAPH_PATH)) shouldBe true
        Files.isRegularFile(outputRoot.resolve("windows/window-index-0__range-0-0/overview/graph-0.json")) shouldBe true
        Files.exists(outputRoot.resolve("windows/window-index-1__range-1-1/overview")) shouldBe false
        Files.exists(outputRoot.resolve(WindowOutputNamespace.MANIFEST_PATH)) shouldBe false
        repository.isComplete(outputRoot.toString()) shouldBe false
        shouldThrow<IllegalArgumentException> {
            repository.write(
                canonicalGraph = bundle.canonicalGraph,
                manifest = bundle.manifest,
                windowLayoutArtifacts = bundle.artifacts,
                outputRootPath = outputRoot.toString(),
            )
        }
    }

    "部分manifestは完了markerとして扱わない" {
        val outputRoot = Files.createTempDirectory("window-layout-partial-manifest")
        Files.writeString(
            outputRoot.resolve(WindowOutputNamespace.MANIFEST_PATH),
            "{\"boneModes\":[\"overview\"],\"windows\":[",
        )

        WindowLayoutOutputRepository().isComplete(outputRoot.toString()) shouldBe false
    }

    "canonicalまたはmanifestに宣言されたartifactが欠けたbundleを未完了として扱う" {
        val bundle = fixedDummyBundle()
        val requiredArtifactPaths = listOf(WindowOutputNamespace.CANONICAL_GRAPH_PATH) +
            bundle.manifest.boneModes.map(WindowOutputNamespace::optimizationMetricsPath) +
            bundle.manifest.windows.flatMap { entry ->
                bundle.manifest.boneModes.flatMap { boneModeSerializedName ->
                    WindowOutputNamespace.requiredLayoutArtifactPaths(entry, boneModeSerializedName)
                }
            }

        requiredArtifactPaths.forEachIndexed { index, missingArtifactPath ->
            val outputRoot = Files.createTempDirectory("window-layout-required-artifact-$index")
            val repository = WindowLayoutOutputRepository()
            repository.write(
                canonicalGraph = bundle.canonicalGraph,
                manifest = bundle.manifest,
                windowLayoutArtifacts = bundle.artifacts,
                outputRootPath = outputRoot.toString(),
            )

            Files.delete(outputRoot.resolve(missingArtifactPath))

            repository.isComplete(outputRoot.toString()) shouldBe false
        }
    }

    "symlink output rootを拒否してlink先へartifactを書き込まない" {
        val parent = Files.createTempDirectory("window-layout-symlink-root")
        val externalDirectory = parent.resolve("external")
        val outputRootLink = parent.resolve("output-link")
        Files.createDirectory(externalDirectory)
        Files.createSymbolicLink(outputRootLink, externalDirectory)
        val bundle = fixedDummyBundle()

        shouldThrow<IllegalArgumentException> {
            WindowLayoutOutputRepository().write(
                canonicalGraph = bundle.canonicalGraph,
                manifest = bundle.manifest,
                windowLayoutArtifacts = bundle.artifacts,
                outputRootPath = outputRootLink.toString(),
            )
        }

        Files.list(externalDirectory).use { entries -> entries.count() shouldBe 0L }
    }

    "window namespace中のsymlinkを拒否してlink先へartifactを書き込まない" {
        val outputRoot = Files.createTempDirectory("window-layout-window-symlink")
        val externalDirectory = Files.createTempDirectory("window-layout-external")
        Files.createSymbolicLink(outputRoot.resolve("windows"), externalDirectory)
        val bundle = fixedDummyBundle()
        val firstEntry = bundle.manifest.windows.first()
        val firstArtifact = bundle.artifacts.first()

        shouldThrow<IllegalArgumentException> {
            WindowLayoutArtifactRepository().write(
                canonicalGraph = bundle.canonicalGraph,
                manifestEntry = firstEntry,
                artifact = firstArtifact,
                outputRoot = outputRoot,
            )
        }

        Files.list(externalDirectory).use { entries -> entries.count() shouldBe 0L }
    }

    "manifestの全window mode artifactが揃わない出力を開始しない" {
        val outputRoot = Files.createTempDirectory("window-layout-missing-artifact")
        val bundle = fixedDummyBundle()

        shouldThrow<IllegalArgumentException> {
            WindowLayoutOutputRepository().write(
                canonicalGraph = bundle.canonicalGraph,
                manifest = bundle.manifest,
                windowLayoutArtifacts = bundle.artifacts.dropLast(1),
                outputRootPath = outputRoot.toString(),
            )
        }

        Files.list(outputRoot).use { entries -> entries.count() shouldBe 0L }
    }

    "manifestはrootと混在しないcanonicalなwindow相対pathだけをartifact保存先にできる" {
        val outputRoot = Files.createTempDirectory("window-layout-namespace")
        val bundle = fixedDummyBundle()
        val nonCanonicalManifest = WindowManifest(
            boneModes = bundle.manifest.boneModes,
            windows = bundle.manifest.windows.map { entry ->
                WindowManifestEntry(
                    windowId = entry.windowId,
                    startIndex = entry.startIndex,
                    timestamps = entry.timestamps,
                    containedEventGroupIds = entry.containedEventGroupIds,
                    layoutPaths = mapOf("overview" to "other-directory/${entry.windowId.value}"),
                )
            },
        )

        shouldThrow<IllegalArgumentException> {
            WindowLayoutOutputRepository().write(
                canonicalGraph = bundle.canonicalGraph,
                manifest = nonCanonicalManifest,
                windowLayoutArtifacts = bundle.artifacts,
                outputRootPath = outputRoot.toString(),
            )
        }

        Files.list(outputRoot).use { entries -> entries.count() shouldBe 0L }
    }
})

private data class FixedDummyBundle(
    val canonicalGraph: domain.model.evolution.CommunityEvolutionGraph,
    val manifest: WindowManifest,
    val artifacts: List<WindowLayoutArtifact>,
)

private fun fixedDummyBundle(): FixedDummyBundle {
    val firstTimestamp = Timestamp(0)
    val secondTimestamp = Timestamp(1)
    val firstSnapshot = snapshot(firstTimestamp, "c0", "n0")
    val secondSnapshot = snapshot(secondTimestamp, "c1", "n1")
    val canonicalGraph = CommunityEvolutionGraphFactory().create(
        DynamicGraph(
            timestamps = listOf(firstTimestamp, secondTimestamp),
            graphByTimestamp = mapOf(firstTimestamp to firstSnapshot, secondTimestamp to secondSnapshot),
        )
    )
    val firstWindowId = WindowId("window-index-0__range-0-0")
    val secondWindowId = WindowId("window-index-1__range-1-1")
    val manifest = WindowManifest(
        boneModes = listOf("overview"),
        windows = listOf(
            manifestEntry(firstWindowId, 0, firstTimestamp),
            manifestEntry(secondWindowId, 1, secondTimestamp),
        ),
    )
    return FixedDummyBundle(
        canonicalGraph = canonicalGraph,
        manifest = manifest,
        artifacts = listOf(
            fixedDummyArtifact(firstWindowId, firstTimestamp, "c0", "n0"),
            fixedDummyArtifact(secondWindowId, secondTimestamp, "c1", "n1"),
        ),
    )
}

private fun manifestEntry(windowId: WindowId, startIndex: Int, timestamp: Timestamp): WindowManifestEntry =
    WindowManifestEntry(
        windowId = windowId,
        startIndex = startIndex,
        timestamps = listOf(timestamp.value),
        containedEventGroupIds = emptyList(),
        layoutPaths = mapOf("overview" to WindowOutputNamespace.layoutDirectory(windowId, "overview")),
    )

private fun snapshot(timestamp: Timestamp, communityIdValue: String, nodeIdValue: String): GraphSnapshot {
    val node = Node(NodeId(nodeIdValue))
    val communityId = CommunityId(communityIdValue)
    return GraphSnapshot(
        timestamp = timestamp,
        communities = listOf(Community(communityId, listOf(node))),
        nodesByMetaNodeIds = mapOf(MetaNodeId(communityIdValue) to listOf(node.id)),
        nodes = listOf(node),
        edges = emptyList(),
    )
}

private fun fixedDummyLayout(
    timestamp: Timestamp,
    communityIdValue: String,
    nodeIdValue: String,
): DynamicGraphLayout {
    val communityMetaNodeId = MetaNodeId(communityIdValue)
    val globalMetaNodeId = MetaNodeId("global-$communityIdValue")
    val globalLayout = GlobalLayout(
        coordinates = mapOf(
            globalMetaNodeId to MetaNodeLayout(globalMetaNodeId, Coordinate(10.0, 20.0))
        ),
        edges = emptyList(),
        transitionEdges = emptyList(),
        bone = Bone(emptyList(), emptyList(), emptyList(), emptyMap()),
    )
    val nodeId = NodeId(nodeIdValue)
    val localLayout = LocalLayout(
        nodeLayouts = listOf(NodeLayout(nodeId, Coordinate(1.0, 2.0))),
        metanodeCoordinates = mapOf(communityMetaNodeId to Coordinate(1.0, 2.0)),
        edges = emptyList(),
        metanodeIdByNodeId = mapOf(nodeId to communityMetaNodeId),
    )
    return DynamicGraphLayout(globalLayout, mapOf(timestamp to localLayout))
}

private fun fixedDummyArtifact(
    windowId: WindowId,
    timestamp: Timestamp,
    communityIdValue: String,
    nodeIdValue: String,
): WindowLayoutArtifact {
    val dynamicGraphLayout = fixedDummyLayout(timestamp, communityIdValue, nodeIdValue)
    val initialGlobalLayout = dynamicGraphLayout.globalLayout.copy(
        coordinates = dynamicGraphLayout.globalLayout.coordinates.mapValues { (_, layout) ->
            layout.copy(coordinate = Coordinate(30.0, 40.0))
        },
    )
    return WindowLayoutArtifact(
        windowId = windowId,
        boneModeSerializedName = "overview",
        initialGlobalLayout = initialGlobalLayout,
        dynamicGraphLayout = dynamicGraphLayout,
        layoutOptimizationMetrics = listOf(
            LayoutOptimizationMetrics(
                iteration = 0,
                stress = 1.0,
                crossingLoss = 2.0,
                overlapPenalty = 3.0,
                angularLoss = 4.0,
                edgeLengthDeviation = 5.0,
                transitionDisplacement = 6.0,
                totalLoss = 7.0,
            ),
        ),
    )
}
