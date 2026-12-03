package domain.service.layout

import java.util.ArrayDeque
import domain.model.MetaNodeLayout
import domain.model.community.MetaEdge
import domain.model.community.MetaNode
import domain.model.id.MetaNodeId
import domain.model.layout.Coordinate
import domain.model.layout.GlobalLayout
import domain.model.layout.LayoutOptimizationMetrics
import domain.model.layout.LayoutOptimizationResult

class OptimizeLayoutService {

    /**
     * Compatibility entry point that optimizes the Global Layout and returns the final positions.
     *
     * Call [executeWithMetrics] when metrics for each iteration are needed.
     */
    fun execute(globalLayout: GlobalLayout): GlobalLayout = executeWithMetrics(globalLayout).globalLayout

    /**
     * Optimize the Global Layout and return its final form and metrics for all iterations.
     *
     * The first entry in [LayoutOptimizationResult.metrics] is iteration 0, before optimization.
     * Later entries record the state immediately after each coordinate update in iteration order.
     */
    fun executeWithMetrics(globalLayout: GlobalLayout): LayoutOptimizationResult {
        // Convert to mutable data.
        val metanodePositions: MutableMap<MetaNodeId, Vec2> =
            globalLayout.coordinates.mapValues { (_, layout) ->
                Vec2(layout.coordinate.x, layout.coordinate.y)
            }.toMutableMap()

        // Prepare the data for optimization.
        val shortestPath = computeAllPairsShortestPath(globalLayout.edges)

        val transitionEdges = globalLayout.transitionEdges.associate {
            (it.source to it.target) to it.weight.toDouble()
        }

        val radiusByMetaNode = computeRadiusByMetaNode(globalLayout.bone.metaNodes)

        // Run the optimization.
        val metrics = optimizeLayout(
            positions = metanodePositions,
            structuralEdges = globalLayout.edges,
            shortestPath = shortestPath,
            transitionEdges = transitionEdges,
            radiusByMetaNode = radiusByMetaNode
        )

        // Convert the result back to immutable data.
        val newCoordinates = metanodePositions.map { (id, vec) ->
            id to MetaNodeLayout(
                id,
                Coordinate(vec.x, vec.y)
            )
        }.toMap()

        return LayoutOptimizationResult(
            globalLayout = globalLayout.copy(coordinates = newCoordinates),
            metrics = metrics,
        )
    }

