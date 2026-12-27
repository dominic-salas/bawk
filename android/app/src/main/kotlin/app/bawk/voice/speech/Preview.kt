package app.bawk.voice.speech

import app.bawk.voice.core.Sound
import app.bawk.voice.report
import java.util.concurrent.Executors
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** A small model that hears words while they are said. */
interface Ears {
    /** Starts to listen from nothing. */
    fun begin()

    fun add(samples: FloatArray)

    /** Does the next bit of work. False when there is none until more is said. */
    fun step(): Boolean

    /** All words since [begin]. */
    fun words(): String

    fun close()
}

/**
 * Shows roughly what was heard while a person talks. The typed text never comes from here, so nothing here can make
 * it worse or later: this has one thread of its own, and gives up as soon as the phone is short of anything.
 */
class Preview(
    /** Whether the phone is cool enough, with memory to spare. [loaded] is false when the model still has to fit. */
    private val fits: (loaded: Boolean) -> Boolean,
    private val now: () -> Long = System::currentTimeMillis,
    private val open: () -> Ears,
) {
    private val thread = Executors.newSingleThreadExecutor { work ->
        Thread({
            calm()
            work.run()
        }, "preview").apply { isDaemon = true }
    }.asCoroutineDispatcher()
    private val scope = CoroutineScope(SupervisorJob() + thread)
    private var ears: Ears? = null
    private var idle: Job? = null
    @Volatile private var restUntil = 0L

    /** Hears one dictation. [say] is told all words so far, and gets an empty text when the preview gives up. */
    fun begin(say: (String) -> Unit): Live? {
        if (now() < restUntil) return null
        return Live(say).also { scope.launch { it.start() } }
    }

    /** Frees the memory now. */
    fun release() {
        scope.launch { close() }
    }

    private fun close() {
        idle?.cancel()
        ears?.close()
        ears = null
    }

    inner class Live(private val say: (String) -> Unit) {
        private val waiting = ArrayDeque<ByteArray>()
        private var bytes = 0
        private var asked = false
        @Volatile private var ready = false
        private var checked = 0
        private var said = ""
        @Volatile private var over = false

        /** Takes a piece of the recording. Never waits. */
        fun add(audio: ByteArray) {
            val late = synchronized(waiting) {
                if (over) return
                waiting.addLast(audio)
                bytes += audio.size
                if (bytes <= MOST_WAITING) {
                    if (asked) return
                    asked = true
                    false
                } else {
                    true
                }
            }
            if (late) {
                // This phone is too slow or too busy for it, so it is left in peace for a while. A slow start happens only once.
                if (ready) restUntil = now() + REST_MS
                giveUp()
            } else {
                scope.launch { work() }
            }
        }

        /** The dictation is over, or dropped. */
        fun stop() {
            synchronized(waiting) {
                over = true
                waiting.clear()
                bytes = 0
            }
        }

        private fun giveUp() {
            stop()
            say("")
        }

        internal fun start() = guarded {
            if (over) return@guarded
            idle?.cancel()
            if (!fits(ears != null)) return@guarded giveUp()
            val model = ears ?: open().also { ears = it }
            model.begin()
            ready = true
            idle = scope.launch {
                delay(KEEP_MS)
                close()
            }
        }

        private fun work() = guarded {
            val sound = synchronized(waiting) {
                asked = false
                val all = ByteArray(bytes)
                var at = 0
                for (piece in waiting) {
                    piece.copyInto(all, at)
                    at += piece.size
                }
                waiting.clear()
                bytes = 0
                all
            }
            val model = ears
            if (over || !ready || model == null || sound.isEmpty()) return@guarded
            checked += sound.size
            if (checked >= CHECK_EVERY) {
                checked = 0
                if (!fits(true)) return@guarded giveUp()
            }
            model.add(Sound.fromPcm16(sound))
            while (!over && model.step()) Unit
            val words = model.words()
            if (over || words == said) return@guarded
            said = words
            say(words)
        }

        private fun guarded(work: () -> Unit) {
            try {
                work()
            } catch (error: Throwable) {
                // Whatever it is, it must not take the bubble down.
                report("No preview", error)
                restUntil = now() + REST_MS
                giveUp()
            }
        }
    }

    companion object {
        private const val SECOND = Sound.RATE * 2
        /** So much unheard sound means the phone can't keep up. The first words also wait for the model to load. */
        const val MOST_WAITING = 8 * SECOND
        private const val CHECK_EVERY = 2 * SECOND
        private const val REST_MS = 10 * 60_000L
        private const val KEEP_MS = 10 * 60_000L

        /** Behind whatever is on the screen, but not so far that Android parks it. */
        private fun calm() = android.os.Process.setThreadPriority(5)
    }
}
