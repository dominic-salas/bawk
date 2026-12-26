package app.bawk.voice

import app.bawk.voice.core.Category
import app.bawk.voice.core.Settings
import app.bawk.voice.core.Style
import app.bawk.voice.core.Tone
import app.bawk.voice.speech.DictationException
import app.bawk.voice.speech.Order
import app.bawk.voice.speech.PhoneWriter
import app.bawk.voice.speech.Recognizer
import java.io.File
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class PhoneWriterTest {
    private class Fake(private val answer: (Int) -> String) : Recognizer {
        val sizes = mutableListOf<Int>()
        override fun warmUp() = Unit
        override suspend fun recognize(samples: FloatArray): String = synchronized(sizes) {
            sizes += samples.size
            answer(sizes.size)
        }
    }

    private fun order(settings: Settings = Settings(), screen: String = "") = Order(settings, Tone(Category.PERSONAL, Style.CASUAL), screen)

    @Test fun `spoken pieces come out as one tidy text`() = runBlocking {
        val live = PhoneWriter(Fake { "um, coffee at 2, actually 3." }).open(order())
        repeat(20) { live.send(ByteArray(1600) { 40 }) }
        val answer = live.finish()
        assertEquals("Coffee at 3", answer.text)
        assertEquals("um, coffee at 2, actually 3.", answer.raw)
    }

    @Test fun `the texting style shortens`() = runBlocking {
        val texting = Order(Settings(), Tone(Category.PERSONAL, Style.TEXTING), "")
        val live = PhoneWriter(Fake { "I don't know, ask Sam. Let me know." }).open(texting)
        live.send(ByteArray(9000))
        assertEquals("idk ask sam. lmk", live.finish().text)
    }

    @Test fun `a kept recording is written in full`() = runBlocking {
        val file = File.createTempFile("speech", ".pcm").apply { writeBytes(ByteArray(60 * 32_000) { 40 }); deleteOnExit() }
        val fake = Fake { "Part $it." }
        assertEquals(60 * 16_000, PhoneWriter(fake).write(file, order()).let { fake.sizes.sum() })
    }

    @Test fun `screen text is used only when allowed`() = runBlocking {
        val writer = PhoneWriter(Fake { "I talked to Catherine about it." })
        suspend fun say(settings: Settings) = writer.open(order(settings, "Kathryn Nguyen")).run { send(ByteArray(9000)); finish().text }
        assertEquals("I talked to Kathryn about it", say(Settings()))
        assertEquals("I talked to Catherine about it", say(Settings(useScreenText = false)))
    }

    @Test fun `a missing model is reported`() {
        val live = PhoneWriter(Fake { throw DictationException("no_model") }).open(order())
        live.send(ByteArray(9000))
        assertEquals("no_model", assertThrows(DictationException::class.java) { runBlocking { live.finish() } }.code)
    }
}
