package domain.model.community

import domain.model.Node

/**
 * A community.
 */
data class Community(
    val id: CommunityId,
    val nodes: List<Node>,
) {
    init {
        require(id.value.isNotBlank()) { "communityId must not be blank" }
        require(nodes.isNotEmpty()) { "community must contain at least one node" }
        require(nodes.none { it.id.value.isBlank() }) { "nodeId must not be blank" }
        require(nodes.map { it.id }.distinct().size == nodes.size) {
            "community node IDs must be unique"
        }
    }
}
