package infrastructure.repository

import io.kotest.assertions.throwables.shouldThrow
import io.kotest.core.spec.style.StringSpec
import io.kotest.matchers.collections.shouldContainExactly
import io.kotest.matchers.shouldBe
import java.nio.file.Files
import kotlin.io.path.writeText

class DynamicGraphRepositoryTest : StringSpec({
    "non-negative Long filename timestampを再番号付けせず保持する" {
        val input = Files.createTempDirectory("dynamic-graph-repository-timestamps-")
        listOf(0L, 42L, Int.MAX_VALUE.toLong() + 1L).forEach { timestamp ->
            input.resolve("communities-$timestamp.txt").writeText("c$timestamp\t[\"n$timestamp\"]\n")
            input.resolve("graph-$timestamp.txt").writeText("")
        }

        val graph = DynamicGraphRepository().execute(input.toString())

        graph.timestamps.map { it.value } shouldContainExactly listOf(0L, 42L, Int.MAX_VALUE.toLong() + 1L)
        graph.graphByTimestamp.keys.map { it.value } shouldContainExactly listOf(0L, 42L, Int.MAX_VALUE.toLong() + 1L)
        graph.graphByTimestamp.values.map { it.timestamp.value } shouldContainExactly listOf(0L, 42L, Int.MAX_VALUE.toLong() + 1L)
    }

    "communityとgraphのtimestamp集合不一致をpath付きで拒否する" {
        val input = Files.createTempDirectory("dynamic-graph-repository-mismatch-")
        input.resolve("communities-2.txt").writeText("c\t[\"n\"]\n")
        input.resolve("graph-3.txt").writeText("")

        val error = shouldThrow<IllegalArgumentException> {
            DynamicGraphRepository().execute(input.toString())
        }
        error.message!!.contains(input.toString()) shouldBe true
        error.message!!.contains("community") shouldBe true
        error.message!!.contains("graph") shouldBe true
    }

    "negative timestamp filenameをcommunityとgraphの両経路で拒否する" {
        listOf("communities--7.txt" to "graph-7.txt", "communities-7.txt" to "graph--7.txt").forEach {
                (communityFilename, graphFilename) ->
            val input = Files.createTempDirectory("dynamic-graph-repository-negative-timestamp-")
            input.resolve(communityFilename).writeText("c\t[\"n\"]\n")
            input.resolve(graphFilename).writeText("")
            val negativeFilename = listOf(communityFilename, graphFilename).single { it.contains("--") }

            val error = shouldThrow<IllegalArgumentException> {
                DynamicGraphRepository().execute(input.toString())
            }
            error.message!!.contains(input.resolve(negativeFilename).toString()) shouldBe true
            error.message!!.contains("timestamp must be non-negative") shouldBe true
        }
    }

    "不正filenameとLong overflowをpath付きで拒否する" {
        val cases = listOf("communities-1x.txt", "graph-9223372036854775808.txt")
        cases.forEach { filename ->
            val input = Files.createTempDirectory("dynamic-graph-repository-invalid-")
            input.resolve(filename).writeText("")
            val error = shouldThrow<IllegalArgumentException> {
                DynamicGraphRepository().execute(input.toString())
            }
            error.message!!.contains(input.resolve(filename).toString()) shouldBe true
        }
    }

    "同一timestampの別表記を重複としてpath付きで拒否する" {
        val input = Files.createTempDirectory("dynamic-graph-repository-duplicate-")
        input.resolve("communities-1.txt").writeText("c\t[\"n\"]\n")
        input.resolve("communities-+1.txt").writeText("c\t[\"n\"]\n")
        input.resolve("graph-1.txt").writeText("")

        val error = shouldThrow<IllegalArgumentException> {
            DynamicGraphRepository().execute(input.toString())
        }
        error.message!!.contains("重複") shouldBe true
        error.message!!.contains(input.toString()) shouldBe true
    }
})
