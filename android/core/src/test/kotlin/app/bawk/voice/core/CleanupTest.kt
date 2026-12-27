package app.bawk.voice.core

import app.bawk.voice.core.rules.Restarts
import app.bawk.voice.core.rules.SpeechHabits
import app.bawk.voice.core.rules.safely
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import kotlinx.serialization.Serializable

/** What is said and what must be written, for the rules that every style shares. */
class CleanupTest {
    @Serializable
    private data class Case(val said: String, val style: Style, val category: Category, val extras: Boolean, val written: String)

    @Serializable
    private data class Cases(val dictionary: List<Term>, val snippets: List<Snippet>, val screenText: String, val cases: List<Case>)

    @Test fun `every case is written as expected`() {
        val all = json.decodeFromString<Cases>(javaClass.getResource("/cleanup-cases.json")!!.readText())
        assertTrue(all.cases.size > 500)
        val wrong = all.cases.parallelStream().map { case ->
            val tone = Tone(case.category, case.style)
            val written =
                if (case.extras) Cleanup.tidy(case.said, tone, all.dictionary, all.snippets, all.screenText)
                else Cleanup.tidy(case.said, tone)
            if (written == case.written) "" else "\nsaid  $case\nwrote $written"
        }.toList().filter { it.isNotEmpty() }
        assertEquals(emptyList(), wrong.take(8), "${wrong.size} of ${all.cases.size} differ")
    }

    @Serializable
    private data class Restart(val said: String, val meant: String)

    @Serializable
    private data class RestartCases(val changed: List<Restart>, val kept: List<String>)

    @Test fun `a phrase that was begun again is written once`() {
        val cases = json.decodeFromString<RestartCases>(javaClass.getResource("/restart-cases.json")!!.readText())
        // What stays may be meant.
        for ((said, meant) in cases.changed + cases.kept.map { Restart(it, it) }) {
            assertEquals(meant, Restarts.drop(said))
            assertEquals(meant, SpeechHabits.clean(said))
        }
    }

    @Test fun `a beginning that was given up is dropped`() {
        val cases = json.decodeFromString<RestartCases>(javaClass.getResource("/unfinished-cases.json")!!.readText())
        for ((said, meant) in cases.changed + cases.kept.map { Restart(it, it) }) {
            assertEquals(meant, SpeechHabits.clean(said))
        }
    }

    @Test fun `a long text takes no time`() {
        val start = System.nanoTime()
        assertEquals("It was fine.", Restarts.drop("It's, ".repeat(3000) + "it was fine."))
        Restarts.drop("it's not that, I think it was and ".repeat(500))
        for (said in listOf("people don't really they're ", "I went to the ", "in the ", "so I can't even ")) {
            // Up to a thousand words without a stop, more than anybody says in one dictation.
            SpeechHabits.clean(said.repeat(250))
        }
        assertTrue(System.nanoTime() - start < 3_000_000_000)
    }

    @Test fun `snippet text is never changed`() {
        val saved = "12 Main St, um, Unit five\nSpringfield"
        for (style in Style.entries) {
            assertEquals(saved, Cleanup.process("My address.", Tone(Category.WORK, style), snippets = listOf(Snippet("my address", saved))))
        }
    }

    @Test fun `a code name on its own gets no full stop`() {
        val term = listOf(Term("maxRetryCount", listOf("max retry count")))
        for (style in listOf(Style.FORMAL, Style.CASUAL, Style.EXCITED)) {
            fun write(said: String) = Cleanup.process(said, Tone(Category.OTHER, style), term)
            assertEquals("maxRetryCount", write("Camel case max retry count."))
            assertEquals("maxRetryCount", write("Max retry count."))
            assertEquals("user_id", write("snake case user id"))
            assertEquals("main-page", write("Kebab case main page."))
            assertEquals("UserProfile", write("Pascal case user profile."))
        }
        fun formal(said: String) = Cleanup.process(said, Tone(Category.OTHER, Style.FORMAL), term)
        assertEquals("Rename it to maxRetryCount.", formal("Rename it to camel case max retry count."))
        assertEquals("GitHub.", formal("GitHub."))
        assertEquals("Hello.", formal("Hello."))
        assertEquals("Re-entry.", formal("Re-entry."))
        assertEquals("Is it user_id?", formal("Is it snake case user id?"))
    }

    @Test fun `a decimal stays one and is never made of two numbers`() {
        fun formal(said: String) = Cleanup.process(said, Tone(Category.OTHER, Style.FORMAL))
        assertEquals("It is 2.03.", formal("It is 2.03."))
        assertEquals("It is 2.03.", formal("It is two point zero three."))
        for (said in listOf("Two, no, three.", "Two no three.", "Two oh three.", "2, no, 3.", "2 no 3.", "2 0 3", "Two, oh, three.")) {
            assertFalse("2.03" in formal(said), said)
        }
    }

    @Test fun `the words stay when a rule fails`() {
        // Every rule that asks for the dictionary fails.
        val broken = object : AbstractList<Term>() {
            override val size = 1
            override fun get(index: Int): Term = error("broken")
        }
        for (style in listOf(Style.FORMAL, Style.CASUAL, Style.TEXTING)) for (category in Category.entries) {
            val written = Cleanup.process("Um, the train leaves on Friday.", Tone(category, style), broken)
            assertTrue("train leaves on fri" in written.lowercase(), written)
            assertFalse("um" in written.lowercase(), written)
        }
        assertEquals("as said", safely("as said") { throw StackOverflowError() })
    }

    @Test fun `silence writes nothing`() {
        for (said in listOf("", "  ", "Um.", "uh, um")) assertEquals("", Cleanup.process(said, Tone(Category.OTHER, Style.FORMAL)))
    }
}
