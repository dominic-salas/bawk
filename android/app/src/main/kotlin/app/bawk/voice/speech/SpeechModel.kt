package app.bawk.voice.speech

import app.bawk.voice.report
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import kotlin.coroutines.coroutineContext
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.Request
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorInputStream

sealed interface ModelState {
    data object Missing : ModelState
    data class Downloading(val part: Float) : ModelState
    data class Unpacking(val part: Float) : ModelState
    data object Ready : ModelState
    data class Failed(val reason: String) : ModelState
}

/**
 * The speech model on this phone: Parakeet Unified English 0.6B by NVIDIA, in the build made for sherpa-onnx.
 * It comes from a copy on Bawk's own page, because the one at sherpa-onnx is replaced now and then.
 */
class SpeechModel(
    root: File,
    private val url: String = URL,
    private val sha256: String = SHA256,
    private val space: () -> Long = { root.usableSpace },
) {
    private class Problem(message: String) : IOException(message)

    private val home = File(root, "speech")
    private val done = File(home, NAME)
    private val archive = File(home, "$NAME.download")
    private val unpacked = File(home, "$NAME.unpacking")
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var work: Job? = null

    private val _state = MutableStateFlow(if (done.isDirectory) ModelState.Ready else ModelState.Missing)
    val state: StateFlow<ModelState> = _state.asStateFlow()

    /** True when an earlier download was cut off and can go on from there. */
    val isPartial: Boolean get() = archive.exists()

    /** Where the model files are, or null when there is no model yet. */
    fun folder(): File? = done.takeIf { it.isDirectory }

    @Synchronized
    fun download() {
        if (work?.isActive == true || done.isDirectory) return
        _state.value = ModelState.Downloading(0f)
        work = scope.launch {
            try {
                home.mkdirs()
                fetch()
                unpack()
                _state.value = ModelState.Ready
            } catch (error: Problem) {
                _state.value = ModelState.Failed(error.message.orEmpty())
            } catch (error: IOException) {
                report("Speech model download stopped", error)
                _state.value = ModelState.Failed("The download stopped. Try again to go on from here")
            }
        }
    }

    /** Stops the download and removes what it fetched. */
    @Synchronized
    fun stop() {
        val running = work
        work = null
        scope.launch {
            running?.cancel()
            running?.join()
            delete()
        }
    }

    fun delete() {
        home.deleteRecursively()
        _state.value = ModelState.Missing
    }

    private suspend fun fetch() {
        val have = archive.length()
        if (space() < ARCHIVE_BYTES - have + MODEL_BYTES + SPARE_BYTES) throw Problem("Free up 1.3 GB on this phone first")
        val request = Request.Builder().url(url).apply { if (have > 0) header("Range", "bytes=$have-") }.build()
        http.newCall(request).execute().use { response ->
            // 416 means the whole file is already here.
            if (response.code == RANGE_PAST_END) return@use
            if (!response.isSuccessful) throw IOException("Download answered ${response.code}")
            val resumed = response.code == PARTIAL
            val start = if (resumed) have else 0L
            val total = start + response.body.contentLength()
            FileOutputStream(archive, resumed).use { out ->
                copy(response.body.byteStream(), { read -> _state.value = ModelState.Downloading(share(start + read, total)) }) { data, size ->
                    out.write(data, 0, size)
                }
            }
            if (response.body.contentLength() >= 0 && archive.length() < total) throw IOException("Download was cut short")
        }
        val digest = MessageDigest.getInstance("SHA-256")
        archive.inputStream().use { copy(it, {}) { data, size -> digest.update(data, 0, size) } }
        if (digest.digest().joinToString("") { "%02x".format(it) } != sha256) {
            archive.delete()
            throw Problem("The download was damaged. Try again")
        }
    }

    private suspend fun unpack() {
        _state.value = ModelState.Unpacking(0f)
        unpacked.deleteRecursively()
        unpacked.mkdirs()
        val wanted = FILES.toMutableSet()
        val total = archive.length()
        archive.inputStream().buffered(BUFFER).use { file ->
            val counted = CountingStream(file)
            val tar = TarArchiveInputStream(BZip2CompressorInputStream(counted))
            while (wanted.isNotEmpty()) {
                val entry = tar.nextEntry ?: break
                // Only the known names are taken, so nothing can be written outside this folder.
                val name = entry.name.substringAfterLast('/')
                if (!entry.isFile || !wanted.remove(name)) continue
                File(unpacked, name).outputStream().use { out ->
                    copy(tar, { _state.value = ModelState.Unpacking(share(counted.count, total)) }) { data, size -> out.write(data, 0, size) }
                }
            }
        }
        if (wanted.isNotEmpty() || !unpacked.renameTo(done)) throw Problem("The download could not be unpacked. Try again")
        archive.delete()
    }

    private suspend fun copy(from: InputStream, progress: (Long) -> Unit, to: (ByteArray, Int) -> Unit) {
        val buffer = ByteArray(BUFFER)
        var read = 0L
        while (true) {
            coroutineContext.ensureActive()
            val size = from.read(buffer)
            if (size < 0) return
            to(buffer, size)
            read += size
            progress(read)
        }
    }

    private class CountingStream(private val from: InputStream) : InputStream() {
        var count = 0L
            private set

        override fun read(): Int = from.read().also { if (it >= 0) count++ }
        override fun read(b: ByteArray, off: Int, len: Int): Int = from.read(b, off, len).also { if (it > 0) count += it }
    }

    companion object {
        const val ENCODER = "encoder.int8.onnx"
        const val DECODER = "decoder.int8.onnx"
        const val JOINER = "joiner.int8.onnx"
        const val TOKENS = "tokens.txt"

        /** The encoder finds this one by itself, in the same folder. */
        private const val WEIGHTS = "encoder.int8.weights"
        private val FILES = setOf(ENCODER, WEIGHTS, DECODER, JOINER, TOKENS)

        private const val NAME = "sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-non-streaming"
        private const val URL = "https://github.com/dominic-salas/bawk/releases/download/speech-model-1/$NAME.tar.bz2"
        private const val SHA256 = "b27b56caa981ab573c6768ba1fb54a00775b34634ac69d8950059f0b3f790eeb"
        private const val ARCHIVE_BYTES = 501_143_838L
        private const val MODEL_BYTES = 663_067_798L
        private const val SPARE_BYTES = 100_000_000L
        private const val PARTIAL = 206
        private const val RANGE_PAST_END = 416
        private const val BUFFER = 256 * 1024

        private fun share(part: Long, total: Long): Float = if (total <= 0) 0f else (part.toFloat() / total).coerceIn(0f, 1f)

        private val http by lazy {
            OkHttpClient.Builder().connectTimeout(15, TimeUnit.SECONDS).readTimeout(30, TimeUnit.SECONDS).build()
        }
    }
}
