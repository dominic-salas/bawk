package app.bawk.voice.speech

import app.bawk.voice.core.Cleanup
import app.bawk.voice.core.Sound
import app.bawk.voice.core.SpeechParts
import app.bawk.voice.core.Written
import java.io.File
import java.io.InputStream
import java.util.concurrent.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Recognizes and tidies speech on this phone. Nothing leaves it. */
class PhoneWriter(private val recognizer: Recognizer) : Writer {

    override fun open(order: Order): LiveSpeech = Live(order)

    override suspend fun write(recording: File, order: Order): Written {
        val live = Live(order)
        withContext(Dispatchers.IO) {
            recording.inputStream().use { input ->
                val buffer = ByteArray(Sound.RATE * 2)
                while (true) {
                    // Whole pieces, so a sample is never split between two.
                    val count = input.fill(buffer)
                    if (count == 0) break
                    live.send(buffer.copyOf(count))
                }
            }
        }
        return live.finish()
    }

    /** The same as readNBytes, which Android 11 and 12 don't have. */
    private fun InputStream.fill(buffer: ByteArray): Int {
        var count = 0
        while (count < buffer.size) count += read(buffer, count, buffer.size - count).takeIf { it > 0 } ?: break
        return count
    }

    private inner class Live(private val order: Order) : LiveSpeech {
        private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        private val heard = mutableListOf<Deferred<String>>()
        private val parts = SpeechParts { samples -> heard += scope.async { recognizer.recognize(samples) } }

        init {
            // Loading takes a moment, so it starts while the person is still talking.
            recognizer.warmUp()
            scope.launch { tidy("ready", "") }
        }

        @Synchronized
        override fun send(audio: ByteArray) = parts.add(audio)

        @Synchronized
        private fun close(): List<Deferred<String>> {
            parts.finish()
            return heard
        }

        override suspend fun finish(): Written = try {
            val raw = close().awaitAll().filter { it.isNotEmpty() }.joinToString(" ")
            val context = if (order.settings.useScreenText) order.screenText.take(MAX_SCREEN_TEXT) else ""
            val text = withContext(Dispatchers.Default) { tidy(raw, context) }
            Written(text = text, raw = raw)
        } catch (error: CancellationException) {
            throw error
        } finally {
            scope.cancel()
        }

        private fun tidy(raw: String, context: String): String = with(order.settings) {
            Cleanup.process(raw, order.tone, dictionary, snippets, context, chatHabits, spelling)
        }

        override fun cancel() = scope.cancel()
    }

    private companion object {
        const val MAX_SCREEN_TEXT = 4_000
    }
}
