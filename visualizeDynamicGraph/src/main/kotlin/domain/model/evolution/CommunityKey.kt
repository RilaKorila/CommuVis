package domain.model.evolution

import domain.model.Timestamp
import domain.model.community.CommunityId

/** Key that uniquely identifies a community at a timestamp. */
data class CommunityKey(
    val timestamp: Timestamp,
    val communityId: CommunityId,
)
