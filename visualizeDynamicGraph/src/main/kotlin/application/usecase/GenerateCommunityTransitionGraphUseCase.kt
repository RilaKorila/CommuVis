package application.usecase

import domain.model.DynamicGraph
import domain.model.evolution.TransitionPolicy
import domain.service.DynamicGraphService
import domain.service.evolution.CommunityEvolutionGraphFactory
import infrastructure.repository.CommunityTransitionGraphRepository

/**
 * Executes the canonical transition stage of the existing visualization
 * pipeline without invoking Bone extraction, layout, or optimization.
 *
 * This is intentionally a scale-safe corpus-validation entry point: event
 * Use the same event detection logic as [CommunityEvolutionGraphFactory.create].
 */
class GenerateCommunityTransitionGraphUseCase {
    private val dynamicGraphService = DynamicGraphService()
    private val communityEvolutionGraphFactory = CommunityEvolutionGraphFactory()
    private val communityEvolutionGraphRepository = CommunityTransitionGraphRepository()

    fun execute(
        dictPath: String,
        outputPath: String,
        transitionPolicy: TransitionPolicy = TransitionPolicy(),
    ): String {
        val dynamicGraph: DynamicGraph = dynamicGraphService.getData(dictPath)
        val communityEvolutionGraph = communityEvolutionGraphFactory.create(dynamicGraph, transitionPolicy)
        return communityEvolutionGraphRepository.write(communityEvolutionGraph, outputPath)
    }
}
