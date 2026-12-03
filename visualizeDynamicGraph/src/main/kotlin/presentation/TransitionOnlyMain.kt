package presentation

import application.usecase.GenerateCommunityTransitionGraphUseCase

/** Entry point for corpus validation; reuses Main.kt option parsing exactly. */
fun main(args: Array<String>) {
    val options = parseCommandLine(args)
    val output = GenerateCommunityTransitionGraphUseCase().execute(
        dictPath = options.inputPath,
        outputPath = options.outputRootPath,
        transitionPolicy = options.policy,
    )
    println("canonical transition graph: $output")
}