    /**
     * Optimize the layout with gradient descent.
     *
     * Starting from the initial positions, iteratively move MetaNodes to reduce the penalties.
     *
     * @param positions Current positions, keyed by MetaNodeId.
     *
     * @param structuralEdges MetaEdges representing structural relationships.
     *                        These edges define graph-theoretic distances for stress and are used for ideal edge length.
     *
     * @param shortestPath Graph-theoretic shortest-path distances between MetaNodes.
     *                     Use these as the ideal distances in the stress term.
     *                     Keys are MetaNodeId pairs and values are their shortest-path distances.
     *                     Follow the GD^2 stress definition by using the graph-theoretic distances over
     *                     structuralMetaEdges as the ideal distances d_ij.
     *                     Omit disconnected pairs from the stress sum because their d_ij is undefined.
     *
     * @param transitionEdges Edges representing temporal changes.
     *                        These connect MetaNodes involved in merges, splits or community continuation.
     *                        Keys are MetaNodeId pairs and values give the transition strengths.
     *                        Larger values favor placing the two MetaNodes closer together.
     *
     * @param radiusByMetaNode Radius of each MetaNode.
     *
     * @param iterations Number of gradient descent iterations. More iterations take more time.
     *
     * @param learningRate Scale of each position update.
     *                     Large values can cause oscillation or divergence, and small values slow convergence.
     */
    private fun optimizeLayout(
        positions: MutableMap<MetaNodeId, Vec2>,
        structuralEdges: List<MetaEdge>,
        shortestPath: Map<Pair<MetaNodeId, MetaNodeId>, Double>,
        transitionEdges: Map<Pair<MetaNodeId, MetaNodeId>, Double>,
        radiusByMetaNode: Map<MetaNodeId, Double>,
        iterations: Int = 200,
        learningRate: Double = 0.001, // Scale each update to allow movement beyond a fine adjustment.
    ): List<LayoutOptimizationMetrics> {
        val structuralEdgePairs = structuralEdges.map { canonicalPair(it.source, it.target) }.toSet()
        val structuralAdjacency = buildAdjacency(structuralEdges)
        val crossingPairs = buildCrossingEdgePairs(structuralEdges)
        val crossingBoundaries = crossingPairs.associateWith { edgePair ->
            initializeCrossingBoundary(positions, edgePair)
        }.toMutableMap()
        val metrics = mutableListOf<LayoutOptimizationMetrics>()
        val initialIdealStructuralEdgeLength = computeMeanStructuralEdgeLength(positions, structuralEdges)
        metrics += calculateMetrics(
            iteration = 0,
            positions = positions,
            structuralEdges = structuralEdges,
            shortestPath = shortestPath,
            transitionEdges = transitionEdges,
            radiusByMetaNode = radiusByMetaNode,
            structuralAdjacency = structuralAdjacency,
            crossingPairs = crossingPairs,
            crossingBoundaries = crossingBoundaries,
            idealStructuralEdgeLength = initialIdealStructuralEdgeLength,
        )

        repeat(iterations) { iter ->

            val gradients = positions.mapValues { Vec2(0.0, 0.0) }.toMutableMap()
            val nodeIds = positions.keys.toList()

            // Take the reciprocal for normalization.
            val inverseStress = if (shortestPath.isEmpty()) 0.0 else 1.0 / shortestPath.size
            val inverseIdealEdgeLength = if (structuralEdges.isEmpty()) 0.0 else 1.0 / structuralEdges.size
            val angularTriplets = countAngularTriplets(structuralAdjacency)
            val inverseAngular = if (angularTriplets == 0) 0.0 else 1.0 / angularTriplets
            val inverseCrossing = if (crossingPairs.isEmpty()) 0.0 else 1.0 / crossingPairs.size
            val inverseTransition = if (transitionEdges.isEmpty()) 0.0 else 1.0 / transitionEdges.size
            val inverseOverlap = 1.0 / (positions.size * positions.size)

            // Following GD^2, give structural edges in the unweighted graph a shared
            // ideal length equal to the current mean structural edge length.
            // Treat this mean as fixed when computing this iteration's gradient.
            val idealStructuralEdgeLength = computeMeanStructuralEdgeLength(positions, structuralEdges)

            // Weights of the optimization terms.
            // If the transition term dominates late in optimization, MetaNodes involved in
            // merges and splits can crowd together and obscure structure or reduce readability.
            // Use a constant, relatively small weight throughout the iterations.
            val weightStress = 0.35
            val weightIdealEdgeLength = 5000.0
            val weightAngular = 1750.0
            val weightCrossing = 0.18
            val weightTransition = 1.0
            val weightOverlap = 5.0

            for (i in nodeIds.indices) {
                for (j in i + 1 until nodeIds.size) {

                    val id1 = nodeIds[i]
                    val id2 = nodeIds[j]

                    val p1 = positions[id1]!!
                    val p2 = positions[id2]!!

                    val dx = p1.x - p2.x
                    val dy = p1.y - p2.y
                    val dist = kotlin.math.sqrt(dx * dx + dy * dy + 1e-9)

                    val ux = dx / dist
                    val uy = dy / dist

                    // --------------------
                    // Stress
                    // --------------------
                    val ideal = shortestPath[id1 to id2]
                    if (ideal != null) {
                        // Following GD^2, include only pairs with a defined graph-theoretic
                        // distance d_ij. The ideal distance between different connected components
                        // is undefined, so omit those pairs from the stress term.
                        val stressPairWeight = 1.0 / (ideal * ideal)
                        val stressGrad = weightStress * inverseStress * stressPairWeight * 2 * (dist - ideal)

                        gradients[id1]!!.x += stressGrad * ux
                        gradients[id1]!!.y += stressGrad * uy

                        gradients[id2]!!.x -= stressGrad * ux
                        gradients[id2]!!.y -= stressGrad * uy
                    }

                    // --------------------
                    // Ideal edge length
                    // --------------------
                    if (canonicalPair(id1, id2) in structuralEdgePairs && idealStructuralEdgeLength > 0.0) {
                        // GD^2 uses a common ideal length l across edges of an unweighted graph.
                        // Apply it to structural edges using the current mean structural edge length as l.
                        // Use that mean as the common target for this iteration.
                        //
                        // Optimize normalized squared error in place of differentiating the RMS error.
                        // Both have the same minimizer, and the squared form gives a more stable gradient.
                        val diff = dist - idealStructuralEdgeLength
                        val idealEdgeGrad = weightIdealEdgeLength *
                            inverseIdealEdgeLength *
                            2 * diff / (idealStructuralEdgeLength * idealStructuralEdgeLength)

                        gradients[id1]!!.x += idealEdgeGrad * ux
                        gradients[id1]!!.y += idealEdgeGrad * uy

                        gradients[id2]!!.x -= idealEdgeGrad * ux
                        gradients[id2]!!.y -= idealEdgeGrad * uy
                    }

                    // --------------------
                    // Transition
                    // --------------------
                    val w = transitionEdges[id1 to id2] ?: transitionEdges[id2 to id1] ?: 0.0
                    if (w > 0) {
                        // Minimum spacing for transitions.
                        // The transition term draws related nodes together while preserving their separation.
                        // Set the lower bound to the sum of MetaNode radii plus a small margin.
                        // Stop attracting them once they are within this bound.
                        // This prevents strong transitions from crowding the nodes.
                        val r1 = radiusByMetaNode[id1] ?: 1.0
                        val r2 = radiusByMetaNode[id2] ?: 1.0
                        val transitionMargin = 0.5
                        val transitionMinDist = r1 + r2 + transitionMargin
                        val transitionDiff = dist - transitionMinDist
                        if (transitionDiff > 0) {
                            val g = weightTransition * inverseTransition * w
                            gradients[id1]!!.x += g * ux
                            gradients[id1]!!.y += g * uy

                            gradients[id2]!!.x -= g * ux
                            gradients[id2]!!.y -= g * uy
                        }
                    }

                    // --------------------
                    // Overlap
                    // --------------------

                    val r1 = radiusByMetaNode[id1] ?: 1.0
                    val r2 = radiusByMetaNode[id2] ?: 1.0

                    val minDist = r1 + r2
                    if (dist < minDist) {
                        val diff = minDist - dist
                        val g = weightOverlap * inverseOverlap * (-2 * diff)

                        gradients[id1]!!.x += g * ux
                        gradients[id1]!!.y += g * uy

                        gradients[id2]!!.x -= g * ux
                        gradients[id2]!!.y -= g * uy
                    }
                }
            }

            // --------------------
            // Angular resolution
            // --------------------
            if (angularTriplets > 0) {
                // For GD^2 angular resolution, sum exp(-s * phi_ijk) over the
                // angles phi_ijk between incident edges, and minimize that sum.
                // The paper leaves the computation of the angle unspecified.
                // This implementation computes the angle directly using acos.
                //
                // Only structural edges contribute to this term.
                // Angular readability is evaluated for structural neighborhoods.
                val angularSensitivity = 1.0
                val angularGradients = computeAngularResolutionGradients(
                    positions = positions,
                    adjacency = structuralAdjacency,
                    sensitivity = angularSensitivity
                )
                for ((id, grad) in angularGradients) {
                    gradients[id]!!.x += weightAngular * inverseAngular * grad.x
                    gradients[id]!!.y += weightAngular * inverseAngular * grad.y
                }
            }

            // --------------------
            // Crossing number
            // --------------------
            if (crossingPairs.isNotEmpty()) {
                // For each non-incident edge pair, the GD^2 crossing number term uses
                // a linear separator (w, b) and minimizes the sum of hinge loss and ||w||^2.
                // Apply the paper's EM-like updates to structural edges.
                // Update the separator first (M step), then propagate the gradient to the node positions (E step).
                val boundaryLearningRate = 0.01
                for (edgePair in crossingPairs) {
                    val boundary = crossingBoundaries[edgePair] ?: continue
                    updateCrossingBoundary(
                        positions = positions,
                        edgePair = edgePair,
                        boundary = boundary,
                        learningRate = boundaryLearningRate
                    )
                }

                val crossingGradients = computeCrossingGradients(
                    positions = positions,
                    crossingPairs = crossingPairs,
                    crossingBoundaries = crossingBoundaries
                )
                for ((id, grad) in crossingGradients) {
                    gradients[id]!!.x += weightCrossing * inverseCrossing * grad.x
                    gradients[id]!!.y += weightCrossing * inverseCrossing * grad.y
                }
            }

            // update
            for ((id, grad) in gradients) {
                val p = positions[id]!!
                p.x -= learningRate * grad.x
                p.y -= learningRate * grad.y
            }

            metrics += calculateMetrics(
                iteration = iter + 1,
                positions = positions,
                structuralEdges = structuralEdges,
                shortestPath = shortestPath,
                transitionEdges = transitionEdges,
                radiusByMetaNode = radiusByMetaNode,
                structuralAdjacency = structuralAdjacency,
                crossingPairs = crossingPairs,
                crossingBoundaries = crossingBoundaries,
                idealStructuralEdgeLength = idealStructuralEdgeLength,
            )
        }
        return metrics
    }

