package domain.service

import domain.model.DynamicGraph
import infrastructure.repository.DynamicGraphRepository

class DynamicGraphService(
    private val dynamicGraphRepository: DynamicGraphRepository = DynamicGraphRepository(),
) {
    fun getData(dictPath: String): DynamicGraph {
        return dynamicGraphRepository.execute(dictPath)
    }
}
