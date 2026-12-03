package application.usecase

import domain.model.Bone
import domain.model.DynamicGraph
import domain.model.bone.BoneBoundaryPolicy
import domain.model.bone.BoneExtractionMode
import domain.model.bone.BoneExtractionOptions
import domain.model.bone.TimestampRange
import domain.model.evolution.CommunityEvolutionGraph
import domain.model.evolution.TransitionPolicy
import domain.model.layout.DynamicGraphLayout
import domain.model.layout.GlobalLayout
import domain.model.window.TemporalLayoutWindow
import domain.model.window.WindowManifest
import domain.model.window.WindowManifestEntry
import domain.model.window.WindowOutputNamespace
import domain.service.DynamicGraphService
import domain.service.ExtractBoneService
import domain.service.evolution.CommunityEvolutionGraphFactory
import domain.service.layout.LayoutService
import domain.service.layout.LocalLayoutService
import domain.service.layout.OptimizeLayoutService
import domain.service.window.TemporalLayoutWindowPlanner
import infrastructure.repository.WindowLayoutArtifact
import infrastructure.repository.WindowLayoutOutputRepository

/** Build the full-period canonical graph once and precompute every layout window. */
class VisualizeDynamicGraphUseCase(
    private val communityEvolutionGraphFactory: CommunityEvolutionGraphFactory = CommunityEvolutionGraphFactory(),
) {
    private val dynamicGraphService = DynamicGraphService()
    private val temporalLayoutWindowPlanner = TemporalLayoutWindowPlanner()
    private val extractBoneService = ExtractBoneService()
    private val layoutService = LayoutService()
    private val localLayoutService = LocalLayoutService()
    private val optimizationService = OptimizeLayoutService()
    private val windowLayoutOutputRepository = WindowLayoutOutputRepository()

    fun execute(
        inputPath: String,
        outputRootPath: String,
        transitionPolicy: TransitionPolicy = TransitionPolicy(),
        boneBudget: Double = 0.9,
        boneBoundaryPolicy: BoneBoundaryPolicy = BoneBoundaryPolicy.STRICT,
    ): WindowLayoutExecutionResult {
        require(inputPath.isNotBlank()) { "inputPath must not be blank" }
        require(outputRootPath.isNotBlank()) { "outputRootPath must not be blank" }
        require(boneBudget in 0.0..1.0) { "boneBudget must be between 0 and 1" }

        val fullDynamicGraph = dynamicGraphService.getData(inputPath)
        // Determine canonical identities, transitions and events once for the full period before iterating over windows.
        val communityEvolutionGraph = communityEvolutionGraphFactory.create(fullDynamicGraph, transitionPolicy)
        val windows = temporalLayoutWindowPlanner.plan(fullDynamicGraph.timestamps)
        val activeBoneModes = ACTIVE_BONE_MODES
        val generatedWindowLayouts = windows.map { window ->
            // Generate the Bone, Reference Layout and Local Layout for each window and enabled mode.
            generateWindowLayouts(
                fullDynamicGraph = fullDynamicGraph,
                communityEvolutionGraph = communityEvolutionGraph,
                window = window,
                activeBoneModes = activeBoneModes,
                boneBudget = boneBudget,
                boneBoundaryPolicy = boneBoundaryPolicy,
            )
        }
        val manifest = WindowManifest(
            boneModes = activeBoneModes.map(BoneExtractionMode::serializedName),
            windows = generatedWindowLayouts.map(GeneratedWindowLayout::manifestEntry),
        )

        windowLayoutOutputRepository.write(
            canonicalGraph = communityEvolutionGraph,
            manifest = manifest,
            windowLayoutArtifacts = generatedWindowLayouts.flatMap(GeneratedWindowLayout::artifacts),
            outputRootPath = outputRootPath,
        )

        return WindowLayoutExecutionResult(
            outputRootPath = outputRootPath,
            manifest = manifest,
        )
    }

    /** Apply the existing Reference Layout and Local Layout algorithms to each enabled Bone mode in one window. */
    private fun generateWindowLayouts(
        fullDynamicGraph: DynamicGraph,
        communityEvolutionGraph: CommunityEvolutionGraph,
        window: TemporalLayoutWindow,
        activeBoneModes: List<BoneExtractionMode>,
        boneBudget: Double,
        boneBoundaryPolicy: BoneBoundaryPolicy,
    ): GeneratedWindowLayout {
        // Restrict the observed topology passed to the Bone, Reference Layout and Local Layout to snapshots in this window.
        val windowDynamicGraph = fullDynamicGraph.slice(window.timestamps)
        val artifacts = activeBoneModes.map { boneMode ->
            generateWindowModeLayout(
                windowDynamicGraph = windowDynamicGraph,
                communityEvolutionGraph = communityEvolutionGraph,
                window = window,
                boneMode = boneMode,
                boneBudget = boneBudget,
                boneBoundaryPolicy = boneBoundaryPolicy,
            )
        }
        return GeneratedWindowLayout(
            manifestEntry = WindowManifestEntry(
                windowId = window.windowId,
                startIndex = window.startIndex,
                timestamps = window.timestamps.map { it.value },
                containedEventGroupIds = containedCanonicalEventGroupIds(communityEvolutionGraph, window),
                layoutPaths = activeBoneModes.associateTo(linkedMapOf()) { boneMode ->
                    boneMode.serializedName to WindowOutputNamespace.layoutDirectory(
                        window.windowId,
                        boneMode.serializedName,
                    )
                },
            ),
            artifacts = artifacts,
        )
    }

    private fun generateWindowModeLayout(
        windowDynamicGraph: DynamicGraph,
        communityEvolutionGraph: CommunityEvolutionGraph,
        window: TemporalLayoutWindow,
        boneMode: BoneExtractionMode,
        boneBudget: Double,
        boneBoundaryPolicy: BoneBoundaryPolicy,
    ): WindowLayoutArtifact = try {
        val boneExtractionOptions = BoneExtractionOptions(
            mode = boneMode,
            timestampRange = TimestampRange(window.timestamps.first(), window.timestamps.last()),
            boneBudget = boneBudget,
            boundaryPolicy = boneBoundaryPolicy,
        )
        val bone: Bone = extractBoneService.execute(
            dynamicGraph = windowDynamicGraph,
            communityEvolutionGraph = communityEvolutionGraph,
            options = boneExtractionOptions,
        )

        // A global layout spanning every timestamp can be influenced by temporally unrelated events,
        // so generate the Global Layout for each window.
        val globalLayout: GlobalLayout = layoutService.generateGlobalLayout(bone)

        // Optimize the Global Layout.
        val optimizationResult = optimizationService.executeWithMetrics(globalLayout)
        val optimizedGlobalLayout: GlobalLayout = optimizationResult.globalLayout
        val dynamicGraphLayout: DynamicGraphLayout = localLayoutService.generateDynamicGraphLayout(
            dynamicGraph = windowDynamicGraph,
            globalLayout = optimizedGlobalLayout,
            communityEvolutionGraph = communityEvolutionGraph,
        )
        WindowLayoutArtifact(
            windowId = window.windowId,
            boneModeSerializedName = boneMode.serializedName,
            initialGlobalLayout = globalLayout,
            dynamicGraphLayout = dynamicGraphLayout,
            layoutOptimizationMetrics = optimizationResult.metrics,
        )
    } catch (exception: Exception) {
        throw IllegalStateException(
            "window layout generation failed for ${window.windowId.value} mode ${boneMode.serializedName}",
            exception,
        )
    }

    /** Record canonical event IDs in a deterministic order when both endpoint timestamps are in the window. */
    private fun containedCanonicalEventGroupIds(
        communityEvolutionGraph: CommunityEvolutionGraph,
        window: TemporalLayoutWindow,
    ): List<String> {
        val timestampsInWindow = window.timestamps.toSet()
        return communityEvolutionGraph.events
            .asSequence()
            .filter { event ->
                event.sourceTimestamp in timestampsInWindow && event.targetTimestamp in timestampsInWindow
            }
            .map { it.eventGroupId }
            .sorted()
            .toList()
    }

    private data class GeneratedWindowLayout(
        val manifestEntry: WindowManifestEntry,
        val artifacts: List<WindowLayoutArtifact>,
    )

    private companion object {
        val ACTIVE_BONE_MODES = listOf(
            BoneExtractionMode.OVERVIEW,
            BoneExtractionMode.LONG_LIVED,
        )
    }
}
