package domain.service.layout

import domain.model.Bone
import domain.model.MetaNodeLayout
import domain.model.layout.Coordinate
import domain.model.layout.DynamicGraphLayout
import domain.model.layout.GlobalLayout
import domain.model.evolution.CommunityEvolutionGraph
import infrastructure.repository.LayoutRepository
import org.gephi.graph.api.GraphController
import org.gephi.layout.plugin.forceAtlas2.ForceAtlas2Builder
import org.gephi.project.api.ProjectController
import org.openide.util.Lookup
import org.gephi.graph.api.Node as GephiNode

class LayoutService {
    private val layoutRepository = LayoutRepository()

    companion object {
        private const val DEFAULT_EDGE_TYPE = 0
        private const val META_NODE_BASE_SIZE = 1.2
        private const val FORCE_ATLAS2_MAX_ITERATIONS = 300
        private const val FORCE_ATLAS2_ADJUST_SIZE_FLAG = true

        // The default is 1.0.
        // Heavier edges attract more strongly, tightening strong clusters while leaving weakly linked ones farther apart.
        private const val FORCE_ATLAS2_EDGE_WEIGHT_INFLUENCE = 1.2
        // Repulsion strength. Smaller values let nodes move closer together.
        private const val FORCE_ATLAS2_SCALING_RATIO = 0.8
        // Attraction toward the center. Larger values pull the overall layout together.
        private const val FORCE_ATLAS2_GRAVITY = 1.5
    }

    /**
     * Build the Global Layout using the MetaNodes selected for the Bone.
     * Use ForceAtlas2 for the layout.
     */
    fun generateGlobalLayout(bone: Bone): GlobalLayout {
        val projectController = Lookup.getDefault().lookup(ProjectController::class.java)
        projectController.newProject()

        val graphModel = Lookup.getDefault().lookup(GraphController::class.java).graphModel
        val graph = graphModel.undirectedGraph
        val nodeFactory = graphModel.factory()

        // Pair each MetaNode ID with a node so ForceAtlas2 can treat it as a single node.
        val graphNodeById: Map<String, GephiNode> = bone.metaNodes.associate { metaNode ->
            val graphNode = nodeFactory.newNode(metaNode.id.value).apply {
                // Set each MetaNode's initial size according to its importance.
                setSize((META_NODE_BASE_SIZE + metaNode.weight).toFloat())
            }
            graph.addNode(graphNode)
            metaNode.id.value to graphNode
        }

        bone.structuralMetaEdges.forEach { metaEdge ->
            val source = graphNodeById[metaEdge.source.value] ?: return@forEach
            val target = graphNodeById[metaEdge.target.value] ?: return@forEach

            // Create edges.
            val edge = nodeFactory.newEdge(
                source,
                target,
                DEFAULT_EDGE_TYPE,
                metaEdge.weight.toDouble(),
                false
            )

            // Add the edge if it is new.
            if (!graph.contains(edge)) {
                graph.addEdge(edge)
            }
        }

        val layout = ForceAtlas2Builder().buildLayout().apply {
            setGraphModel(graphModel)
            resetPropertiesValues()
            setAdjustSizes(FORCE_ATLAS2_ADJUST_SIZE_FLAG)
            setEdgeWeightInfluence(FORCE_ATLAS2_EDGE_WEIGHT_INFLUENCE)
            setScalingRatio(FORCE_ATLAS2_SCALING_RATIO)
            setGravity(FORCE_ATLAS2_GRAVITY)
        }

        layout.initAlgo()
        repeat(FORCE_ATLAS2_MAX_ITERATIONS) {
            if (!layout.canAlgo()) return@repeat
            layout.goAlgo()
        }
        layout.endAlgo()

        val coordinates = bone.metaNodes.associate { metaNode ->
            val graphNode = requireNotNull(graphNodeById[metaNode.id.value]){
                // Throw if the value is null.
                "id が ${metaNode.id.value} の MetaNode が見つかりません"
            }

            val coordinate = Coordinate(x = graphNode.x().toDouble(), y = graphNode.y().toDouble())
            metaNode.id to MetaNodeLayout(metaNode.id, coordinate)
        }

        return GlobalLayout(
            coordinates = coordinates,
            edges = bone.structuralMetaEdges,
            transitionEdges = bone.transitionMetaEdges,
            bone = bone,
        )
    }


    /**
     * Write the generated layout to the specified directory.
     */
    fun generateOutput(
        dynamicGraphLayout: DynamicGraphLayout,
        communityEvolutionGraph: CommunityEvolutionGraph,
        outputPath: String,
    ): String {
        return layoutRepository.generateD3Json(dynamicGraphLayout, communityEvolutionGraph, outputPath)
    }

    /**
     * Write the Global Layout to a single file for debugging.
     */
    fun generateGlobalLayoutOutput(
        globalLayout: GlobalLayout,
        outputPath: String,
        fileName: String = "graph-global.json",
    ): String {
        return layoutRepository.generateD3JsonForDebugging(globalLayout, outputPath, fileName)
    }


}
