package app.bawk.voice.core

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
