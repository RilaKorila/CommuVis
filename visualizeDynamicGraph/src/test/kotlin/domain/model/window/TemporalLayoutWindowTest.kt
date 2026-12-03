package domain.model.window

import domain.model.Timestamp
import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.shouldBe

class TemporalLayoutWindowTest : StringSpec({
    "1〜5件の非負・昇順timestampと非負start indexを保持する" {
        val window = TemporalLayoutWindow(
            windowId = WindowId("window-index-2__range-20-60"),
            startIndex = 2,
            timestamps = listOf(20L, 30L, 40L, 50L, 60L).map(::Timestamp),
        )

        window.startIndex shouldBe 2
        window.timestamps.map(Timestamp::value) shouldBe listOf(20L, 30L, 40L, 50L, 60L)
    }

    "空または6件以上のtimestampを拒否する" {
        shouldThrow<IllegalArgumentException> {
            temporalLayoutWindow(timestamps = emptyList())
        }
        shouldThrow<IllegalArgumentException> {
            temporalLayoutWindow(timestamps = (0L..5L).map(::Timestamp))
        }
    }

    "負数・重複・非昇順のtimestampを拒否する" {
        shouldThrow<IllegalArgumentException> {
            temporalLayoutWindow(timestamps = listOf(Timestamp(-1)))
        }
        shouldThrow<IllegalArgumentException> {
            temporalLayoutWindow(timestamps = listOf(Timestamp(1), Timestamp(1)))
        }
        shouldThrow<IllegalArgumentException> {
            temporalLayoutWindow(timestamps = listOf(Timestamp(2), Timestamp(1)))
        }
    }

    "負のstart indexを拒否する" {
        shouldThrow<IllegalArgumentException> {
            temporalLayoutWindow(startIndex = -1)
        }
    }

    "呼び出し元のmutable listを変更してもtimestamp invariantを維持する" {
        val inputTimestamps = mutableListOf(Timestamp(0), Timestamp(1))
        val window = temporalLayoutWindow(timestamps = inputTimestamps)

        inputTimestamps.clear()

        window.timestamps shouldBe listOf(Timestamp(0), Timestamp(1))
    }

    "取得したtimestamp listから内部snapshotを変更できない" {
        val window = temporalLayoutWindow(timestamps = listOf(Timestamp(0), Timestamp(1)))

        shouldThrow<UnsupportedOperationException> {
            @Suppress("UNCHECKED_CAST")
            (window.timestamps as MutableList<Timestamp>).clear()
        }

        window.timestamps shouldBe listOf(Timestamp(0), Timestamp(1))
    }
})

private fun temporalLayoutWindow(
    startIndex: Int = 0,
    timestamps: List<Timestamp> = listOf(Timestamp(0)),
): TemporalLayoutWindow = TemporalLayoutWindow(
    windowId = WindowId("window-index-0__range-0-0"),
    startIndex = startIndex,
    timestamps = timestamps,
)
