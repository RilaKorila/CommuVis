package domain.model.layout

import domain.model.Timestamp

data class DynamicGraphLayout(
    val globalLayout: GlobalLayout,
    val localLayoutByTimestamp: Map<Timestamp, LocalLayout>,
)
