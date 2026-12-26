package app.bawk.voice.core

import kotlin.math.abs
import kotlin.math.sin
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertSame
import kotlin.test.assertTrue

class SoundTest {
    private fun tone(seconds: Double, level: Double = 0.3): ByteArray {
        val count = (seconds * Sound.RATE).toInt()
        return ByteArray(count * 2).also { out ->
            for (i in 0 until count) {
                val s = (sin(i.toDouble() / Sound.RATE * 1400) * level * 32767).toInt()
                out[i * 2] = s.toByte()
                out[i * 2 + 1] = (s shr 8).toByte()
            }
        }
    }

    @Test fun `samples keep their sign and size`() {
        val samples = Sound.fromPcm16(byteArrayOf(0, 0x40, 0, 0xC0.toByte(), 0xFF.toByte(), 0xFF.toByte(), 1))
        assertEquals(listOf(0.5f, -0.5f, -1 / 32768f), samples.toList())
    }

    @Test fun `a cut lands in the pause`() {
        val samples = Sound.fromPcm16(tone(20.0) + ByteArray(Sound.RATE * 2) + tone(3.0))
        assertTrue(Sound.quietestCut(samples).toDouble() / Sound.RATE in 20.0..21.0)
    }

    @Test fun `a whisper is raised and loud speech kept`() {
        assertTrue(Sound.evenLevel(Sound.fromPcm16(tone(1.0, 0.01))).maxOf { abs(it) } > 0.25)
        val loud = Sound.fromPcm16(tone(1.0, 0.8))
        assertSame(loud, Sound.evenLevel(loud))
    }

    @Test fun `silence and clicks are empty`() {
        assertTrue(Sound.isEmpty(FloatArray(0)))
        assertTrue(Sound.isEmpty(FloatArray(Sound.RATE)))
        assertTrue(Sound.isEmpty(Sound.fromPcm16(tone(0.1))))
        assertTrue(!Sound.isEmpty(Sound.fromPcm16(tone(1.0))))
    }

    @Test fun `long speech is cut into parts and loses nothing`() {
        val parts = mutableListOf<FloatArray>()
        val speech = SpeechParts(parts::add)
        val whole = tone(70.0)
        for (start in whole.indices step 1600) speech.add(whole.copyOfRange(start, minOf(start + 1600, whole.size)))
        speech.finish()
        assertTrue(parts.size >= 3 && parts.all { it.size <= Sound.CHUNK_SECONDS * Sound.RATE })
        assertEquals(Sound.fromPcm16(whole).toList(), parts.flatMap { it.toList() })
    }
}
