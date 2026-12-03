package domain.service.layout

import domain.model.Bone
import domain.model.MetaNodeLayout
import domain.model.community.MetaEdge
import domain.model.community.MetaNode
import domain.model.id.MetaEdgeId
import domain.model.id.MetaNodeId
import domain.model.layout.Coordinate
import domain.model.layout.GlobalLayout
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.collections.shouldContainExactly
import io.kotest.matchers.shouldBe

class OptimizeLayoutServiceTest : StringSpec({
    "最適化前と各反復後の評価値を返す" {
        val first = MetaNodeId("first")
        val second = MetaNodeId("second")
        val third = MetaNodeId("third")
        val globalLayout = GlobalLayout(
            coordinates = mapOf(
                first to MetaNodeLayout(first, Coordinate(0.0, 0.0)),
                second to MetaNodeLayout(second, Coordinate(10.0, 0.0)),
                third to MetaNodeLayout(third, Coordinate(0.0, 10.0)),
            ),
            edges = listOf(
                MetaEdge(MetaEdgeId("first-second"), first, second, 1),
                MetaEdge(MetaEdgeId("second-third"), second, third, 1),
            ),
            transitionEdges = emptyList(),
            bone = Bone(
                metaNodes = listOf(MetaNode(first, 1.0), MetaNode(second, 1.0), MetaNode(third, 1.0)),
                structuralMetaEdges = emptyList(),
                transitionMetaEdges = emptyList(),
                scores = emptyMap(),
            ),
        )

        val result = OptimizeLayoutService().executeWithMetrics(globalLayout)

        result.metrics.map { it.iteration } shouldContainExactly (0..200).toList()
        result.metrics.first().stress.isFinite() shouldBe true
        result.metrics.last().totalLoss.isFinite() shouldBe true
        result.globalLayout.coordinates.keys shouldBe globalLayout.coordinates.keys
    }
})
