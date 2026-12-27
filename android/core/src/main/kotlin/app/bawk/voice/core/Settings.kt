package app.bawk.voice.core

import app.bawk.voice.core.style.ShortForms
import app.bawk.voice.core.style.Spelling
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class Term(val word: String, val soundsLike: List<String> = emptyList())

@Serializable
data class Snippet(
    val cue: String,
    val text: String,
    /** Only when the cue is all that was said, so "I'll send you my address" stays as it is. Commas separate cues. */
    val alone: Boolean = false,
)

/** A spelling the person fixed by hand after a dictation, waiting for their yes. */
@Serializable
data class Suggestion(val heard: String, val fixed: String)

/** What to write in chats when something longer is said. */
@Serializable
data class Short(val said: String, val write: String)

/** How the Texting style shortens things. [without] names built-in short forms that are off. */
class ChatHabits(
    val veryShort: Boolean = false,
    val shorts: List<Short> = emptyList(),
    val without: Set<String> = emptySet(),
)

/** A key on a connected button, deck or keyboard, or a volume key, that starts and stops dictation. */
@Serializable
data class TalkKey(val code: Int, val modifiers: Int = 0, val name: String = "")

@Serializable
data class Settings(
    val styles: Map<Category, Style> = emptyMap(),
    val apps: Map<String, AppRule> = emptyMap(),
    val dictionary: List<Term> = emptyList(),
    val snippets: List<Snippet> = emptyList(),
    val suggestions: List<Suggestion> = emptyList(),
    val dismissed: List<Suggestion> = emptyList(),
    val spelling: Spelling = Spelling.AMERICAN,
    /** Also the shortest forms, such as "u" and "ppl", in the Texting style. */
    val veryShort: Boolean = false,
    /** The person's own short forms for chats. */
    val shorts: List<Short> = emptyList(),
    /** Built-in short forms that were turned off, by what is said. */
    val withoutShorts: Set<String> = emptySet(),
    /** Short forms typed back in full once. The second time turns them off. */
    val undone: List<Suggestion> = emptyList(),
    /** Null while no key is set. */
    val talkKey: TalkKey? = null,
    /** "Press send" sends each line of a chat as its own message. */
    val sendLines: Boolean = true,
    /** Ends a tapped recording in a chat once the person stops talking. */
    val stopInChats: Boolean = true,
    val useScreenText: Boolean = true,
    val learnFromFixes: Boolean = true,
    val keepHistory: Boolean = true,
    val bubbleOn: Boolean = true,
    /** Shows what was heard so far next to the bubble. */
    val showWords: Boolean = true,
    val bubbleScale: Float = 1f,
    val bubbleOpacity: Float = 0.7f,
    val bubbleX: Float = 1f,
    val bubbleY: Float = 0.45f,
    val snoozedUntil: Long = 0,
) {
    fun styleOf(category: Category): Style =
        styles[category]?.takeIf { it in category.styles } ?: category.defaultStyle

    val chatHabits: ChatHabits get() = ChatHabits(veryShort, shorts, withoutShorts)

    fun withTerm(term: Term): Settings {
        val clean = Term(term.word.trim(), term.soundsLike.map { it.trim() }.filter { it.isNotEmpty() }.distinct())
        if (clean.word.isEmpty()) return this
        val old = dictionary.find { it.word.equals(clean.word, ignoreCase = true) }
        val merged = clean.copy(soundsLike = (old?.soundsLike.orEmpty() + clean.soundsLike).distinct())
        return copy(dictionary = (dictionary - setOfNotNull(old) + merged).sortedBy { it.word.lowercase() })
    }

    fun withSnippet(snippet: Snippet): Settings {
        val cue = snippet.cue.trim()
        if (cue.isEmpty() || snippet.text.isEmpty()) return this
        val others = snippets.filterNot { it.cue.equals(cue, ignoreCase = true) }
        return copy(snippets = (others + snippet.copy(cue = cue)).sortedBy { it.cue.lowercase() })
    }

    fun withShort(short: Short): Settings {
        val clean = Short(short.said.trim(), short.write.trim())
        if (clean.said.isEmpty() || clean.write.isEmpty()) return this
        val others = shorts.filterNot { it.said.equals(clean.said, ignoreCase = true) }
        return copy(shorts = (others + clean).sortedBy { it.said.lowercase() })
    }

    fun suggest(changes: List<Suggestion>): Settings {
        val (lengthened, other) = changes.partition(Corrections::isLengthened)
        return lengthened.fold(this, Settings::lengthen).suggestShort(other)
    }

    /** Typing "tomorrow" over "tmrw" once can be a one-off. Twice means that it is not wanted. */
    private fun lengthen(fix: Suggestion): Settings {
        val same = Suggestion(fix.heard.lowercase(), fix.fixed.lowercase())
        // What was learned from one fix is also forgotten after one.
        if (same !in undone && shorts.none { ShortForms.undoes(fix, it) }) return copy(undone = (undone + same).takeLast(30))
        val off = ShortForms.builtIn.filter { ShortForms.undoes(fix, it) }.map { it.said }
        return copy(undone = undone - same, shorts = shorts.filterNot { ShortForms.undoes(fix, it) }, withoutShorts = withoutShorts + off)
    }

    private fun suggestShort(changes: List<Suggestion>): Settings {
        // An abbreviation is clear from one fix, and only changes chats.
        val (abbreviated, found) = changes.partition(Corrections::isAbbreviation)
        return abbreviated.fold(this) { all, fix -> all.withShort(Short(fix.heard.lowercase(), fix.fixed)) }.suggestWords(found)
    }

    private fun suggestWords(found: List<Suggestion>): Settings {
        val fresh = found.filter { s ->
            s !in suggestions && s !in dismissed && dictionary.none { it.word == s.fixed && s.heard in it.soundsLike }
        }
        // The same name fixed a second time needs no question.
        val again = found.filter { it in suggestions && isName(it) }.distinct()
        val asked = if (fresh.isEmpty()) this else copy(suggestions = (suggestions + fresh).takeLast(30))
        return again.fold(asked) { all, fix -> all.accept(fix) }
    }

    /** Another spelling with a capital or digit in it, so a name and not an everyday word. */
    private fun isName(s: Suggestion): Boolean =
        s.fixed.any { it.isUpperCase() || it.isDigit() } && !s.heard.equals(s.fixed, ignoreCase = true) && s.heard.any { it.isUpperCase() }

    fun accept(suggestion: Suggestion): Settings {
        val sounds = if (suggestion.heard.equals(suggestion.fixed, ignoreCase = true)) emptyList() else listOf(suggestion.heard)
        return withTerm(Term(suggestion.fixed, sounds)).copy(suggestions = suggestions - suggestion)
    }

    fun dismiss(suggestion: Suggestion): Settings =
        copy(suggestions = suggestions - suggestion, dismissed = (dismissed + suggestion).takeLast(200))

    /** The part worth carrying to another phone. */
    fun forBackup(): Settings = copy(snoozedUntil = 0)

    fun restoredFrom(backup: Settings): Settings = backup.copy(snoozedUntil = snoozedUntil)
}

@Serializable
data class HistoryEntry(
    val id: Long,
    val app: String,
    val text: String,
    val raw: String = "",
    /** Name of the kept recording while a dictation still has to be retried. */
    val recording: String? = null,
    val style: Style = Style.FORMAL,
    val category: Category = Category.OTHER,
    /** From the end of speech to finished text. */
    val tookMs: Long = 0,
    /** Every wording since it was dictated, oldest first, so that undo still works after a restart. */
    val versions: List<String> = emptyList(),
    /** The selected text it was typed over. */
    val replaced: String = "",
    /** Taken out of the field again, so there is nothing left to undo. */
    val undone: Boolean = false,
) {
    val failed: Boolean get() = recording != null
}

const val HISTORY_LIMIT = 500

fun List<HistoryEntry>.with(entry: HistoryEntry): List<HistoryEntry> =
    (listOf(entry) + filterNot { it.id == entry.id }).sortedByDescending { it.id }.take(HISTORY_LIMIT)
