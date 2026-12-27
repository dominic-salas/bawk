package app.bawk.voice.core

import app.bawk.voice.core.rules.Numbers
import app.bawk.voice.core.rules.SpeechHabits
import app.bawk.voice.core.rules.SpokenFormat
import app.bawk.voice.core.rules.Tones
import app.bawk.voice.core.rules.Vocabulary
import app.bawk.voice.core.rules.safely
import app.bawk.voice.core.style.Hearing
import app.bawk.voice.core.style.Letters
import app.bawk.voice.core.style.Spelling
import app.bawk.voice.core.style.Spellings
import app.bawk.voice.core.style.Texting

/** Turns recognized speech into the text to insert, with fixed rules only. When unsure, the words stay as they are. */
object Cleanup {
    fun process(
        raw: String,
        tone: Tone,
        dictionary: List<Term> = emptyList(),
        snippets: List<Snippet> = emptyList(),
        screenText: String = "",
        habits: ChatHabits = ChatHabits(),
        spelling: Spelling = Spelling.AMERICAN,
    ): String {
        wholeSnippet(raw, snippets)?.let { return it }
        return tidy(safely(raw, Hearing::fix), tone, dictionary, snippets.filterNot { it.alone }, screenText, habits, spelling)
    }

    internal fun tidy(
        raw: String,
        tone: Tone,
        dictionary: List<Term> = emptyList(),
        snippets: List<Snippet> = emptyList(),
        screenText: String = "",
        habits: ChatHabits = ChatHabits(),
        spelling: Spelling = Spelling.AMERICAN,
    ): String {
        if (raw.isBlank()) return ""
        val held = Vocabulary.holdSnippets(raw.replace('’', '\''), snippets)
        fun known(text: String) = Vocabulary.applyDictionary(text, dictionary)
        // A step that fails is left out, so the words are never lost.
        val said = SpeechHabits.clean(held.text)
        var text = safely(safely(said, SpokenFormat::codeNames), ::known)
        SpokenFormat.onlyCode(said, text)?.let { return it }
        text = safely(safely(text, SpokenFormat::punctuation), SpokenFormat::lists)
        text = safely(text, Numbers::toDigits)
        text = safely(text) { Vocabulary.matchNames(it, Vocabulary.namesOnScreen(screenText)) }
        text = safely(safely(text, SpeechHabits::capitalizeSentences), ::known)
        // Before the dictionary has its last word, so that a name such as "Color Labs" is not respelled.
        text = safely(safely(text) { Spellings.write(it, spelling) }, ::known)
        if (tone.style == Style.TEXTING) text = safely(text) { Texting.shorten(it, habits) }
        if (tone.style == Style.FORMAL) text = safely(text, Letters::write)
        text = safely(text) { all ->
            val keep = (dictionary.flatMap { it.word.split(' ') } + habits.shorts.map { it.write }).toSet()
            Tones.apply(all, tone.style, tone.category, keep)
        }
        if (tone.style == Style.FORMAL && tone.category == Category.EMAIL) text = safely(text, Letters::layOut)
        return Vocabulary.releaseSnippets(text, held.saved)
    }

    private val ask = Regex("""^(?:type|insert|paste|write|put|drop)(?: in)? """)

    /** The saved text when the whole dictation is a cue such as "my address" or "type my address". */
    private fun wholeSnippet(raw: String, snippets: List<Snippet>): String? {
        val said = raw.trim().trimEnd('.', '!', '?', ',').lowercase().replace(ask, "")
        return snippets.firstOrNull { s -> s.alone && s.cue.split(",").any { it.trim().lowercase() == said } }?.text
    }
}
