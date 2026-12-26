package app.bawk.tryout

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import app.bawk.voice.core.Category
import app.bawk.voice.core.ChatHabits
import app.bawk.voice.core.Cleanup
import app.bawk.voice.core.Snippet
import app.bawk.voice.core.Style
import app.bawk.voice.core.Term
import app.bawk.voice.core.Tone
import app.bawk.voice.core.style.Spelling
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith

/** The writing rules on a phone: its regular expressions are not those of the PC that runs the other tests. */
@RunWith(AndroidJUnit4::class)
class WritingTest {
    private val clean = Class.forName("app.bawk.voice.core.rules.SpeechHabits").let { habits ->
        val method = habits.getMethod("clean", String::class.java)
        val instance = habits.getField("INSTANCE").get(null)
        return@let { said: String -> method.invoke(instance, said) as String }
    }

    // Only the rules, as the tests of :core call them.
    private val tidy = Cleanup::class.java.declaredMethods.single { it.name.startsWith("tidy$") && !it.name.endsWith("default") }

    @Test
    fun everyCaseIsWrittenAsExpected() {
        val all = read("cleanup-cases.json")
        val words = all.getJSONArray("dictionary").items().map { Term(it.getString("word"), it.getJSONArray("soundsLike").texts()) }
        val saved = all.getJSONArray("snippets").items().map { Snippet(it.getString("cue"), it.getString("text")) }
        val screen = all.getString("screenText")
        val wrong = all.getJSONArray("cases").items().mapNotNull { case ->
            val tone = Tone(Category.valueOf(case.getString("category").uppercase()), Style.valueOf(case.getString("style").uppercase()))
            val extras = case.getBoolean("extras")
            val written = tidy.invoke(
                Cleanup, case.getString("said"), tone, if (extras) words else emptyList<Term>(),
                if (extras) saved else emptyList<Snippet>(), if (extras) screen else "", ChatHabits(), Spelling.AMERICAN,
            )
            if (written == case.getString("written")) null else "$case became $written"
        }
        assertEquals("${wrong.size} differ", emptyList<String>(), wrong.take(8))
    }

    @Test
    fun aPhraseThatWasBegunAgainIsWrittenOnce() {
        val cases = read("restart-cases.json")
        for (case in cases.getJSONArray("changed").items()) assertEquals(case.getString("meant"), clean(case.getString("said")))
        for (said in cases.getJSONArray("kept").texts()) assertEquals(said, clean(said))
    }

    private fun read(name: String): JSONObject =
        JSONObject(InstrumentationRegistry.getInstrumentation().context.assets.open(name).reader().use { it.readText() })

    private fun JSONArray.items() = List(length()) { getJSONObject(it) }
    private fun JSONArray.texts() = List(length()) { getString(it) }
}
