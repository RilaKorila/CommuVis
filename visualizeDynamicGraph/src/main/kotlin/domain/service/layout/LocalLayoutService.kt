package domain.service.layout

import domain.model.*
import domain.model.id.MetaNodeId
import domain.model.id.NodeId
import domain.model.community.CommunityId
import domain.model.layout.Coordinate
import domain.model.layout.DynamicGraphLayout
import domain.model.layout.GlobalLayout
import domain.model.layout.LocalLayout
import domain.model.evolution.CommunityEvolutionGraph
import domain.model.evolution.CommunityKey
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin
import kotlin.random.Random

class LocalLayoutService {
    // Keep the random generator as a field so getRandomCoordinate does not reset it on every call.
    private val rng = Random.Default

    companion object {
        private const val CLUSTER_NODE_DISTANCE = 0.10
        private const val KEY_EMPHASIS = 0.0
        private const val JITTER_RADIUS = 0.2
    }

    /**
     * Use the Global Layout to compute the Local Layout at each timestamp.
     */
    fun generateDynamicGraphLayout(
        dynamicGraph: DynamicGraph,
        globalLayout: GlobalLayout,
        communityEvolutionGraph: CommunityEvolutionGraph,
    ): DynamicGraphLayout {

        val dynamicCommunityIdByLocalCommunityIdByTimestamp = communityEvolutionGraph.communities
            .groupBy { it.key.timestamp }
            .mapValues { (_, communities) ->
                communities.associate { it.key.communityId to it.dynamicCommunityId }
            }
        var previousCoordinatesByDynamicCommunityId: Map<String, Coordinate> = emptyMap()
        val localLayoutMap: Map<Timestamp, LocalLayout> = dynamicGraph.timestamps.associateWith { timestamp ->
            val graphSnapshot = requireNotNull(dynamicGraph.graphByTimestamp[timestamp])
            val dynamicCommunityIdByLocalCommunityId =
                dynamicCommunityIdByLocalCommunityIdByTimestamp[timestamp].orEmpty()
            val currentLocalLayout = generateLocalLayout(
                graphSnapshot,
                timestamp,
                globalLayout,
                previousCoordinatesByDynamicCommunityId,
                dynamicCommunityIdByLocalCommunityId,
            )
            previousCoordinatesByDynamicCommunityId = currentLocalLayout.metanodeCoordinates
                .entries.associate { (localMetaNodeId, coordinate) ->
                    val dynamicCommunityId = requireNotNull(
                        dynamicCommunityIdByLocalCommunityId[CommunityId(localMetaNodeId.value)]
                    ) {
                        "dynamic community ID is missing for timestamp ${timestamp.value}, " +
                            "community ${localMetaNodeId.value}"
                    }
                    dynamicCommunityId to coordinate
                }
            currentLocalLayout
        }

        return DynamicGraphLayout(
            globalLayout = globalLayout,
            localLayoutByTimestamp = localLayoutMap,
        )
    }

    /**
     * Build the Local Layout at the requested timestamp.
     * Lay out MetaNodes first and then their member nodes.
     * Reuse positions from the Global Layout where available and place the remaining MetaNodes in free space.
     */
    private fun generateLocalLayout(
        graphSnapshot: GraphSnapshot,
        timestamp: Timestamp,
        globalLayout: GlobalLayout,
        previousCoordinatesByDynamicCommunityId: Map<String, Coordinate>,
        dynamicCommunityIdByLocalCommunityId: Map<CommunityId, String>,
    ): LocalLayout {

        // Use the Global Layout to find positions for the MetaNodes present at the requested timestamp.


        // Lay out the member nodes of each MetaNode and collect the results.
        val metanodeIds = graphSnapshot.nodesByMetaNodeIds.keys.toList()
        val metanodeLayouts = generateMetaNodeLayout(
            metanodeIds,
            timestamp,
            globalLayout,
            previousCoordinatesByDynamicCommunityId,
            dynamicCommunityIdByLocalCommunityId,
        )

        val nodeLayouts = metanodeLayouts.flatMap { metaNodeLayout ->
            graphSnapshot.nodesByMetaNodeIds[metaNodeLayout.id]
                ?.let{ nodes ->
                    // Process the member nodes if the collection is present.
                    generateNodeLayoutInMetaNode(nodes, metaNodeLayout)
                }
                ?:run{
                    println("${metaNodeLayout.id} に対応する nodes はありません")
                    emptyList()
                }
        }

        val metanodeIdByNodeId = graphSnapshot.nodesByMetaNodeIds.entries
            .flatMap { (metaNodeId, nodeIds) ->
                nodeIds.map { nodeId -> nodeId to metaNodeId }
            }
            .toMap()

        return LocalLayout(
            nodeLayouts = nodeLayouts,
            metanodeCoordinates = metanodeLayouts.associate { it.id to it.coordinate },
            edges = graphSnapshot.edges,
            metanodeIdByNodeId = metanodeIdByNodeId
        )
    }


