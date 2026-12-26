package app.bawk.voice.speech

import app.bawk.voice.core.Settings
import app.bawk.voice.core.Tone
import app.bawk.voice.core.Written
import app.bawk.voice.core.explain
import java.io.File
import java.io.IOException

class DictationException(val code: String, cause: Throwable? = null) : IOException(explain(code), cause)

/** How one dictation must be written. */
class Order(val settings: Settings, val tone: Tone, val screenText: String)

/** One dictation that is being spoken. */
interface LiveSpeech {
    fun send(audio: ByteArray)

    /** The finished text. Throws [DictationException]. */
    suspend fun finish(): Written
    fun cancel()
}

/** Turns speech into finished text. */
interface Writer {
    fun open(order: Order): LiveSpeech

    /** Writes a kept recording. Throws [DictationException]. */
    suspend fun write(recording: File, order: Order): Written
}
