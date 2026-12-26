package app.bawk.voice.core.rules

import app.bawk.voice.core.Category
import app.bawk.voice.core.Style

/** The writing styles, applied last. Texting is very casual text whose words were shortened before. */
internal object Tones {
    private val listLine = pattern("""^(?:- |\d+\. )""")
    private val endsInWord = pattern("""[\w)"'%⟧]$""")
    private val sentence = pattern("""[^.!?\n]+(?:[.!?]+(?=\s|$)|[.!?](?=\S)[^.!?\n]*)*[.!?]*""")
    private val lonePeriod = pattern("""(?<!\.)\.$""")
    // The period of "p.m." or "etc." belongs to the word.
    private val finalPeriod = pattern("""(?<!\.)(?<!\b[a-zA-Z]\.[a-zA-Z])(?<!\betc)\.$""")
    private val comma = pattern(""",(?=\s)""")
    private val word = pattern("""(?<![\w@/⟦])[A-Za-z][\w']*""")
    private val capital = pattern("[A-Z]")
    private val glad = anyCase(
        """\b(?:thanks|thank you|great|awesome|amazing|love|congrats|congratulations|can't wait|excited""" +
            """|perfect|wonderful|fantastic|happy|yes|yay|welcome|nice|cool|fun|brilliant)\b""",
    )
    private val heavy = anyCase(
        """\b(?:sorry|unfortunately|sad|died|death|funeral|sick|hospital|condolences|bad news|regret""" +
            """|apologi[sz]e|failed|worried|not|never)\b|n't\b(?<!can't)""",
    )

    fun apply(text: String, style: Style, category: Category, keep: Set<String>): String {
        if (text.isBlank()) return ""
        if (style == Style.FORMAL) return endSentence(text)
        if (style == Style.EXCITED) return moreExclamation(endSentence(text))
        val isSmall = style == Style.VERY_CASUAL || style == Style.TEXTING
        var out = fewerCommas(text)
        val isChat = category == Category.PERSONAL || category == Category.WORK
        if (isChat || isSmall) out = finalPeriod.replace(out.trimEnd(), "")
        return if (isSmall) lower(out, keep) else out
    }

    private fun endSentence(text: String): String {
        val whole = text.trimEnd()
        val last = whole.substringAfterLast('\n')
        val open = !listLine.containsMatchIn(last) && endsInWord.containsMatchIn(last)
        return if (open) "$whole." else whole
    }

    /** Removes a lone comma from a sentence. Series and numbers keep theirs. */
    private fun fewerCommas(text: String): String = sentence.replace(text) { m ->
        if (comma.findAll(m.value).count() == 1) comma.replace(m.value, "") else m.value
    }

    private fun lower(text: String, keep: Set<String>): String = word.replace(text) { m ->
        val w = m.value
        if (w in keep || capital.containsMatchIn(w.drop(1)) || '_' in w) w else w.lowercase()
    }

    private fun moreExclamation(text: String): String {
        val last = sentence.findAll(text).lastOrNull()?.range?.first
        return sentence.replace(text) { m ->
            val s = m.value
            val calm = !lonePeriod.containsMatchIn(s) || heavy.containsMatchIn(s)
            if (!calm && (m.range.first == last || glad.containsMatchIn(s))) s.dropLast(1) + "!" else s
        }
    }
}