    /**
     * Lay out the MetaNodes.
     */
    private fun generateMetaNodeLayout(
        metaNodeIds: List<MetaNodeId>,
        timestamp: Timestamp,
        globalLayout: GlobalLayout,
        previousCoordinatesByDynamicCommunityId: Map<String, Coordinate>,
        dynamicCommunityIdByLocalCommunityId: Map<CommunityId, String>,
    ): List<MetaNodeLayout> {
        return metaNodeIds.map { localMetaNodeId ->
            val dynamicCommunityId = requireNotNull(
                dynamicCommunityIdByLocalCommunityId[CommunityId(localMetaNodeId.value)]
            ) {
                "dynamic community ID is missing for timestamp ${timestamp.value}, " +
                    "community ${localMetaNodeId.value}"
            }
            val dynamicMetaNodeId = MetaNodeId(dynamicCommunityId)
            val coordinate = globalLayout.coordinates[dynamicMetaNodeId]?.coordinate
                ?: previousCoordinatesByDynamicCommunityId[dynamicCommunityId]
                ?: computeAnchorCoordinate(dynamicMetaNodeId, globalLayout)

            MetaNodeLayout(
                id = localMetaNodeId,
                coordinate = coordinate,
            )
        }
    }

    /**
     * Use each MetaNode position to lay out its member nodes.
     *
     * See Mesh.java in Koala-manygen/src/ocha/itolab/koala/core/mesh/.
     *
     * Algorithm overview
     * - For a single member node, use the MetaNode coordinates directly.
     * - For multiple member nodes, arrange them in concentric circles centered at the MetaNode.
     *
     * Circular placement
     * - Place nodes on concentric layers with capacities given by LAYER_NUMNODES (6, 18, 36, 60, and so on).
     * - Give each layer a radius of layerDistance * (j + 1) and space its nodes evenly along the circle.
     * - Compute the positions with angle theta = 2 pi * k / nlnodes.
     *     x = pos[0] + cos(theta) * layerDistance * (j+1)
     *     y = pos[1] + sin(theta) * layerDistance * (j+1)
     */
    private fun generateNodeLayoutInMetaNode(
        nodes: List<NodeId>,
        metaNode: MetaNodeLayout,
    ): List<NodeLayout> {

        // Return an empty layout when the MetaNode has no member nodes.
        if (nodes.isEmpty()) return emptyList()

        val centerCoordinate: Coordinate = metaNode.coordinate

        // Place a single member node at the MetaNode coordinates.
        if (nodes.size == 1) {
            return listOf(NodeLayout(id = nodes.first(), coordinate = centerCoordinate))
        }

        val layerDistance = CLUSTER_NODE_DISTANCE * (1.0 - KEY_EMPHASIS)
        val layouts = ArrayList<NodeLayout>(nodes.size)

        var layerIndex = 0
        while (true) {

            // Continue until there are no more nodes to place.
            val nodesInLayer = if (layerIndex == 0) {
                minOf(nodes.size, cumulativeLayerNodeCount(0))
            } else {
                // Cumulative node capacity through the previous layer.
                val prevCumulative = cumulativeLayerNodeCount(layerIndex - 1)
                // Cumulative node capacity through the current layer.
                val currentCumulative = cumulativeLayerNodeCount(layerIndex)

                if (nodes.size >= currentCumulative) { // If some nodes still do not fit through this layer, fill it to capacity.
                    // Its capacity is the difference between the current and previous cumulative capacities.
                    currentCumulative - prevCumulative
                } else {
                    // If the remaining nodes fit, place exactly that many in this layer.
                    nodes.size - prevCumulative
                }
            }

            // Stop after every node has been placed.
            if (nodesInLayer <= 0) break

            val radius = layerDistance * (layerIndex + 1).toDouble()
            val baseIndex = if (layerIndex == 0) 0 else cumulativeLayerNodeCount(layerIndex - 1)

            // Position the nodes assigned to this layer.
            for (k in 0 until nodesInLayer) {
                val nodeId = nodes[baseIndex + k]
                val theta = 2.0 * PI * k.toDouble() / nodesInLayer.toDouble()
                val coordinate = Coordinate(
                    x = centerCoordinate.x + cos(theta) * radius,
                    y = centerCoordinate.y + sin(theta) * radius,
                )
                layouts.add(NodeLayout(id = nodeId, coordinate = coordinate))
            }
            layerIndex++
        }

        return layouts
    }

