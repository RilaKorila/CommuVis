package infrastructure.serialization

import domain.model.Bone
import domain.model.DynamicGraph
import domain.model.Edge
import domain.model.GraphSnapshot
import domain.model.MetaNodeLayout
import domain.model.Node
import domain.model.NodeLayout
import domain.model.Timestamp
import domain.model.bone.BoneBoundaryPolicy
import domain.model.bone.BoneExtractionMode
import domain.model.bone.BoneExtractionOptions
import domain.model.bone.BoneSelectionReason
import domain.model.bone.TimestampRange
import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.community.MetaNode
import domain.model.id.MetaNodeId
import domain.model.id.NodeId
import domain.model.layout.Coordinate
import domain.model.layout.DynamicGraphLayout
import domain.model.layout.GlobalLayout
import domain.model.layout.LocalLayout
import domain.model.window.WindowId
import domain.model.window.WindowManifest
import domain.model.window.WindowManifestEntry
import domain.model.window.WindowOutputNamespace
import domain.service.evolution.CommunityEvolutionGraphFactory
import infrastructure.repository.CommunityTransitionGraphRepository
import infrastructure.repository.LayoutRepository
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe
import kotlinx.serialization.json.Json
import java.nio.file.Files

class SerializedArtifactBundleFixtureTest : StringSpec({
    "Kotlin serializerが後続loader共有の完全なwindow artifact fixtureを生成する" {
        val outputRoot = Files.createTempDirectory("window-artifact-bundle-contract")
        val timestamp = Timestamp(0)
        val nodes = listOf(Node(NodeId("n1")), Node(NodeId("n2")))
        val communityId = CommunityId("c0")
        val localMetaNodeId = MetaNodeId(communityId.value)
        val dynamicMetaNodeId = MetaNodeId("dyn-0")
        val edge = Edge(NodeId("n1"), NodeId("n2"))
        val snapshot = GraphSnapshot(
            timestamp = timestamp,
            communities = listOf(Community(communityId, nodes)),
            nodesByMetaNodeIds = mapOf(localMetaNodeId to nodes.map(Node::id)),
            nodes = nodes,
            edges = listOf(edge),
        )
        val canonicalGraph = CommunityEvolutionGraphFactory().create(
            DynamicGraph(listOf(timestamp), mapOf(timestamp to snapshot))
        )
        val extractionOptions = BoneExtractionOptions(
            mode = BoneExtractionMode.OVERVIEW,
            timestampRange = TimestampRange(timestamp, timestamp),
            boneBudget = 1.0,
            boundaryPolicy = BoneBoundaryPolicy.STRICT,
        )
        val bone = Bone(
            metaNodes = listOf(MetaNode(dynamicMetaNodeId, 2.0)),
            structuralMetaEdges = emptyList(),
            transitionMetaEdges = emptyList(),
            scores = mapOf(communityId to 2.0),
            extractionOptions = extractionOptions,
            selectionReasonsByMetaNodeId = mapOf(
                dynamicMetaNodeId to setOf(BoneSelectionReason.OVERVIEW_SCORE)
            ),
            selectionScoresByMetaNodeId = mapOf(dynamicMetaNodeId to 2.0),
            layoutWeightsByMetaNodeId = mapOf(dynamicMetaNodeId to 2.0),
        )
        val globalLayout = GlobalLayout(
            coordinates = mapOf(
                dynamicMetaNodeId to MetaNodeLayout(dynamicMetaNodeId, Coordinate(10.0, 20.0))
            ),
            edges = emptyList(),
            transitionEdges = emptyList(),
            bone = bone,
        )
        val localLayout = LocalLayout(
            nodeLayouts = listOf(
                NodeLayout(NodeId("n1"), Coordinate(1.0, 2.0)),
                NodeLayout(NodeId("n2"), Coordinate(3.0, 4.0)),
            ),
            metanodeCoordinates = mapOf(localMetaNodeId to Coordinate(2.0, 3.0)),
            edges = listOf(edge),
            metanodeIdByNodeId = nodes.associate { it.id to localMetaNodeId },
        )
        val layout = DynamicGraphLayout(globalLayout, mapOf(timestamp to localLayout))
        val windowId = WindowId("window-index-0__range-0-0")
        val layoutRelativePath = WindowOutputNamespace.layoutDirectory(windowId, "overview")
        val layoutOutputPath = outputRoot.resolve(layoutRelativePath)
        val manifest = WindowManifest(
            boneModes = listOf("overview"),
            windows = listOf(
                WindowManifestEntry(
                    windowId = windowId,
                    startIndex = 0,
                    timestamps = listOf(0),
                    containedEventGroupIds = emptyList(),
                    layoutPaths = mapOf("overview" to layoutRelativePath),
                )
            ),
        )

        CommunityTransitionGraphRepository().write(canonicalGraph, outputRoot.toString())
        Files.writeString(
            outputRoot.resolve(WindowOutputNamespace.MANIFEST_PATH),
            WindowManifestJsonCodec.encode(manifest),
        )
        LayoutRepository().apply {
            generateD3Json(layout, canonicalGraph, layoutOutputPath.toString())
            generateD3JsonForDebugging(
                globalLayout,
                layoutOutputPath.toString(),
                WindowOutputNamespace.GLOBAL_LAYOUT_BEFORE_FILE_NAME,
            )
            generateD3JsonForDebugging(
                globalLayout,
                layoutOutputPath.toString(),
                WindowOutputNamespace.GLOBAL_LAYOUT_AFTER_FILE_NAME,
            )
        }

        REQUIRED_FIXTURE_PATHS.forEach { relativePath ->
            val actual = Json.parseToJsonElement(Files.readString(outputRoot.resolve(relativePath)))
            val fixture = Json.parseToJsonElement(readFixture(relativePath))
            actual shouldBe fixture
        }
    }
})

private val REQUIRED_FIXTURE_PATHS = listOf(
    WindowOutputNamespace.CANONICAL_GRAPH_PATH,
    WindowOutputNamespace.MANIFEST_PATH,
    "windows/window-index-0__range-0-0/overview/graph-0.json",
    "windows/window-index-0__range-0-0/overview/graph-global-before.json",
    "windows/window-index-0__range-0-0/overview/graph-global-after.json",
)

private fun readFixture(relativePath: String): String = checkNotNull(
    SerializedArtifactBundleFixtureTest::class.java.getResource(
        "/contracts/window-layout-bundle/$relativePath"
    )
).readText()