    /**
     * Measure the layout quality at one iteration and return a CSV record.
     *
     * Use [iteration] zero for the initial state and measure again immediately after each update.
     * Use the optimizer's definitions and normalization for each loss.
     * [LayoutOptimizationMetrics.totalLoss] is their sum with the optimizer's weights.
     *
     * @return The iteration's stress, crossing, overlap, angular, edge length and transition displacement
     *   metrics, along with their weighted sum.
     */
    private fun calculateMetrics(
        iteration: Int,
        positions: Map<MetaNodeId, Vec2>,
        structuralEdges: List<MetaEdge>,
        shortestPath: Map<Pair<MetaNodeId, MetaNodeId>, Double>,
        transitionEdges: Map<Pair<MetaNodeId, MetaNodeId>, Double>,
        radiusByMetaNode: Map<MetaNodeId, Double>,
        structuralAdjacency: Map<MetaNodeId, List<MetaNodeId>>,
        crossingPairs: List<EdgePair>,
        crossingBoundaries: Map<EdgePair, DecisionBoundary>,
        idealStructuralEdgeLength: Double,
    ): LayoutOptimizationMetrics {
        val stress = if (shortestPath.isEmpty()) 0.0 else computeStress(positions, shortestPath) / shortestPath.size
        val edgeLengthDeviation = computeIdealEdgeLengthLoss(positions, structuralEdges, idealStructuralEdgeLength)
        val angularTriplets = countAngularTriplets(structuralAdjacency)
        val angularLoss = if (angularTriplets == 0) 0.0 else {
            computeAngularResolutionLoss(positions, structuralAdjacency, sensitivity = 1.0) / angularTriplets
        }
        val crossingLoss = if (crossingPairs.isEmpty()) 0.0 else {
            computeCrossingLoss(positions, crossingPairs, crossingBoundaries) / crossingPairs.size
        }
        val transitionDisplacement = if (transitionEdges.isEmpty()) 0.0 else {
            computeTransitionLoss(positions, transitionEdges) / transitionEdges.size
        }
        val overlapPenalty = if (positions.isEmpty()) 0.0 else {
            computeOverlap(positions, radiusByMetaNode) / (positions.size * positions.size)
        }
        return LayoutOptimizationMetrics(
            iteration = iteration,
            stress = stress,
            crossingLoss = crossingLoss,
            overlapPenalty = overlapPenalty,
            angularLoss = angularLoss,
            edgeLengthDeviation = edgeLengthDeviation,
            transitionDisplacement = transitionDisplacement,
            totalLoss = (0.35 * stress) +
                (5000.0 * edgeLengthDeviation) +
                (1750.0 * angularLoss) +
                (0.18 * crossingLoss) +
                transitionDisplacement +
                (5.0 * overlapPenalty),
        )
    }

