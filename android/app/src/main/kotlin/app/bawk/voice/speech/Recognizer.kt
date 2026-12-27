package app.bawk.voice.speech

import android.app.ActivityManager
import android.content.Context
import app.bawk.voice.core.Sound
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import com.k2fsa.sherpa.onnx.OfflineTransducerModelConfig
import java.util.concurrent.Executors
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Turns samples into punctuated text. */
interface Recognizer {
    /** Gets ready ahead of the first part. */
    fun warmUp()

    /** Text for the samples, or an empty string when nothing was said. Throws [DictationException]. */
    suspend fun recognize(samples: FloatArray): String
}

/** Runs the downloaded model. It is kept in memory between dictations and dropped after a while without one. */
class ModelRecognizer(private val context: Context, private val model: SpeechModel) : Recognizer {
    // One dictation part at a time, always on the same thread, so the engine is never closed while in use.
    private val thread = Executors.newSingleThreadExecutor { Thread(it, "speech") }.asCoroutineDispatcher()
    private val scope = CoroutineScope(SupervisorJob() + thread)
    @Volatile private var engine: OfflineRecognizer? = null
    val loaded: Boolean get() = engine != null
    private var idle: Job? = null

    override fun warmUp() {
        // A failure shows up again, with a message, when the speech is recognized.
        scope.launch { runCatching { load() } }
    }

    override suspend fun recognize(samples: FloatArray): String {
        if (Sound.isEmpty(samples)) return ""
        return withContext(thread) {
            val ready = load()
            try {
                val stream = ready.createStream()
                try {
                    stream.acceptWaveform(Sound.evenLevel(samples), Sound.RATE)
                    ready.decode(stream)
                    ready.getResult(stream).text.trim()
                } finally {
                    stream.release()
                }
            } catch (error: RuntimeException) {
                throw DictationException("phone_failed", error)
            }
        }
    }

    /** Frees the memory now, for when the phone needs it or the model is deleted. */
    fun release() {
        scope.launch { close() }
    }

    private fun load(): OfflineRecognizer {
        idle?.cancel()
        idle = scope.launch {
            delay(KEEP_MS)
            close()
        }
        engine?.let { return it }
        val folder = model.folder() ?: throw DictationException("no_model")
        val memory = ActivityManager.MemoryInfo().also(context.getSystemService(ActivityManager::class.java)::getMemoryInfo)
        // A model that does not fit would make Android close this app, and the bubble with it.
        if (memory.lowMemory || memory.availMem < NEEDED_BYTES) throw DictationException("low_memory")
        val config = OfflineRecognizerConfig(
            modelConfig = OfflineModelConfig(
                transducer = OfflineTransducerModelConfig(
                    encoder = "$folder/${SpeechModel.ENCODER}",
                    decoder = "$folder/${SpeechModel.DECODER}",
                    joiner = "$folder/${SpeechModel.JOINER}",
                ),
                tokens = "$folder/${SpeechModel.TOKENS}",
                modelType = "nemo_transducer",
                numThreads = THREADS,
            ),
        )
        return try {
            OfflineRecognizer(null, config).also { engine = it }
        } catch (error: RuntimeException) {
            throw DictationException("phone_failed", error)
        }
    }

    private fun close() {
        engine?.release()
        engine = null
    }

    companion object {
        private const val THREADS = 4
        private const val KEEP_MS = 10 * 60_000L
        const val NEEDED_BYTES = 1_300_000_000L
    }
}
