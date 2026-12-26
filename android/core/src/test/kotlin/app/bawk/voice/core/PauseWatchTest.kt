package app.bawk.voice.core

import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class PauseWatchTest {
    private val random = Random(4)

    /** Seconds until it fires, given pieces of (seconds, loudness). Speech swings the way syllables do. */
    private fun firesAt(vararg parts: Pair<Double, Float>, noise: Float): Double? {
        val watch = PauseWatch()
        var ms = 0
        for ((seconds, level) in parts) repeat((seconds * 20).toInt()) {
            ms += 50
            val swing = if (level > noise && it % 6 == 5) noise else level
            if (watch.hear((swing + random.nextFloat() * 0.06f).coerceIn(0f, 1f))) return ms / 1000.0
        }
        return null
    }

    @Test fun `stops after talk and a pause`() = assertEquals(4.5, firesAt(2.0 to 0.7f, 4.0 to 0.1f, noise = 0.1f)!!, 0.3)

    @Test fun `works with a whisper and with steady noise`() {
        assertEquals(5.5, firesAt(1.0 to 0.05f, 2.0 to 0.35f, 4.0 to 0.05f, noise = 0.05f)!!, 0.3)
        assertEquals(5.5, firesAt(1.0 to 0.45f, 2.0 to 0.8f, 4.0 to 0.45f, noise = 0.45f)!!, 0.3)
    }

    @Test fun `short breaks and silence before talking do not stop it`() {
        assertNull(firesAt(2.0 to 0.7f, 2.0 to 0.1f, 2.0 to 0.7f, 2.0 to 0.1f, noise = 0.1f))
        assertNull(firesAt(20.0 to 0.1f, noise = 0.1f))
        assertNull(firesAt(60.0 to 0.7f, noise = 0.1f))
    }
}