    /**
     * Calculate the stress term.
     *
     * For each MetaNode pair, measure the difference between the ideal graph distance
     * and the Euclidean distance in the layout.
     *
     * Weight the squared difference by 1 / d_ij^2, where d_ij is the ideal distance.
     * This prioritizes distance preservation for MetaNodes that are close in the graph
     * and allows more error for distant MetaNodes.
     *
     * Effects of minimizing stress
     *
     * - Preserves distances between structurally close MetaNodes.
     *   This helps preserve relationships between adjacent or nearby communities.
     *
     * - Reduces the influence of structurally distant MetaNode pairs.
     *   This avoids making the layout rigid by enforcing all long-range distances.
     *
     * - Reduces competition with the transition term.
     *   This leaves room to bring merging or splitting communities closer while preserving local structure.
     *
     * Implementation choices
     * - In line with GD^2, use graph-theoretic distance over structuralMetaEdges
     *   as the ideal distance d_ij.
     * - Ideal distance is undefined for pairs in different connected components.
     * - An arbitrary large distance for disconnected pairs would distort the structural distance objective,
     *   so omit those pairs from the sum.
     *
     * Numerical considerations
     * - Clamp the ideal distance to epsilon to avoid division by zero.
     * - Too much weight on this term can reduce proximity between merging or splitting communities.
     */
    private fun computeStress(
        positions: Map<MetaNodeId, Vec2>,
        shortestPath: Map<Pair<MetaNodeId, MetaNodeId>, Double>,
    ): Double {
        var loss = 0.0
        val epsilon = 1e-9

        for ((pair, ideal) in shortestPath) {
            val (i, j) = pair
            val pi = positions[i] ?: continue
            val pj = positions[j] ?: continue

            val dist = distance(pi, pj)
            val diff = dist - ideal

            val safeIdeal = kotlin.math.max(ideal, epsilon)
            val pairWeight = 1.0 / (safeIdeal * safeIdeal)

            loss += pairWeight * diff * diff
        }

        return loss
    }
    /**
     * Calculate the overlap penalty.
     *
     * Penalize MetaNode distances smaller than minDist.
     *
     * For each pair
     * - Measure the distance d between the nodes.
     * - Add (minDist - d)^2 when d is below minDist.
     *
     * Effects of minimizing overlap
     *
     * - Prevents nodes from overlapping.
     *   This improves visual distinguishability.
     *
     * - Limits excessive cluster contraction.
     *   This counteracts excessive attraction from the transition term.
     *
     * - Improves local layout stability.
     *
     */
    private fun computeOverlap(
        positions: Map<MetaNodeId, Vec2>,
        radiusByMetaNode: Map<MetaNodeId, Double>,
    ): Double {
        val nodes = positions.keys.toList()
        var penalty = 0.0

        for (i in nodes.indices) {
            for (j in i + 1 until nodes.size) {
                val id1 = nodes[i]
                val id2 = nodes[j]

                val p1 = positions[id1] ?: continue
                val p2 = positions[id2] ?: continue

                val d = distance(p1, p2)
                val minDist = (radiusByMetaNode[id1] ?: 1.0) + (radiusByMetaNode[id2] ?: 1.0)

                if (d < minDist) {
                    val diff = minDist - d
                    penalty += diff * diff
                }
            }
        }

        return penalty
    }

