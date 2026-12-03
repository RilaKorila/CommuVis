package infrastructure.mapper

import domain.model.DynamicGraph
import domain.model.Edge
import domain.model.GraphSnapshot
import domain.model.Node
import domain.model.id.MetaNodeId
import domain.model.id.NodeId
import domain.model.Timestamp
import domain.model.community.Community
import domain.model.community.CommunityId
import infrastructure.repository.DynamicGraphRepository.GraphComponents
import infrastructure.repository.DynamicGraphRepository.TimestampedGraphComponents

object DynamicGraphMapper {
    fun toDynamicGraph(graphComponentsByTimestamp: List<TimestampedGraphComponents>): DynamicGraph {
        val timestamps = graphComponentsByTimestamp.map { Timestamp(it.timestamp) }
        val graphByTimestamp = graphComponentsByTimestamp.associate { timestamped ->
            val timestamp = Timestamp(timestamped.timestamp)
            timestamp to toGraphSnapshot(timestamp, timestamped.components)
        }

        return DynamicGraph(
            timestamps = timestamps,
            graphByTimestamp = graphByTimestamp,
        )
    }

    private fun toGraphSnapshot(
        timestamp: Timestamp,
        graphComponents: GraphComponents,
    ): GraphSnapshot {
        val allNodeIds = (
            graphComponents.nodeToCommunity.keys +
                graphComponents.edges.flatMap { edge -> listOf(edge.first, edge.second) }
            )
            .distinct()
            .sorted()
        val nodes = allNodeIds.map { nodeId -> Node(NodeId(nodeId)) }

        val communityToNodes = graphComponents.nodeToCommunity.entries.groupBy(
            keySelector = { it.value },
            valueTransform = { it.key },
        )
        val communities = communityToNodes.entries
            .sortedBy { it.key }
            .map { (communityId, nodeIds) ->
                Community(
                    id = CommunityId(communityId),
                    nodes = nodeIds.sorted().map { nodeId -> Node(NodeId(nodeId)) },
                )
            }
        val nodesByMetaNodeIds: Map<MetaNodeId, List<NodeId>> = communityToNodes.entries
            .sortedBy { it.key }
            .associate { (communityId, nodes) ->
                MetaNodeId(communityId) to nodes.sorted().map { nodeId -> NodeId(nodeId) }
            }

        val edges = graphComponents.edges.map { (source, target) ->
            Edge(source = NodeId(source), target = NodeId(target))
        }

        return GraphSnapshot(
            timestamp = timestamp,
            communities = communities,
            nodesByMetaNodeIds = nodesByMetaNodeIds,
            nodes = nodes,
            edges = edges,
        )
    }
}
