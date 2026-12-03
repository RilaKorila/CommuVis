package domain.model

import domain.model.community.Community
import domain.model.community.CommunityId
import domain.model.id.MetaNodeId
import domain.model.id.NodeId

/** Holds the graph and community detection result at each timestamp. */
data class GraphSnapshot(
    val timestamp: Timestamp,
    val communities: List<Community>,
    val nodesByMetaNodeIds: Map<MetaNodeId, List<NodeId>>,
    val nodes: List<Node>,
    val edges: List<Edge>,
) {
    init {
        require(communities.map { it.id }.distinct().size == communities.size) {
            "community IDs must be unique at timestamp ${timestamp.value}"
        }

        val communityByNode = mutableMapOf<NodeId, CommunityId>()
        communities.forEach { community ->
            community.nodes.forEach { node ->
                require(communityByNode.put(node.id, community.id) == null) {
                    "node ${node.id.value} belongs to multiple communities at timestamp ${timestamp.value}"
                }
            }
        }
    }
}
