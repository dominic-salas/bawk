package app.bawk.voice

import android.app.ActivityManager
import app.bawk.voice.core.Category
import app.bawk.voice.core.Settings
import app.bawk.voice.core.Style
import app.bawk.voice.core.Tone
import app.bawk.voice.service.freeTop
import app.bawk.voice.speech.Ears
import app.bawk.voice.speech.Order
import app.bawk.voice.speech.PhoneWriter
import app.bawk.voice.speech.Preview
import app.bawk.voice.speech.PreviewModel
import app.bawk.voice.speech.Recognizer
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf

@RunWith(RobolectricTestRunner::class)
class PreviewTest {
    /** Hears a word in every second of sound. */
    private class Fake(private val onStep: () -> Unit = {}) : Ears {
        @Volatile var closed = false
        private var samples = 0
        private var heard = 0
        override fun begin() { samples = 0; heard = 0 }
        override fun add(samples: FloatArray) { this.samples += samples.size }
        override fun step(): Boolean {
            if (samples < 16_000) return false
            onStep()
            samples -= 16_000
            heard++
            return true
        }
        override fun words() = (1..heard).joinToString(" ") { "w$it" }
        override fun close() { closed = true }
    }

    private val said = CopyOnWriteArrayList<String>()
    private val second = ByteArray(32_000)

    private fun soon(what: String, true_: () -> Boolean) {
        val until = System.nanoTime() + 5_000_000_000
        while (!true_()) {
            assertTrue("$what: $said", System.nanoTime() < until)
            Thread.sleep(2)
        }
    }

    @Test fun `words appear while someone talks, and each dictation starts empty`() {
        val opened = mutableListOf<Fake>()
        val preview = Preview(fits = { true }) { Fake().also(opened::add) }
        repeat(2) {
            said.clear()
            val live = preview.begin(said::add)!!
            for (n in 1..3) {
                live.add(second)
                soon("word $n") { said.lastOrNull() == (1..n).joinToString(" ") { "w$it" } }
            }
            live.stop()
        }
        assertEquals("the model is loaded once", 1, opened.size)
        preview.release()
        soon("closed") { opened[0].closed }
    }

    @Test fun `nothing is loaded on a hot or full phone`() {
        val opened = AtomicBoolean()
        val live = Preview(fits = { false }) { opened.set(true); Fake() }.begin(said::add)!!
        soon("gives up") { said == listOf("") }
        live.add(second)
        Thread.sleep(50)
        assertTrue(!opened.get() && said == listOf(""))
    }

    @Test fun `it stops when the phone gets hot halfway`() {
        val cool = AtomicBoolean(true)
        val live = Preview(fits = { cool.get() }) { Fake() }.begin(said::add)!!
        live.add(second)
        soon("first word") { said.lastOrNull() == "w1" }
        cool.set(false)
        repeat(3) { live.add(second) }
        soon("gives up") { said.last() == "" }
    }

    @Test fun `a phone that can't keep up is left in peace for ten minutes`() {
        var now = 0L
        val stuck = CountDownLatch(1)
        val preview = Preview(fits = { true }, now = { now }) { Fake { stuck.await() } }
        val live = preview.begin(said::add)!!
        live.add(second)
        Thread.sleep(100)
        val before = System.nanoTime()
        repeat(10) { live.add(second) }
        assertTrue("talking never waits for the preview", System.nanoTime() - before < 100_000_000)
        assertEquals(listOf(""), said)
        assertNull(preview.begin(said::add))
        stuck.countDown()
        Thread.sleep(100)
        assertEquals("nothing is shown afterwards", listOf(""), said)
        now = 10 * 60_000L
        assertNotNull(preview.begin(said::add))
    }

    @Test fun `a slow first load is no reason to rest`() {
        val loading = CountDownLatch(1)
        val preview = Preview(fits = { true }) { loading.await(); Fake() }
        val live = preview.begin(said::add)!!
        repeat(10) { live.add(second) }
        assertEquals(listOf(""), said)
        loading.countDown()
        val next = preview.begin(said::add)!!
        next.add(second)
        soon("next one works") { said.last() == "w1" }
    }

