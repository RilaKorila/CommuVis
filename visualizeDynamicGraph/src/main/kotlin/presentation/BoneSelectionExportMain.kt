package presentation

import application.usecase.ExportBoneSelectionUseCase

/**
 * Evaluation entry point for batch export of Bone selections.
 */
fun main(args: Array<String>) {
    require(args.size >= 2) { "Usage: <inputPath> <outputJson> [--budgets 0.7,0.8,0.9,0.95] plus normal transition policy flags" }
    val input = args[0]
    val output = args[1]
    val remaining = args.drop(2).toMutableList()
    var budgets = listOf(0.7, 0.8, 0.9, 0.95)
    val index = remaining.indexOf("--budgets")
    if (index >= 0) {
        require(index + 1 < remaining.size) { "--budgets requires comma-separated values" }
        budgets = remaining[index + 1].split(',').map { it.toDouble() }
        remaining.removeAt(index + 1); remaining.removeAt(index)
    }
    val parsed = parseCommandLine((listOf(input, output) + remaining).toTypedArray())
    val written = ExportBoneSelectionUseCase().execute(input, output, parsed.policy, budgets)
    println("production Bone selection export: $written")
}