    /**
     * Calculate the transition term.
     *
     * Place MetaNodes related by merges, splits or continuation closer together.
     *
     * For each transition
     * - Take the edge (i, j).
     * - Use its weight weight_ij.
     * - Add weight_ij times the distance ||x_i - x_j||.
     *
     * Effects of minimizing this term
     *
     * - Places communities linked by merges or splits closer together.
     *   This makes the communities involved in a change easier to identify.
     *
     * - Places temporally continuous communities near each other in the layout.
     *
     * - Encodes temporal information in the Global Layout.
     *   This also makes changes easier to follow in the Local Layout.
     *å
     */
    private fun computeTransitionLoss(
        positions: Map<MetaNodeId, Vec2>,
        transitionEdges: Map<Pair<MetaNodeId, MetaNodeId>, Double>,
    ): Double {
        var loss = 0.0

        for ((pair, weight) in transitionEdges) {
            val (i, j) = pair
            val pi = positions[i] ?: continue
            val pj = positions[j] ?: continue

            val dist = distance(pi, pj)
            loss += weight * dist
        }

        return loss
    }

    /**
     * Calculate the GD^2 ideal edge length term.
     *
     * Use a common ideal length for all structural edges in the unweighted graph.
     * Return the mean normalized squared error, matching the gradient implementation,
     * which optimizes this form of the RMS objective.
     */
    private fun computeIdealEdgeLengthLoss(
        positions: Map<MetaNodeId, Vec2>,
        structuralEdges: List<MetaEdge>,
        idealLength: Double,
    ): Double {
        if (structuralEdges.isEmpty() || idealLength <= 0.0) return 0.0

        var loss = 0.0
        for (edge in structuralEdges) {
            val p1 = positions[edge.source] ?: continue
            val p2 = positions[edge.target] ?: continue
            val diff = (distance(p1, p2) - idealLength) / idealLength
            loss += diff * diff
        }

        return loss / structuralEdges.size
    }

