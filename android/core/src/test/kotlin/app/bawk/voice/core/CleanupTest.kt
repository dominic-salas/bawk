package app.bawk.voice.core

import app.bawk.voice.core.rules.Restarts
import app.bawk.voice.core.rules.SpeechHabits
import kotlin.test.Test
import kotlin.test.assertEquals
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

    @Test fun `a long text takes no time`() {
        val start = System.nanoTime()
        assertEquals("It was fine.", Restarts.drop("It's, ".repeat(3000) + "it was fine."))
        Restarts.drop("it's not that, I think it was and ".repeat(500))
        assertTrue(System.nanoTime() - start < 2_000_000_000)
    }

    @Test fun `snippet text is never changed`() {
        val saved = "12 Main St, um, Unit five\nSpringfield"
        for (style in Style.entries) {
            assertEquals(saved, Cleanup.process("My address.", Tone(Category.WORK, style), snippets = listOf(Snippet("my address", saved))))
        }
    }

    @Test fun `silence writes nothing`() {
        for (said in listOf("", "  ", "Um.", "uh, um")) assertEquals("", Cleanup.process(said, Tone(Category.OTHER, Style.FORMAL)))
    }
}
