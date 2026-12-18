package app.luckbunny.luck_bunny

import java.io.File
import java.io.IOException
import java.net.URI
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import javax.net.ssl.HttpsURLConnection

internal class UpdateFailure(val code: String, override val message: String) : Exception(message)

/** Release metadata is untrusted. No URL, package name or signer comes from Dart. */
internal class UpdateRelease private constructor(
    val version: String, private val hash: ByteArray, private val size: Int
) {
    companion object {
        private val versionPattern = Regex("""(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}""")
        private val hosts = setOf("release-assets.githubusercontent.com", "objects.githubusercontent.com")

        fun parse(input: Any?): UpdateRelease? {
            val fields = input as? Map<*, *> ?: return null
            val version = fields["version"] as? String ?: return null
            val hash = fields["sha256"] as? String ?: return null
            val size = fields["size"] as? Int ?: return null
            if (fields.size != 3 || !versionPattern.matches(version) ||
                !Regex("[a-f0-9]{64}").matches(hash) || size !in 1..100 * 1024 * 1024) return null
            return UpdateRelease(version, hash.chunked(2).map { it.toInt(16).toByte() }.toByteArray(), size)
        }

        fun redirect(location: String): URI {
            val next = URI(location)
            if (next.scheme != "https" || next.rawAuthority !in hosts || next.rawAuthority != next.host ||
                next.rawFragment != null || !next.rawPath.startsWith('/')) throw IOException()
            return next
        }
    }

    fun newerThan(installed: String?): Boolean {
        if (installed == null || !versionPattern.matches(installed)) return false
        for ((next, current) in version.split('.').zip(installed.split('.'))) {
            if (next != current) return next.toInt() > current.toInt()
        }
        return false
    }

    fun download(file: File) {
        val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(120)
        fun checkActive() {
            if (Thread.currentThread().isInterrupted || System.nanoTime() - deadline >= 0) throw IOException()
        }
        var address = URI("https://github.com/mw48795472/Lucky-Desk/releases/download/android-v$version/Luck-Bunny-$version.apk")
        repeat(4) {
            checkActive()
            val connection = address.toURL().openConnection() as HttpsURLConnection
            try {
                connection.instanceFollowRedirects = false
                connection.useCaches = false
                connection.connectTimeout = 12_000
                connection.readTimeout = 15_000
                connection.setRequestProperty("Accept-Encoding", "identity")
                when (connection.responseCode) {
                    301, 302, 303, 307, 308 -> {
                        address = redirect(connection.getHeaderField("Location") ?: throw IOException())
                        return@repeat
                    }
                    200 -> Unit
                    else -> throw IOException()
                }
                connection.getHeaderField("Content-Length")?.let {
                    if (it.toLongOrNull() != size.toLong()) throw IOException()
                }
                val digest = MessageDigest.getInstance("SHA-256")
                var total = 0
                connection.inputStream.use { input ->
                    file.outputStream().use { output ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            checkActive()
                            val count = input.read(buffer)
                            if (count < 0) break
                            total += count
                            if (count == 0 || total > size) throw IOException()
                            digest.update(buffer, 0, count)
                            output.write(buffer, 0, count)
                        }
                    }
                }
                if (total != size || !MessageDigest.isEqual(hash, digest.digest())) {
                    throw UpdateFailure("digest", "업데이트 파일의 크기 또는 검증값이 일치하지 않습니다.")
                }
                return
            } finally {
                connection.disconnect()
            }
        }
        throw IOException()
    }
}
