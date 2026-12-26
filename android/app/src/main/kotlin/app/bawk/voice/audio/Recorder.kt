package app.bawk.voice.audio

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import java.io.File
import java.io.IOException
import kotlin.concurrent.thread
import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.sqrt

/** Records 16 kHz mono speech to a file, and hands each piece on as it arrives. */
class Recorder(
    private val file: File,
    private val onAudio: (ByteArray) -> Unit,
    private val onLevel: (Float) -> Unit,
    private val onBroken: () -> Unit,
) {
    @Volatile private var running = false
    @Volatile var heardSound = false
        private set
    private var worker: Thread? = null

    /** False when the microphone can't be used now. The caller checks the permission. */
    @SuppressLint("MissingPermission")
    fun start(): Boolean {
        val smallest = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        if (smallest <= 0) return false
        val mic = try {
            AudioRecord(
                MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(smallest, RATE),
            )
        } catch (_: IllegalArgumentException) {
            return false
        } catch (_: SecurityException) {
            return false
        }
        if (mic.state != AudioRecord.STATE_INITIALIZED) {
            mic.release()
            return false
        }
        mic.startRecording()
        if (mic.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
            mic.release()
            return false
        }
        running = true
        worker = thread(name = "recorder", priority = Thread.MAX_PRIORITY) { record(mic) }
        return true
    }

    /** Stops and waits until the last piece is delivered. */
    fun stop() {
        running = false
        worker?.join(STOP_MS)
        worker = null
    }

    private fun record(mic: AudioRecord) {
        val samples = ShortArray(CHUNK)
        try {
            file.outputStream().use { out ->
                while (running) {
                    val count = mic.read(samples, 0, CHUNK)
                    if (count < 0) throw IOException("Microphone error $count")
                    val bytes = ByteArray(count * 2)
                    var energy = 0.0
                    var peak = 0
                    for (i in 0 until count) {
                        val s = samples[i].toInt()
                        bytes[i * 2] = s.toByte()
                        bytes[i * 2 + 1] = (s shr 8).toByte()
                        energy += (s * s).toDouble()
                        peak = maxOf(peak, abs(s))
                    }
                    if (peak > SILENT_PEAK) heardSound = true
                    out.write(bytes)
                    onAudio(bytes)
                    onLevel(loudness(sqrt(energy / maxOf(count, 1))))
                }
            }
        } catch (_: IOException) {
            onBroken()
        } finally {
            mic.stop()
            mic.release()
        }
    }

    /** 0 for a quiet room, 1 for loud speech. A whisper lands near 0.3. */
    private fun loudness(level: Double): Float =
        ((20 * log10(maxOf(level, 1.0) / 32768) + 62) / 45).toFloat().coerceIn(0f, 1f)

    private companion object {
        const val RATE = 16_000
        const val CHUNK = RATE / 20
        const val SILENT_PEAK = 50
        const val STOP_MS = 1_000L
    }
}
