package app.bawk.voice.core.rules

import app.bawk.voice.core.Snippet
import app.bawk.voice.core.Term

/** Dictionary spellings, snippets, and names seen on the screen. */
internal object Vocabulary {
    // Shorter words are not matched in two parts: "Todo" would catch "to do".
    private const val SPLITTABLE = 8
    private const val NAME_LIMIT = 40
    private const val ALIKE = 0.6

    private val separators = pattern("""[\s_-]+""")
    private val letterGroups = pattern("""[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+""")
    private val digitWords = "zero one two three four five six seven eight nine".words()

    // Everyday words that are also names or acronyms. In small letters they are the everyday word.
    private val everyday = (
        "it us or in is am as at an so do go no me we he be by my to up on of if who was can has all will mark may bill " +
            "pat grace hope art rose sue jack drew rob chase frank faith joy summer dawn miles max ray pam app and the for " +
            "are not but you now new one two tag led add ad ram rip sad sea see set tip"
        ).words().toSet()

    fun applyDictionary(said: String, terms: List<Term>): String {
        var text = said
        var letters = lettersOf(said)
        for (term in terms.sortedByDescending { it.word.length }) {
            for (heard in numberTwins(term.word) + term.soundsLike) {
                // Hundreds of patterns are slow on a phone, and nearly none of the words are in any one text.
                if (heard.isBlank() || lettersOf(heard) !in letters) continue
                val changed = matcher(heard).replace(text) { if (it.value in everyday) it.value else term.word }
                if (changed != text) letters = lettersOf(changed)
                text = changed
            }
        }
        return text
    }

    /** What a pattern must find whatever the capitals and separators, so its absence rules a match out. */
    private fun lettersOf(text: String) = text.filter(Char::isLetterOrDigit).lowercase()

    /** Letter and digit groups: "OpenGL" to Open, GL. */
    private fun pieces(word: String): List<String> =
        if (word.isEmpty() || !word.all(Char::isLetterOrDigit)) listOf(word)
        else letterGroups.findAll(word).map { it.value }.toList().ifEmpty { listOf(word) }

    /** Matches the same letters whatever the capitals, spaces or hyphens between pieces. */
    private fun matcher(phrase: String): Regex = matchers.getOrPut(phrase) { newMatcher(phrase) }

    // Every dictation uses the same words, and building their patterns takes longer than using them.
    private val matchers = java.util.concurrent.ConcurrentHashMap<String, Regex>()

    private fun newMatcher(phrase: String): Regex {
        val pieces = phrase.trim().split(separators).flatMap(::pieces)
        // The last dot of "the U.S. office" goes too, unless it also ends the sentence.
        val lastDot = """(?:(?<=\.\w)\.(?=(?-i:\s+[a-z])|[,;:?!]))?"""
        return anyCase(
            """(?<![\w@/])(?<!\w\.)""" + pieces.joinToString("[ .-]?") { spelled(it, pieces.size == 1) } + """(?!\w)$lastDot""",
        )
    }

    /**
     * An acronym may be heard letter by letter: "H D zero", "E.L.R.S." Two letters on their own are only joined by
     * a dot, since "plan A I think" is not about AI. A long word may be heard as two: "lake view".
     */
    private fun spelled(piece: String, alone: Boolean): String {
        val letters = piece.map { Regex.escape(it.toString()) }
        val isAcronym = piece.any(Char::isLetter) && piece == piece.uppercase()
        return when {
            isAcronym && piece.length == 2 && alone -> letters.joinToString("""\.?""")
            isAcronym && piece.length in 2..5 -> letters.joinToString("[ .-]?")
            piece.length >= SPLITTABLE -> letters.joinToString("[ -]?")
            else -> Regex.escape(piece)
        }
    }

    private val endsInWord = pattern("""\w[ _-]?$""")

    /** "GameZero" may arrive as "Game0" once numbers are written with digits, and the reverse. */
    private fun numberTwins(phrase: String): Set<String> {
        val twins = linkedSetOf(phrase)
        for ((digit, name) in digitWords.withIndex()) {
            val rest = phrase.dropLast(name.length)
            // The number must be a piece of its own, so "Tone" is not "T1".
            val isPiece = phrase.lowercase().endsWith(name) && endsInWord.containsMatchIn(rest) &&
                (phrase[rest.length].isUpperCase() || rest.last() in " _-")
            if (isPiece) twins += rest + digit
            else if (phrase.length > 2 && phrase.endsWith("$digit") && !phrase[phrase.length - 2].isDigit()) twins += "${phrase.dropLast(1)} $name"
        }
        return twins
    }