    /**
     * GD^2 angular resolution loss.
     *
     * For each pair of incident structural edges (i, j) and (j, k), add exp(-s * phi_ijk).
     * Smaller angles produce higher loss, so minimizing the loss opens up narrow angles.
     */
    private fun computeAngularResolutionLoss(
        positions: Map<MetaNodeId, Vec2>,
        adjacency: Map<MetaNodeId, List<MetaNodeId>>,
        sensitivity: Double,
    ): Double {
        var loss = 0.0
        for ((center, neighbors) in adjacency) {
            for (a in neighbors.indices) {
                for (b in a + 1 until neighbors.size) {
                    val left = neighbors[a]
                    val right = neighbors[b]
                    val phi = incidentAngle(
                        center = positions[center] ?: continue,
                        left = positions[left] ?: continue,
                        right = positions[right] ?: continue
                    )
                    loss += kotlin.math.exp(-sensitivity * phi)
                }
            }
        }
        return loss
    }

    /**
     * GD^2 crossing number loss.
     *
     * For each pair of structural edges without a shared endpoint,
     * add the hinge loss and the margin regularization term ||w||^2.
     */
    private fun computeCrossingLoss(
        positions: Map<MetaNodeId, Vec2>,
        crossingPairs: List<EdgePair>,
        crossingBoundaries: Map<EdgePair, DecisionBoundary>,
    ): Double {
        var loss = 0.0
        for (edgePair in crossingPairs) {
            val boundary = crossingBoundaries[edgePair] ?: continue
            loss += computeCrossingPairLoss(positions, edgePair, boundary)
        }
        return loss
    }

    private fun computeCrossingPairLoss(
        positions: Map<MetaNodeId, Vec2>,
        edgePair: EdgePair,
        boundary: DecisionBoundary,
    ): Double {
        var loss = boundary.wx * boundary.wx + boundary.wy * boundary.wy
        for ((nodeId, label) in crossingEndpoints(edgePair)) {
            val point = positions[nodeId] ?: continue
            val margin = 1.0 - label * (point.x * boundary.wx + point.y * boundary.wy + boundary.b)
            loss += relu(margin)
        }
        return loss
    }

    private fun updateCrossingBoundary(
        positions: Map<MetaNodeId, Vec2>,
        edgePair: EdgePair,
        boundary: DecisionBoundary,
        learningRate: Double,
    ) {
        var gradWx = 2 * boundary.wx
        var gradWy = 2 * boundary.wy
        var gradB = 0.0

        for ((nodeId, label) in crossingEndpoints(edgePair)) {
            val point = positions[nodeId] ?: continue
            val margin = 1.0 - label * (point.x * boundary.wx + point.y * boundary.wy + boundary.b)
            if (margin > 0) {
                gradWx += -label * point.x
                gradWy += -label * point.y
                gradB += -label
            }
        }

        boundary.wx -= learningRate * gradWx
        boundary.wy -= learningRate * gradWy
        boundary.b -= learningRate * gradB
    }

    private fun computeCrossingGradients(
        positions: Map<MetaNodeId, Vec2>,
        crossingPairs: List<EdgePair>,
        crossingBoundaries: Map<EdgePair, DecisionBoundary>,
    ): MutableMap<MetaNodeId, Vec2> {
        val gradients = positions.mapValues { Vec2(0.0, 0.0) }.toMutableMap()

        for (edgePair in crossingPairs) {
            val boundary = crossingBoundaries[edgePair] ?: continue
            for ((nodeId, label) in crossingEndpoints(edgePair)) {
                val point = positions[nodeId] ?: continue
                val margin = 1.0 - label * (point.x * boundary.wx + point.y * boundary.wy + boundary.b)
                if (margin > 0) {
                    gradients[nodeId]!!.x += -label * boundary.wx
                    gradients[nodeId]!!.y += -label * boundary.wy
                }
            }
        }

        return gradients
    }

    /**
     * Gradient of the angular resolution term.
     *
     * Each angle depends on three points, so use numerical differentiation for each incident pair.
     * This preserves the GD^2 loss while retaining analytic gradients for the other terms.
     */
    private fun computeAngularResolutionGradients(
        positions: MutableMap<MetaNodeId, Vec2>,
        adjacency: Map<MetaNodeId, List<MetaNodeId>>,
        sensitivity: Double,
        delta: Double = 1e-4,
    ): MutableMap<MetaNodeId, Vec2> {
        val gradients = positions.mapValues { Vec2(0.0, 0.0) }.toMutableMap()

        for ((center, neighbors) in adjacency) {
            for (a in neighbors.indices) {
                for (b in a + 1 until neighbors.size) {
                    val leftId = neighbors[a]
                    val rightId = neighbors[b]
                    val involved = listOf(leftId, center, rightId)

                    for (nodeId in involved) {
                        val point = positions[nodeId] ?: continue

                        point.x += delta
                        val lossPlusX = angularTripletLoss(positions, leftId, center, rightId, sensitivity)
                        point.x -= 2 * delta
                        val lossMinusX = angularTripletLoss(positions, leftId, center, rightId, sensitivity)
                        point.x += delta
                        gradients[nodeId]!!.x += (lossPlusX - lossMinusX) / (2 * delta)

                        point.y += delta
                        val lossPlusY = angularTripletLoss(positions, leftId, center, rightId, sensitivity)
                        point.y -= 2 * delta
                        val lossMinusY = angularTripletLoss(positions, leftId, center, rightId, sensitivity)
                        point.y += delta
                        gradients[nodeId]!!.y += (lossPlusY - lossMinusY) / (2 * delta)
                    }
                }
            }
        }

        return gradients
    }

