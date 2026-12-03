package presentation

import application.usecase.VisualizeDynamicGraphUseCase
import domain.model.bone.BoneBoundaryPolicy
import domain.model.evolution.TransitionPolicy

data class CommandLineOptions(
    val inputPath: String,
    val outputRootPath: String,
    val policy: TransitionPolicy,
    val boneBudget: Double = 0.9,
    val boneBoundaryPolicy: BoneBoundaryPolicy = BoneBoundaryPolicy.STRICT,
)

/** Parse positional arguments and transition policy options. */
fun parseCommandLine(args: Array<String>): CommandLineOptions {
    require(args.isNotEmpty()) {
        "Usage: ./gradlew run --args=\"<inputPath> [outputRootPath] [--min-overlap-count N] " +
            "[--min-directional-inclusion R] [--min-jaccard R|null] " +
            "[--bone-budget R] [--bone-boundary-policy strict]\""
    }
    val inputPath = args[0]
    var index = 1
    val outputRootPath = if (index < args.size && !args[index].startsWith("--")) args[index++] else "./outputs"
    var minOverlapCount = TransitionPolicy().minOverlapCount
    var minDirectionalInclusion = TransitionPolicy().minDirectionalInclusion
    var minJaccard = TransitionPolicy().minJaccard
    var boneBudget = 0.9
    var boneBoundaryPolicy = BoneBoundaryPolicy.STRICT

    while (index < args.size) {
        val option = args[index++]
        require(index < args.size) { "$option requires a value" }
        val value = args[index++]
        when (option) {
            "--min-overlap-count" -> minOverlapCount = value.toIntOrNull()
                ?: throw IllegalArgumentException("--min-overlap-count must be an integer")
            "--min-directional-inclusion" -> minDirectionalInclusion = value.toDoubleOrNull()
                ?: throw IllegalArgumentException("--min-directional-inclusion must be a number")
            "--min-jaccard" -> minJaccard = if (value == "null") null else value.toDoubleOrNull()
                ?: throw IllegalArgumentException("--min-jaccard must be a number or null")
            "--bone-budget" -> boneBudget = value.toDoubleOrNull()
                ?: throw IllegalArgumentException("--bone-budget must be a number")
            "--bone-boundary-policy" -> boneBoundaryPolicy = when (value) {
                "strict" -> BoneBoundaryPolicy.STRICT
                else -> throw IllegalArgumentException("--bone-boundary-policy must be strict")
            }
            else -> throw IllegalArgumentException("unknown option: $option")
        }
    }
    return CommandLineOptions(
        inputPath = inputPath,
        outputRootPath = outputRootPath,
        policy = TransitionPolicy(minOverlapCount, minDirectionalInclusion, minJaccard),
        boneBudget = boneBudget,
        boneBoundaryPolicy = boneBoundaryPolicy,
    )
}

fun main(args: Array<String>) {
    val options = parseCommandLine(args)
    val response = VisualizeDynamicGraphUseCase().execute(
        inputPath = options.inputPath,
        outputRootPath = options.outputRootPath,
        transitionPolicy = options.policy,
        boneBudget = options.boneBudget,
        boneBoundaryPolicy = options.boneBoundaryPolicy,
    )

    println("データソース: ${options.inputPath}")
    println("レイアウト出力root: ${response.outputRootPath}")
}
