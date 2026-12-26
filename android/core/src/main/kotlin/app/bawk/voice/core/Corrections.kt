package app.bawk.voice.core

import app.bawk.voice.core.style.ShortForms

/** Finds spellings the person fixed by hand after text was inserted. */
object Corrections {
    private val word = Regex("""[\p{L}\p{N}][\p{L}\p{N}'’_+-]*""")
    private const val MAX_WORDS = 400
    private const val MAX_RUN = 3
    private const val MAX_PHRASE = 8

    fun find(inserted: String, edited: String): List<Suggestion> {
        val old = word.findAll(inserted).map { it.value }.toList()
        val new = word.findAll(edited).map { it.value }.toList()
        if (old.isEmpty() || new.isEmpty() || old.size > MAX_WORDS || new.size > MAX_WORDS) return emptyList()
        val kept = matches(old, new)
        // A field that no longer holds most of the dictation was cleared or rewritten.
        val rewritten = kept.size * 2 < old.size

        val found = mutableListOf<Suggestion>()
        var oldAt = 0
        var newAt = 0
        for ((o, n) in kept + (old.size to new.size)) {
            val heard = old.subList(oldAt, o)
            val fixed = new.subList(newAt, n)
            val shortened = Suggestion(heard.joinToString(" "), fixed.joinToString(" "))
            if (heard.size in 1..MAX_PHRASE && (isAbbreviation(shortened) || isLengthened(shortened))) {
                found += shortened
                oldAt = o + 1
                newAt = n + 1
                continue
            }
            // Only a change with kept words on both sides is a fix, not added text.
            if (!rewritten && heard.size in 1..MAX_RUN && fixed.size in 1..MAX_RUN) {
                val suggestion = Suggestion(heard.joinToString(" "), fixed.joinToString(" "))
                if (isSpelling(suggestion)) found += suggestion
            }
            oldAt = o + 1
            newAt = n + 1
        }
        return found.distinct()
    }

    // Short words that a rewrite such as "in there" to "it" would otherwise make look like an abbreviation.
    private val ordinary = (
        "a i am an and any are as at be but by can did do for get go got had has he her him his how if in is it its me my " +
            "no not of off oh on one or our out so the they this to too two up us was we who why yes you"
        ).split(" ").toSet()
    private val shortWords = "by cry dry fly fry gym hmm ply pry shy sky sly spy sty try why".split(" ").toSet()
    private val skippable = setOf("a", "an", "the", "of", "per", "to", "and", "in", "for")
    private const val VOWELS = "aeiou"

    /** True for "for your information" to "fyi" and "tomorrow" to "tmrw". */
    fun isAbbreviation(s: Suggestion): Boolean {
        val short = s.fixed.lowercase()
        if (short.length !in 2..6 || !short.all(Char::isLetterOrDigit) || !short[0].isLetter() || short in ordinary) return false
        val words = s.heard.lowercase().replace("'", "").replace("’", "").split(' ')
        if (words.any { word -> word.isEmpty() || !word.all(Char::isLetter) }) return false
        if (words.size > 1) return words.sumOf { it.length } > short.length + 1 && covers(words, short)
        // "Playing" to "play" and "asked" to "ask" are changes of wording. Letters dropped inside the word are not.
        if (words[0].startsWith(short) || short in shortWords) return false
        return short.length * 3 <= words[0].length * 2 && short.drop(1).none { it in VOWELS } && covers(words, short)
    }

    /** True for "tmrw" to "tomorrow". */
    fun isLengthened(s: Suggestion): Boolean =
        ShortForms.builtIn.any { ShortForms.undoes(s, it) } || isAbbreviation(Suggestion(s.fixed, s.heard))

    /** Every word gives its first letter, and may give more of its letters in order. */
    private fun covers(words: List<String>, short: String): Boolean {
        if (words.isEmpty()) return short.isEmpty()
        val word = words[0]
        val rest = words.drop(1)
        if (word in skippable && covers(rest, short)) return true
        if (short.isEmpty() || short[0] != word[0]) return false
        var at = 0
        for (taken in 1..short.length) {
            if (taken > 1) at = word.indexOf(short[taken - 1], at + 1)
            if (at < 0) return false
            if (covers(rest, short.drop(taken))) return true
        }
        return false
    }

    /** True for "lake view" to "Lakeview", false for a change of mind such as "red" to "blue". */
    private fun isSpelling(s: Suggestion): Boolean {
        val heard = s.heard.filter { it.isLetterOrDigit() }.lowercase()
        val fixed = s.fixed.filter { it.isLetterOrDigit() }.lowercase()
        if (fixed.length < 3 || fixed.all { it.isDigit() } || s.fixed.none { it.isLetter() }) return false
        val looksLikeName = s.fixed.any { it.isUpperCase() } || s.fixed.any { it.isDigit() || it in "_-+" }
        if (heard == fixed) return looksLikeName
        val alike = 1.0 - distance(heard, fixed).toDouble() / maxOf(heard.length, fixed.length)
        return alike >= if (looksLikeName) 0.5 else 0.7
    }

    private fun matches(a: List<String>, b: List<String>): List<Pair<Int, Int>> {
        val length = Array(a.size + 1) { IntArray(b.size + 1) }
        for (i in a.indices.reversed()) for (j in b.indices.reversed()) {
            length[i][j] = if (a[i] == b[j]) length[i + 1][j + 1] + 1 else maxOf(length[i + 1][j], length[i][j + 1])
        }
        val out = mutableListOf<Pair<Int, Int>>()
        var i = 0
        var j = 0
        while (i < a.size && j < b.size) {
            when {
                a[i] == b[j] -> { out += i to j; i++; j++ }
                length[i + 1][j] >= length[i][j + 1] -> i++
                else -> j++
            }
        }
        return out
    }

    private fun distance(a: String, b: String): Int {
        var row = IntArray(b.length + 1) { it }
        for (i in 1..a.length) {
            val next = IntArray(b.length + 1)
            next[0] = i
            for (j in 1..b.length) {
                next[j] = minOf(row[j] + 1, next[j - 1] + 1, row[j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1)
            }
            row = next
        }
        return row[b.length]
    }
}
