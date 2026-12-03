package presentation

import application.usecase.CanonicalBoneSelectionExportUseCase

/**
 * Evaluation entry point for exporting Bone selections from a saved canonical bundle.
 */
fun main(args: Array<String>) {
    require(args.size >= 2) { "Usage: <canonicalDirectory> <outputJson> [--budgets 0.7,0.8,0.9,0.95]" }
    var budgets = listOf(0.7, 0.8, 0.9, 0.95)
    if (args.size == 4 && args[2] == "--budgets") budgets = args[3].split(',').map(String::toDouble)
    require(args.size == 2 || args.size == 4) { "Only --budgets is supported" }
    println(CanonicalBoneSelectionExportUseCase().execute(args[0], args[1], budgets))
}