    /**
     * Calculate the cumulative capacity through a given layer.
     */
    private fun cumulativeLayerNodeCount(layerIndex: Int): Int {
        // Node capacity of each layer.
        // 6, 18, 36, 60, 90, 126, 168, 216, 270, 330, 396, 468, ...
        return 3 * (layerIndex + 1) * (layerIndex + 2)
    }

    /**
     * Compute anchor(v) as the weighted centroid of adjacent Bone nodes.
     *
     * Use the Bone MetaEdges to find neighbors of the specified MetaNode ID.
     * Only include neighbors that are part of the Bone.
     */
    fun computeAnchorCoordinate(
        metanodeId: MetaNodeId,
        globalLayout: GlobalLayout,
    ): Coordinate {
        val boneNodeIds = globalLayout.coordinates.keys
        val bonePos = globalLayout.coordinates
        var sumW = 0.0
        var sum = Coordinate(0.0, 0.0)

        for (edge in globalLayout.edges) {
            val neighborId = when (metanodeId) {
                edge.source -> edge.target
                edge.target -> edge.source
                else -> continue
            }
            if (neighborId !in boneNodeIds) continue

            val neighborPos = bonePos[neighborId]?.coordinate
                ?: error("globalLayout.coordinates does not contain position for bone node ${neighborId.value}")
            val w = edge.weight.toDouble().coerceAtLeast(0.0)
            if (w == 0.0) continue

            sumW += w
            sum += (Coordinate(neighborPos.x, neighborPos.y) * w)
        }

        // Return the weighted mean when sumW is positive, meaning v has at least one Bone neighbor.
        val anchor = if (sumW > 0.0) sum / sumW else getRandomCoordinate(bonePos, JITTER_RADIUS)

        // Return the result as a Coordinate.
        return anchor
    }

    /**
     * Return the centroid of all Bone nodes with a small random perturbation.
     */
    fun getRandomCoordinate(
        bonePos: Map<MetaNodeId, MetaNodeLayout>,
        jitterRadius: Double,
    ): Coordinate {
        // precompute centroid once
        val centroid = run {
            require(bonePos.isNotEmpty()) { "bonePos is empty; cannot fallback to centroid." }
            var sum = Coordinate(0.0, 0.0)
            for (p in bonePos.values) {
                sum += Coordinate(p.coordinate.x, p.coordinate.y)
            }
            sum / bonePos.size.toDouble()
        }

        // uniform angle + small radius
        val theta = rng.nextDouble() * 2.0 * Math.PI
        val r = rng.nextDouble() * jitterRadius

        return Coordinate(
            centroid.x + r * cos(theta),
            centroid.y + r * sin(theta)
        )
    }
}
