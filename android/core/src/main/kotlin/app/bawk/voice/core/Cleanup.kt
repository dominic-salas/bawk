package app.bawk.voice.core

import app.bawk.voice.core.rules.Numbers
import app.bawk.voice.core.rules.SpeechHabits
import app.bawk.voice.core.rules.SpokenFormat
import app.bawk.voice.core.rules.Tones
import app.bawk.voice.core.rules.Vocabulary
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
        return tidy(Hearing.fix(raw), tone, dictionary, snippets.filterNot { it.alone }, screenText, habits, spelling)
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
        var text = SpeechHabits.clean(held.text)
        text = SpokenFormat.codeNames(text)
        text = Vocabulary.applyDictionary(text, dictionary)
        text = SpokenFormat.lists(SpokenFormat.punctuation(text))
        text = Numbers.toDigits(text)
        text = Vocabulary.matchNames(text, Vocabulary.namesOnScreen(screenText))
        text = Vocabulary.applyDictionary(SpeechHabits.capitalizeSentences(text), dictionary)
        // Before the dictionary has its last word, so that a name such as "Color Labs" is not respelled.
        text = Vocabulary.applyDictionary(Spellings.write(text, spelling), dictionary)
        if (tone.style == Style.TEXTING) text = Texting.shorten(text, habits)
        if (tone.style == Style.FORMAL) text = Letters.write(text)
        val keep = (dictionary.flatMap { it.word.split(' ') } + habits.shorts.map { it.write }).toSet()
        text = Tones.apply(text, tone.style, tone.category, keep)
        if (tone.style == Style.FORMAL && tone.category == Category.EMAIL) text = Letters.layOut(text)
        return Vocabulary.releaseSnippets(text, held.saved)
    }

    private val ask = Regex("""^(?:type|insert|paste|write|put|drop)(?: in)? """)

    /** The saved text when the whole dictation is a cue such as "my address" or "type my address". */
    private fun wholeSnippet(raw: String, snippets: List<Snippet>): String? {
        val said = raw.trim().trimEnd('.', '!', '?', ',').lowercase().replace(ask, "")
        return snippets.firstOrNull { s -> s.alone && s.cue.split(",").any { it.trim().lowercase() == said } }?.text
    }
}
