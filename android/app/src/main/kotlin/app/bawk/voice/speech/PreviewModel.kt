package app.bawk.voice.speech

import android.app.ActivityManager
import android.content.Context
import android.os.PowerManager
import app.bawk.voice.core.Sound
import com.k2fsa.sherpa.onnx.OnlineModelConfig
import com.k2fsa.sherpa.onnx.OnlineRecognizer
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig
import com.k2fsa.sherpa.onnx.OnlineStream
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig
import java.util.Random

/** A small English model that comes with the app. One thread is plenty for it. */
class PreviewModel(context: Context) : Ears {
    private val engine = OnlineRecognizer(
        context.assets,
        OnlineRecognizerConfig(
            modelConfig = OnlineModelConfig(
                transducer = OnlineTransducerModelConfig(
                    encoder = "preview/encoder.onnx",
                    decoder = "preview/decoder.onnx",
                    joiner = "preview/joiner.onnx",
                ),
                tokens = "preview/tokens.txt",
                numThreads = 1,
            ),
            enableEndpoint = false,
        ),
    )
    private var stream: OnlineStream? = null
    private val quiet = Random(1).let { chance -> FloatArray(QUIET_STEPS * STEP) { chance.nextGaussian().toFloat() * 0.0008f } }

    override fun begin() {
        stream?.release()
        stream = engine.createStream("").apply {
            // Without something quiet in front, the first word is often wrong.
            acceptWaveform(quiet, Sound.RATE)
        }
    }

    override fun add(samples: FloatArray) {
        stream?.acceptWaveform(samples, Sound.RATE)
    }

    override fun step(): Boolean {
        val now = stream ?: return false
        if (!engine.isReady(now)) return false
        engine.decode(now)
        return true
    }

    override fun words(): String = stream?.let { engine.getResult(it).text.trim() }.orEmpty()

    override fun close() {
        stream?.release()
        stream = null
        engine.release()
    }

    companion object {
        /** The model hears this much at a time. Whole steps of quiet don't make the first word later. */
        private const val STEP = Sound.RATE * 112 / 100
        private const val QUIET_STEPS = 2

        /** What a phone sold with 8 GB has at least, after what it keeps for itself. One with 6 GB has less. */
        private const val PHONE_BYTES = 6_500_000_000L

        // The model itself takes about 100 MB. The model that writes the text goes first and needs far more.
        private const val SPARE_BYTES = 500_000_000L

        /** Both models together need more than a smaller phone can spare without closing other apps. */
        fun isFor(context: Context): Boolean = memory(context).totalMem >= PHONE_BYTES

        /** Whether the phone is cool and has room for both models. [writing] is true when the big one is loaded. */
        fun fits(context: Context, loaded: Boolean, writing: Boolean): Boolean {
            if (context.getSystemService(PowerManager::class.java).currentThermalStatus >= PowerManager.THERMAL_STATUS_SEVERE) return false
            val memory = memory(context)
            val needed = (if (loaded) 0 else SPARE_BYTES) + (if (writing) 0 else ModelRecognizer.NEEDED_BYTES)
            return memory.totalMem >= PHONE_BYTES && !memory.lowMemory && memory.availMem >= needed
        }

        private fun memory(context: Context) =
            ActivityManager.MemoryInfo().also(context.getSystemService(ActivityManager::class.java)::getMemoryInfo)
    }
}
