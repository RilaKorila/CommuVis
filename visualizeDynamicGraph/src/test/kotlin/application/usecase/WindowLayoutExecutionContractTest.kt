package application.usecase

import domain.model.window.WindowManifest
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec

class WindowLayoutExecutionContractTest : StringSpec({
    "公開executeはblank pathと範囲外bone budgetを入力読込前に拒否する" {
        val useCase = VisualizeDynamicGraphUseCase()

        shouldThrow<IllegalArgumentException> {
            useCase.execute(inputPath = "", outputRootPath = "output")
        }
        shouldThrow<IllegalArgumentException> {
            useCase.execute(inputPath = "input", outputRootPath = "")
        }
        shouldThrow<IllegalArgumentException> {
            useCase.execute(inputPath = "input", outputRootPath = "output", boneBudget = -0.1)
        }
        shouldThrow<IllegalArgumentException> {
            useCase.execute(inputPath = "input", outputRootPath = "output", boneBudget = 1.1)
        }
    }

    "実行結果はblank output rootを拒否する" {
        shouldThrow<IllegalArgumentException> {
            WindowLayoutExecutionResult(
                outputRootPath = "",
                manifest = WindowManifest(
                    boneModes = listOf("overview"),
                    windows = emptyList(),
                ),
            )
        }
    }
})