    class Held(val text: String, val saved: Map<String, String>)

    /** Swaps each spoken cue for a mark, so later steps can't alter the saved text. */
    fun holdSnippets(said: String, snippets: List<Snippet>): Held {
        var text = said
        val saved = linkedMapOf<String, String>()
        for (snippet in snippets.filterNot { it.alone }.sortedByDescending { it.cue.length }) {
            val words = cueWord.findAll(snippet.cue.replace('’', '\'')).map { Regex.escape(it.value) }.toList()
            if (words.isEmpty()) continue
            val mark = "⟦${saved.size}⟧"
            val changed = anyCase("""(?<!\w)""" + words.joinToString("""[\s,.-]+""") + """(?!\w)""").replace(text) { mark }
            if (changed != text) saved[mark] = snippet.text
            text = changed
        }
        return Held(text, saved)
    }

    fun releaseSnippets(text: String, saved: Map<String, String>): String {
        if (saved.size == 1 && onlySnippet.matches(text)) return saved.values.first()
        return heldMark.replace(text) { saved[it.value] ?: it.value }
    }

    private val cueWord = pattern("""[\w']+""")
    private val heldMark = pattern("""⟦\d+⟧""")
    private val onlySnippet = pattern("""\s*⟦0⟧[.!?]?\s*""")

    private val common = (
        "I I'm I'll I've I'd The This That There They We You He She It And But So If What When Where Why How Monday " +
            "Tuesday Wednesday Thursday Friday Saturday Sunday January February March April May June July August " +
            "September October November December Yes No Ok Okay Thanks Thank Hey Hi Hello Good Please Can Could Would " +
            "Should Will Is Are Was Were Do Did Does Have Has Had Not New Send Reply Search Message Settings Back Today " +
            "Tomorrow Yesterday My Your Our"
        ).words().toSet()
    private val name = pattern("""\b[A-Z][a-z]+(?:[A-Z][a-z]+)*\b""")
    private val startsSentence = pattern("""(?:^|[.!?\n]\s*)$""")

    fun namesOnScreen(context: String): List<String> =
        name.findAll(context).map { it.value }.filter { it.length > 2 && it !in common }.distinct().take(NAME_LIMIT).toList()

    /**
     * Respells a heard name as the on-screen one when they sound the same. Only words already written as names
     * inside a sentence are touched, because matching everyday words by sound changes meaning.
     */
    fun matchNames(text: String, names: List<String>): String {
        if (names.isEmpty()) return text
        return name.replace(text) { m ->
            val word = m.value
            if (word in names || word in common || startsSentence.containsMatchIn(text.substring(0, m.range.first))) {
                return@replace word
            }
            names.filter { sound(it) == sound(word) && likeness(it.lowercase(), word.lowercase()) >= ALIKE }.singleOrNull() ?: word
        }
    }

    private val soundSwaps = listOf(
        "ph" to "f", "ck" to "k", "sch" to "sh", "th" to "t", "c" to "k", "q" to "k", "z" to "s", "wh" to "w",
        "gh" to "g", "j" to "g", "x" to "ks",
    )

    /** A rough sound key: enough to tie Kathryn to Catherine, not Mark to Mike. */
    private fun sound(word: String): String {
        val w = soundSwaps.fold(word.lowercase()) { all, (from, to) -> all.replace(from, to) }
        val key = (if (w[0] in "aeiouy") 'a' else w[0]) + w.drop(1).filter { it !in "aeiouyhw" }
        return key.filterIndexed { i, c -> i == 0 || c != key[i - 1] }
    }

    /** Share of letters in common runs, from 0 to 1. The longest run counts first, then the parts on each side. */
    private fun likeness(a: String, b: String): Double = 2.0 * shared(a, b) / (a.length + b.length)

    private fun shared(a: String, b: String): Int {
        var size = 0
        var startA = 0
        var startB = 0
        for (i in a.indices) for (j in b.indices) {
            var run = 0
            while (i + run < a.length && j + run < b.length && a[i + run] == b[j + run]) run++
            if (run > size) {
                size = run
                startA = i
                startB = j
            }
        }
        if (size == 0) return 0
        return size + shared(a.take(startA), b.take(startB)) + shared(a.drop(startA + size), b.drop(startB + size))
    }
}