    private fun angularTripletLoss(
        positions: Map<MetaNodeId, Vec2>,
        leftId: MetaNodeId,
        centerId: MetaNodeId,
        rightId: MetaNodeId,
        sensitivity: Double,
    ): Double {
        val center = positions[centerId] ?: return 0.0
        val left = positions[leftId] ?: return 0.0
        val right = positions[rightId] ?: return 0.0
        val phi = incidentAngle(center = center, left = left, right = right)
        return kotlin.math.exp(-sensitivity * phi)
    }

    /**
     * Compute the Euclidean distance between two points.
     *
     * @param a First coordinate.
     * @param b Second coordinate.
     */
    private fun distance(a: Vec2, b: Vec2): Double {
        val dx = a.x - b.x
        val dy = a.y - b.y
        return kotlin.math.sqrt(dx * dx + dy * dy + 1e-9)
    }

    private fun incidentAngle(
        center: Vec2,
        left: Vec2,
        right: Vec2,
    ): Double {
        val ux = left.x - center.x
        val uy = left.y - center.y
        val vx = right.x - center.x
        val vy = right.y - center.y

        val unorm = kotlin.math.sqrt(ux * ux + uy * uy + 1e-9)
        val vnorm = kotlin.math.sqrt(vx * vx + vy * vy + 1e-9)
        val cosTheta = ((ux * vx) + (uy * vy)) / (unorm * vnorm)
        return kotlin.math.acos(cosTheta.coerceIn(-1.0, 1.0))
    }

    private fun computeMeanStructuralEdgeLength(
        positions: Map<MetaNodeId, Vec2>,
        structuralEdges: List<MetaEdge>,
    ): Double {
        if (structuralEdges.isEmpty()) return 0.0

        var total = 0.0
        var count = 0
        for (edge in structuralEdges) {
            val p1 = positions[edge.source] ?: continue
            val p2 = positions[edge.target] ?: continue
            total += distance(p1, p2)
            count += 1
        }

        return if (count == 0) 0.0 else total / count
    }

    private fun canonicalPair(a: MetaNodeId, b: MetaNodeId): Pair<MetaNodeId, MetaNodeId> {
        return if (a.value <= b.value) a to b else b to a
    }

    private fun buildCrossingEdgePairs(edges: List<MetaEdge>): List<EdgePair> {
        val pairs = mutableListOf<EdgePair>()
        for (i in edges.indices) {
            for (j in i + 1 until edges.size) {
                val left = edges[i]
                val right = edges[j]
                val nodes = setOf(left.source, left.target, right.source, right.target)
                if (nodes.size < 4) continue
                pairs += EdgePair(
                    leftSource = left.source,
                    leftTarget = left.target,
                    rightSource = right.source,
                    rightTarget = right.target
                )
            }
        }
        return pairs
    }

    private fun initializeCrossingBoundary(
        positions: Map<MetaNodeId, Vec2>,
        edgePair: EdgePair,
    ): DecisionBoundary {
        val leftMid = midpoint(
            positions[edgePair.leftSource] ?: Vec2(0.0, 0.0),
            positions[edgePair.leftTarget] ?: Vec2(0.0, 0.0)
        )
        val rightMid = midpoint(
            positions[edgePair.rightSource] ?: Vec2(0.0, 0.0),
            positions[edgePair.rightTarget] ?: Vec2(0.0, 0.0)
        )
        val wx = leftMid.x - rightMid.x
        val wy = leftMid.y - rightMid.y
        val boundaryX = (leftMid.x + rightMid.x) / 2.0
        val boundaryY = (leftMid.y + rightMid.y) / 2.0
        val b = -(wx * boundaryX + wy * boundaryY)
        return DecisionBoundary(wx = wx, wy = wy, b = b)
    }