    @Test fun `a broken model only costs the preview`() {
        val preview = Preview(fits = { true }) { error("broken") }
        val live = preview.begin(said::add)!!
        soon("gives up") { said == listOf("") }
        live.add(second)
        assertNull(preview.begin(said::add))
    }

    @Test fun `the typed text is the same with, without and despite the preview`() = runBlocking {
        /** Says how much it was given, and what it adds up to. */
        class Exact : Recognizer {
            override fun warmUp() = Unit
            override suspend fun recognize(samples: FloatArray) = "Heard ${samples.size} and ${samples.sum()}"
        }
        val sound = List(100) { n -> ByteArray(1600) { ((it * 31 + n) % 90).toByte() } }
        suspend fun type(preview: Preview.Live?): String {
            val writing = PhoneWriter(Exact()).open(Order(Settings(), Tone(Category.PERSONAL, Style.CASUAL), ""))
            for (piece in sound) {
                val audio = piece.copyOf()
                writing.send(audio)
                preview?.add(audio)
            }
            return writing.finish().raw
        }
        val alone = type(null)
        assertTrue(alone, alone.startsWith("Heard 80000 "))
        assertEquals(alone, type(Preview(fits = { true }) { Fake() }.begin(said::add)))
        assertEquals(alone, type(Preview(fits = { false }) { Fake() }.begin(said::add)))
        assertEquals(alone, type(Preview(fits = { true }) { Fake { throw UnsatisfiedLinkError("broken") } }.begin(said::add)))
        assertEquals(alone, type(Preview(fits = { true }) { throw OutOfMemoryError() }.begin(said::add)))
    }

    @Test fun `only phones with room for both models get it`() {
        val context = RuntimeEnvironment.getApplication()
        fun phone(total: Double, free: Double, low: Boolean = false) =
            shadowOf(context.getSystemService(ActivityManager::class.java)).setMemoryInfo(
                ActivityManager.MemoryInfo().apply {
                    totalMem = (total * 1e9).toLong()
                    availMem = (free * 1e9).toLong()
                    lowMemory = low
                },
            )
        phone(total = 6.0, free = 4.0)
        assertTrue("6 GB is too little", !PreviewModel.isFor(context) && !PreviewModel.fits(context, loaded = false, writing = false))
        phone(total = 7.6, free = 2.0)
        assertTrue("8 GB is enough", PreviewModel.isFor(context) && PreviewModel.fits(context, loaded = false, writing = false))
        phone(total = 7.6, free = 1.5)
        assertTrue("the big model goes first", !PreviewModel.fits(context, loaded = false, writing = false))
        assertTrue("it is loaded already", PreviewModel.fits(context, loaded = false, writing = true))
        phone(total = 7.6, free = 4.0, low = true)
        assertTrue("the phone is short of memory", !PreviewModel.fits(context, loaded = true, writing = true))
    }

    @Test fun `the words stay off the text field where they can`() {
        fun top(bubble: Int, field: IntRange?) = freeTop(above = bubble - 110, below = bubble + 60, height = 100, room = 20..1000, field = field)
        assertEquals("above without a field", 390, top(500, null))
        assertEquals("above a chat's field", 390, top(500, 900..990))
        assertEquals("under a field above the bubble", 560, top(500, 300..480))
        assertEquals("under the bubble at the top", 110, top(50, 60..300))
        assertEquals("the field is everywhere", 390, top(500, 100..990))
        assertEquals("no room over the keyboard", 790, top(900, 700..890))
    }

    @Test fun `stopping ends the work at the next step`() {
        val steps = CopyOnWriteArrayList<Int>()
        val live = Preview(fits = { true }) { Fake { steps += 1; Thread.sleep(30) } }.begin(said::add)!!
        repeat(7) { live.add(second) }
        soon("started") { steps.isNotEmpty() }
        live.stop()
        Thread.sleep(150)
        assertTrue("$steps", steps.size <= 2 && said.isEmpty())
    }
}
