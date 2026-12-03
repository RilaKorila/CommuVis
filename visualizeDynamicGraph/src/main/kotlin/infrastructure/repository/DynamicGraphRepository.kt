package infrastructure.repository

import domain.model.DynamicGraph
import infrastructure.mapper.DynamicGraphMapper.toDynamicGraph
import java.io.FileNotFoundException
import java.nio.file.Files
import java.nio.file.Path
import kotlin.io.path.name
import kotlin.io.path.readLines

class DynamicGraphRepository {

    companion object {
        private val EDGE_SPLITTER = Regex("[\\t\\s,]+")
        private val COMMUNITY_FILENAME = Regex("^communities-([+-]?\\d+)\\.txt$")
        private val GRAPH_FILENAME = Regex("^graph-([+-]?\\d+)\\.txt$")
    }

    data class TimestampedGraphComponents(
        val timestamp: Long,
        val components: GraphComponents,
    )

    data class GraphComponents(
        val nodeToCommunity: Map<String, String>,
        val edges: List<Pair<String, String>>,
    )

    /**
     * Read the input files to construct a DynamicGraph.
     */
    fun execute(dictPath: String): DynamicGraph {
        val path = Path.of(dictPath)
        val graphComponentsByTimestamp = getComponentsFromDirectory(path)
        return toDynamicGraph(graphComponentsByTimestamp)
    }

    /**
     * Read communities-<non-negative Long>.txt and graph-<non-negative Long>.txt from a directory
     * and pair them by their original timestamp.
     */
    private fun getComponentsFromDirectory(path: Path): List<TimestampedGraphComponents> {
        val files = Files.list(path).use { stream -> stream.toList() }
        val communityFilesByTimestamp = collectTimestampedFiles(files, "communities-", COMMUNITY_FILENAME)
        val graphFilesByTimestamp = collectTimestampedFiles(files, "graph-", GRAPH_FILENAME)
        if (communityFilesByTimestamp.isEmpty()) {
            throw FileNotFoundException("No communities-<non-negative Long>.txt found in: $path")
        }
        if (communityFilesByTimestamp.keys != graphFilesByTimestamp.keys) {
            val missingGraph = communityFilesByTimestamp.keys - graphFilesByTimestamp.keys
            val missingCommunity = graphFilesByTimestamp.keys - communityFilesByTimestamp.keys
            throw IllegalArgumentException(
                "$path: community/graph timestamp集合が一致しません: " +
                    "missingGraph=${missingGraph.sorted()}, missingCommunity=${missingCommunity.sorted()}"
            )
        }

        return communityFilesByTimestamp.keys.sorted().map { timestamp ->
            TimestampedGraphComponents(
                timestamp = timestamp,
                components = GraphComponents(
                    nodeToCommunity = parseNodeToCommunityMap(communityFilesByTimestamp.getValue(timestamp)),
                    edges = parseEdges(graphFilesByTimestamp.getValue(timestamp)),
                ),
            )
        }
    }

    private fun collectTimestampedFiles(
        files: List<Path>,
        prefix: String,
        filenamePattern: Regex,
    ): Map<Long, Path> {
        val result = linkedMapOf<Long, Path>()
        files.filter { it.name.startsWith(prefix) && it.name.endsWith(".txt") }.forEach { entry ->
            val match = filenamePattern.matchEntire(entry.name)
                ?: throw IllegalArgumentException("$entry: filenameは${filenamePattern.pattern}に一致する必要があります")
            val timestamp = match.groupValues[1].toLongOrNull()
                ?: throw IllegalArgumentException("$entry: timestampがKotlin Long範囲外です")
            require(timestamp >= 0) { "$entry: timestamp must be non-negative" }
            val previous = result.putIfAbsent(timestamp, entry)
            if (previous != null) {
                throw IllegalArgumentException(
                    "$entry: timestamp $timestamp が重複しています（既出: $previous）"
                )
            }
        }
        return result
    }

    private fun parseNodeToCommunityMap(file: Path): Map<String, String> {
        val graphComponents = linkedMapOf<String, String>()
        file.readLines().forEachIndexed { index, rawLine ->
            val line = rawLine.trim()
            if (line.isEmpty()) {
                return@forEachIndexed
            }
            val splitIndex = line.indexOf('\t')
            if (splitIndex < 0) {
                throw IllegalArgumentException("Invalid line at $file:${index + 1}: $line")
            }

            val communityId = line.substring(0, splitIndex).trim()
            val text = line.substring(splitIndex + 1).trim()
            val nodeCommunityMap = parseNodesInCommunity(text, file, index + 1)
            nodeCommunityMap.forEach { nodeId ->
                graphComponents[nodeId] = communityId
            }
        }
        return graphComponents
    }

    private fun parseEdges(file: Path): List<Pair<String, String>> {
        val edges = mutableListOf<Pair<String, String>>()
        file.readLines().forEachIndexed { index, rawLine ->
            val line = rawLine.trim()
            if (line.isEmpty()) {
                return@forEachIndexed
            }
            val parts = line.split(EDGE_SPLITTER).filter { it.isNotBlank() }
            if (parts.size < 2) {
                throw IllegalArgumentException("Invalid graph line at $file:${index + 1}: $line")
            }
            val source = parts[0].removeSurrounding("\"").removeSurrounding("'")
            val target = parts[1].removeSurrounding("\"").removeSurrounding("'")
            edges += source to target
        }
        return edges
    }

    private fun parseNodesInCommunity(text: String, path: Path, lineNo: Int): List<String> {
        val trimmed = text.trim()
        if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) {
            throw IllegalArgumentException("Members must be list at $path:$lineNo")
        }
        val body = trimmed.removePrefix("[").removeSuffix("]").trim()
        if (body.isEmpty()) {
            return emptyList()
        }

        return body.split(",")
            .map { token -> token.trim() }
            .filter { token -> token.isNotEmpty() }
            .map { token -> token.removeSurrounding("\"").removeSurrounding("'") }
    }
}
