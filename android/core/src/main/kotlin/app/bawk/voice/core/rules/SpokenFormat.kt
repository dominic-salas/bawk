package app.bawk.voice.core.rules

/** Spoken punctuation, line breaks, lists and code-style names. */
internal object SpokenFormat {
    // A spoken mark or break is just a word after one of these: "a comma", "our new line".
    private val justAWord = anyCase(
        """\b(?:an?|the|this|that|any|each|every|one|no|my|your|his|her|its|our|their|some|another|new|old""" +
            """|first|second|third|last|next|same|missing|extra|add|put|use|type|insert|remove|need|want|with""" +
            """|without|per|have|has)[ \t]+$""",
    )
    private val wordBefore = mapOf(
        "period" to "whole|entire|certain|trial|grace|time|notice|waiting|exam|billing|pay|cooling|off|probation" +
            "|test|testing|rest|recovery|lunch|holiday|class|short|long|brief|limited|extended|busy|quiet|slow" +
            "|rental|retention|transition|review|return|refund|warranty|study|free",
        "comma" to "and|or|of|oxford|serial",
        "colon" to "and|or|of",
        "question mark" to "big|huge|giant|real|major|and|or|of",
        "full stop" to "sudden|complete|and|or|of",
    ).mapValues { anyCase("""\b(?:${it.value})[ \t]+$""") }
    // "A two week period", but not "see you next week period".
    private val length = anyCase(
        """\b(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|\d+)[ -](?:second|minute|hour|day|week|month|year)[ \t]+$""",
    )
    private const val EDGE = """[ \t]*[,.]?[ \t]*"""

    private val breaks = listOf(
        anyCase("""$EDGE\b(new paragraph)\b[,.]?[ \t]*""") to "\n\n",
        anyCase("""$EDGE\b(new ?line|next line)\b(?! (?:of|managers?|items?|cook|up|character)\b)[,.]?[ \t]*""") to "\n",
    )
    // "Period" is also an everyday word, so it only counts where a sentence can end.
    private val period = Regex(
        anyCase("""[ \t]*,?[ \t]+\b(period)\b(?:[.,]|(?=\s+[A-Z])|\s*$)""").pattern,
        setOf(RegexOption.IGNORE_CASE, RegexOption.MULTILINE),
    )
    private val marks = listOf(
        "question mark" to "?",
        "exclamation (?:mark|point)" to "!",
        "semi-?colon" to ";",
        """colon(?! (?:cancer|health|cleanse|surgery|exam|polyps?|infection)\b)""" to ":",
        "comma" to ",",
        "full stop" to ".",
    ).map { (name, mark) -> anyCase("""[,.?!]?[ \t]+\b($name)\b[,.?!]*""") to mark } + (period to ".")
    private val brackets = anyCase(
        """\bopen (?:paren(?:thesis)?|bracket)\b,?\s*(.+?)[,.]?\s*\bclose (?:paren(?:thesis)?|bracket)\b""",
    )
    private val quotes =
        anyCase("""\b(?:open )?quote\b,?\s*(.+?)[,.]?\s*\b(?:close quote|unquote|end quote)\b""")

    private val stop = (
        "a an the in on at to for of with and or but is are was were be as from by that which over than instead " +
            "because so then if when it we i you they should would could can will not no " +
            "vs versus like looks works has everywhere here there please style naming convention conventions names " +
            "variables functions throughout too only now rather"
        ).words().toSet()
    private val case = anyCase("""\b(camel|pascal|snake|kebab)[ -]?case,?((?: [A-Za-z0-9]+)+)""")
    private val allCaps = anyCase("""(?<!\bin )(?<!\buse )\ball caps ([A-Za-z]+)\b""")

    private val order = "one two three four five six seven eight nine".words()
    private val places = order.joinToString("|")
    private val numbered = anyCase("""\b(?:number|item) ($places|\d+)\b[,.:]?\s*""")
    private val counted = anyCase("""(?:^|(?<=[.!?:,]\s))($places)[,.:]\s+""")
    private val bullet = anyCase("""\b(?:next bullet(?: point)?|bullet point)\b[,.:]?\s*""")
    // "The first bullet point is wrong" and "the number one reason" talk about a list, or about no list.
    private val notAMark = anyCase(
        """\b(?:an?|the|this|that|my|your|our|his|her|their|first|second|third|last|each|every|another|one""" +
            """|player|is|was|are|be|am|we're|I'm|you're|he's|she's|they're|it's)\s+$""",
    )
    private val itemEdge = anyCase("""(?:^|[,.;:!?\n]|\band)\s*$""")
    private val lastAnd = pattern("""[,;]?\s*\band$""")