    private fun crossingEndpoints(edgePair: EdgePair): List<Pair<MetaNodeId, Double>> {
        return listOf(
            edgePair.leftSource to 1.0,
            edgePair.leftTarget to 1.0,
            edgePair.rightSource to -1.0,
            edgePair.rightTarget to -1.0,
        )
    }

    private fun midpoint(a: Vec2, b: Vec2): Vec2 {
        return Vec2((a.x + b.x) / 2.0, (a.y + b.y) / 2.0)
    }

    private fun relu(value: Double): Double = kotlin.math.max(0.0, value)

    private fun buildAdjacency(edges: List<MetaEdge>): Map<MetaNodeId, List<MetaNodeId>> {
        val adjacency = mutableMapOf<MetaNodeId, MutableSet<MetaNodeId>>()
        edges.forEach { edge ->
            adjacency.getOrPut(edge.source) { mutableSetOf() }.add(edge.target)
            adjacency.getOrPut(edge.target) { mutableSetOf() }.add(edge.source)
        }
        return adjacency.mapValues { (_, neighbors) -> neighbors.toList() }
    }

    private fun countAngularTriplets(adjacency: Map<MetaNodeId, List<MetaNodeId>>): Int {
        return adjacency.values.sumOf { neighbors ->
            if (neighbors.size < 2) 0 else neighbors.size * (neighbors.size - 1) / 2
        }
    }

    /**
     * Compute all-pairs shortest-path distances over structuralMetaEdges in hops using BFS.
     *
     * Implementation choices
     * - GD^2 stress uses graph-theoretic distance d_ij, so run BFS
     *   on the undirected graph of structuralMetaEdges.
     * - Leave disconnected pairs out of the returned distance map.
     *   The stress sum uses only pairs with a defined ideal distance.
     */
    private fun computeAllPairsShortestPath(
        edges: List<MetaEdge>
    ): Map<Pair<MetaNodeId, MetaNodeId>, Double> {
        val adjacency = mutableMapOf<MetaNodeId, MutableSet<MetaNodeId>>()
        edges.forEach { edge ->
            adjacency.getOrPut(edge.source) { mutableSetOf() }.add(edge.target)
            adjacency.getOrPut(edge.target) { mutableSetOf() }.add(edge.source)
        }

        val dist = mutableMapOf<Pair<MetaNodeId, MetaNodeId>, Double>()
        for (source in adjacency.keys) {
            val queue = ArrayDeque<MetaNodeId>()
            val visited = mutableMapOf<MetaNodeId, Int>()

            queue.add(source)
            visited[source] = 0

            while (queue.isNotEmpty()) {
                val current = queue.removeFirst()
                val currentDistance = visited[current] ?: continue

                for (neighbor in adjacency[current].orEmpty()) {
                    if (neighbor in visited) continue
                    visited[neighbor] = currentDistance + 1
                    queue.addLast(neighbor)
                }
            }

            for ((target, hopDistance) in visited) {
                if (source == target) continue
                dist[source to target] = hopDistance.toDouble()
            }
        }

        return dist
    }

    /**
     * Calculate an approximate radius for each MetaNode.
     * The Global Layout abstracts all timestamps, so use MetaNode weight to estimate radius instead of the final circular placement of member nodes.
     *
     * @param metaNodes List of MetaNodes.
     *
     */
    private fun computeRadiusByMetaNode(
        metaNodes: List<MetaNode>,
        baseRadius: Double = 1.0,
        scale: Double = 0.3,
    ): Map<MetaNodeId, Double> {
        return metaNodes.associate { metaNode ->
            // The radius uses sqrt(metaNode.weight).
            // Circle area is proportional to the square of the radius, so this models count or importance as area.
            val radius = baseRadius + scale * kotlin.math.sqrt(metaNode.weight)
            metaNode.id to radius
        }
    }


    /**
     * Mutable coordinates used during optimization.
     * Coordinate is immutable and cannot hold in-place updates.
     */
    private data class Vec2(var x: Double, var y: Double)
    private data class EdgePair(
        val leftSource: MetaNodeId,
        val leftTarget: MetaNodeId,
        val rightSource: MetaNodeId,
        val rightTarget: MetaNodeId,
    )
    private data class DecisionBoundary(var wx: Double, var wy: Double, var b: Double)

}
