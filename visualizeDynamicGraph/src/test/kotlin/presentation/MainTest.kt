package presentation

import domain.model.bone.BoneBoundaryPolicy
import domain.model.evolution.TransitionPolicy
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe

class MainTest : StringSpec({
    "CLIからtransition policyを明示設定できる" {
        parseCommandLine(
            arrayOf(
                "input", "output",
                "--min-overlap-count", "3",
                "--min-directional-inclusion", "0.25",
                "--min-jaccard", "0.4",
            )
        ) shouldBe CommandLineOptions(
            inputPath = "input",
            outputRootPath = "output",
            policy = TransitionPolicy(3, 0.25, 0.4),
        )
    }

    "CLI省略時はproject defaultを使いmin-jaccard nullも明示できる" {
        parseCommandLine(arrayOf("input")) shouldBe CommandLineOptions(
            inputPath = "input",
            outputRootPath = "./outputs",
            policy = TransitionPolicy(),
        )
        parseCommandLine(arrayOf("input", "output", "--min-jaccard", "null")).policy.minJaccard shouldBe null
    }

    "CLIからpipeline共通のbone budgetとboundary policyを明示設定できる" {
        parseCommandLine(
            arrayOf(
                "input", "output",
                "--bone-budget", "0.5",
                "--bone-boundary-policy", "strict",
            )
        ) shouldBe CommandLineOptions(
            inputPath = "input",
            outputRootPath = "output",
            policy = TransitionPolicy(),
            boneBudget = 0.5,
            boneBoundaryPolicy = BoneBoundaryPolicy.STRICT,
        )
    }

    "CLIの未知optionと値欠落を拒否する" {
        shouldThrow<IllegalArgumentException> { parseCommandLine(arrayOf("input", "--unknown", "1")) }
        shouldThrow<IllegalArgumentException> { parseCommandLine(arrayOf("input", "--min-overlap-count")) }
    }

    "CLIは個別modeとtimestamp range optionを受け付けない" {
        listOf("--bone-mode", "--timestamp-start", "--timestamp-end").forEach { option ->
            shouldThrow<IllegalArgumentException> {
                parseCommandLine(arrayOf("input", option, "1"))
            }
        }
    }
})
