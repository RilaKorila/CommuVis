package domain.service.evolution

import java.nio.ByteBuffer
import java.security.MessageDigest

/** Generate a deterministic identifier from length-prefixed fields independently of separators. */
internal fun canonicalEvolutionId(prefix: String, fields: List<String>): String {
    val digest = MessageDigest.getInstance("SHA-256")
    fields.forEach { field ->
        val bytes = field.toByteArray(Charsets.UTF_8)
        digest.update(ByteBuffer.allocate(Int.SIZE_BYTES).putInt(bytes.size).array())
        digest.update(bytes)
    }
    return "$prefix-sha256:${digest.digest().joinToString("") { "%02x".format(it) }}"
}