    fun codeNames(said: String): String {
        val text = case.replace(said) { m ->
            val words = m.group(2)!!.words()
            val name = words.takeWhile { it.lowercase() !in stop }
            // "Use snake case everywhere" names a style, not a variable.
            if (name.size < 2) return@replace m.value
            (listOf(join(m.group(1)!!.lowercase(), name)) + words.drop(name.size)).joinToString(" ")
        }
        return allCaps.replace(text) { if (it.group(1)!!.lowercase() in stop) it.value else it.group(1)!!.uppercase() }
    }

    // "Max retry count" can also come out of the word list as "maxRetryCount".
    private val code = pattern("""[a-z][a-z0-9]*[A-Z]\w*|\w*[^\W_]_\w+""")
    private val oneName = pattern("""(\w+(?:-\w+)*)\.?""")

    /** The code name when nothing else was said, or null. An editor needs it without a full stop. */
    fun onlyCode(said: String, text: String): String? {
        val name = oneName.matchEntire(text.trim())?.group(1) ?: return null
        return name.takeIf { case.find(said)?.start == 0 || code.matches(name) }
    }

    private fun join(style: String, words: List<String>): String {
        val lower = words.map { it.lowercase() }
        fun capital(word: String) = word.replaceFirstChar { it.uppercaseChar() }
        return when (style) {
            "camel" -> lower.first() + lower.drop(1).joinToString("", transform = ::capital)
            "pascal" -> lower.joinToString("", transform = ::capital)
            "snake" -> lower.joinToString("_")
            else -> lower.joinToString("-")
        }
    }

    fun lists(text: String): String =
        splitItems(text, numbered, true) ?: splitItems(text, counted, true) ?: splitItems(text, bullet, false) ?: text

    private fun splitItems(text: String, mark: Regex, isNumbered: Boolean): String? {
        val marks = mark.findAll(text).toList()
        if (marks.size < 2 || marks.any { notAMark.containsMatchIn(text.take(it.start)) }) return null
        if (isNumbered && marks.size == 2 && !itemEdge.containsMatchIn(text.take(marks[1].start))) return null
        if (isNumbered && marks.withIndex().any { (i, m) -> place(m.group(1)!!) != i + 1 }) return null
        val intro = text.substring(0, marks.first().range.first).trim().trimEnd(',', '.', ';', ':')
        val ends = marks.drop(1).map { it.range.first } + text.length
        val items = marks.zip(ends) { m, end -> text.substring(m.range.last + 1, end).trim() }
        if (items.any { it.isEmpty() }) return null
        val lines = items.mapIndexed { i, item ->
            var line = lastAnd.replace(item, "").trimEnd(' ', ',', ';')
            if (line.count { it == '.' } == 1) line = line.removeSuffix(".")
            (if (isNumbered) "${i + 1}. " else "- ") + line.replaceFirstChar { it.uppercase() }
        }
        return (if (intro.isEmpty()) "" else "$intro:\n") + lines.joinToString("\n")
    }

    private fun place(word: String): Int = word.toIntOrNull() ?: (order.indexOf(word.lowercase()) + 1)

    fun punctuation(said: String): String {
        var text = brackets.replace(said) { "(${it.group(1)})" }
        text = quotes.replace(text) { "\"${it.group(1)}\"" }
        for ((spoken, mark) in marks) {
            val now = text
            text = spoken.replace(now) { if (isWord(it, now)) it.value else mark }
        }
        // The full stop heard before a line break stays, and a comma goes.
        for ((spoken, lines) in breaks) {
            val now = text
            text = spoken.replace(now) { m ->
                if (isWord(m, now)) m.value else (if (m.value.trimStart().startsWith(".")) "." else "") + lines
            }
        }
        return text
    }

    private fun isWord(m: MatchResult, text: String): Boolean {
        val spoken = m.groups[1]!!
        val before = text.take(spoken.range.first)
        val name = spoken.value.lowercase()
        return justAWord.containsMatchIn(before) || (name == "period" && length.containsMatchIn(before)) ||
            wordBefore[name]?.containsMatchIn(before) == true
    }
}
