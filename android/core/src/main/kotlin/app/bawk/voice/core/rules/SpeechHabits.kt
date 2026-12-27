package app.bawk.voice.core.rules

/** Removes fillers, stutters and doubled words, and applies clear spoken corrections. */
internal object SpeechHabits {
    // "ER", "UM" and "HMM" in capitals are names, "err" is a verb, and "uh oh" and "uh huh" are answers.
    private val fillers = anyCase("""(?<![\w'-])(?:u+h+m*|u+m+|e+rm*|h+m+|ah+m)(?![\w'-])(?!,?\s+(?:oh|huh)\b)""")
    // "mm" is also millimetres, and "mm hmm" means yes, so it is a filler only when it opens a sentence.
    private val openingMm = anyCase("""(^|[.!?]\s+)mm+(?![\w'-])(?!,?\s+h?m+\b)""")
    private val yes = anyCase("""\bmm+,?\s+$""")
    // "you know" and "like" are fillers only when the pauses around them were heard.
    private val pausedFillers = anyCase(""",\s*(?:you know|like),\s*""")
    // "W-w-what", or "wh- what" with a pause. A single "re-read" or "D-day" is a word of its own.
    private val stutter = anyCase(
        """\b([A-Za-z]{1,3})-(?:(?:\s*,?\s*\1-)+\s*,?\s*|\s*,?\s+)(?=\1[A-Za-z])|\b(I)-\s+(?=I\b)""",
    )
    private val shortStutter = anyCase(
        """\b([A-Za-z]{1,2})-(?=\1)(?=(?:the|they|this|that|then|there|we|what|when|where|with|was|but|it|is|and""" +
            """|you|he|she|my|for|to)\b)(?!\1\b)""",
    )

    // Doubling these is never meant, unlike "very very" or "no no". None can end a clause, so a comma changes nothing.
    private val doubled =
        doubles("i i'm i'll i've we we're he she they the a an and but or if my your our their", """,?\s+""")
    // These can end one clause and start the next: "if it works for you you can keep it".
    private val doubledUnsure = doubles(
        "you it it's of to in on at for with from is are was were be this what when where can could should would", """\s+""",
    )

    private fun doubles(words: String, gap: String): Regex {
        val longestFirst = words.words().sortedByDescending { it.length }.joinToString("|")
        return anyCase("""\b($longestFirst)(?:$gap\1\b)+(?!['-])""")
    }

    private val doubledPhrase = anyCase("""\b(\w[\w']*(?:\s+\w[\w']*){1,3}),?\s+\1\b(?!['-])""")
    // After one of these a clause may end on a word that the next clause starts with.
    private val opensClause = anyCase(
        """\b(?:if|when|whenever|once|unless|as|because|since|while|before|after|until|though|although|what""" +
            """|whatever|how|however|who|whoever|where|wherever|which|the more|the less)\b[^.!?\n]*$""",
    )
    // "Log on on Monday", "bring it in in the morning", "get it looked at at the garage", "thank you you too".
    private val takesWord = anyCase(
        """\b(?:it|them|that|this|you|me|him|her|us|is|are|be|lights?|log|logged|sign|signed|come|came|pop|popped""" +
            """|turn|turned|go|going|check|checked|stay|move|moved|carry|hold|put|pull|pulling|drive|start|started""" +
            """|look|looked|looking|thank)\s+$""",
    )
    private val particles = setOf("on", "in", "at", "you")
    private val meantTwice = anyCase("""^(?:(?:and|or|by|after|to|for) \w+|\w+ (?:and|or)|to have|had to|have to)$""")

    private val scratch = anyCase(
        """([\s,.;:!?-]*)\b(scratch|strike) that\b(?: last (?:part|bit|sentence))?""" +
            """([,.!]+\s*|\s*$|\s+(?=(?:I|I'm|I'll|we|we'll|let's|actually|make it|say)\b))""",
    )
    // "Don't scratch that." is about scratching, not an instruction.
    private val partOfSentence = anyCase(
        """\b(?:to|not|\w+n't|will|\w+'ll|can|could|should|would|may|might|must|I|you|we|they|he|she|it|who|and""" +
            """|please|never|always|just|cats?|dogs?)[\s,]*$""",
    )
    private val pause = pattern("""[,.;:!?\n-]""")
    private val sentenceStart = pattern("""[.!?]\s+|\n+""")

    // "Actually" and "no wait" are clear. "Sorry", "no" and "wait" need the pauses that set them apart,
    // since "press 1, wait 2 seconds" is no correction.
    private const val CORRECTION =
        """(?:,?\s*(?:no,?\s+)?(?:actually|wait,?\s+no|no,?\s+wait|I mean|or rather|make (?:that|it))""" +
            """|,\s*(?:sorry|no)|,\s*wait(?=,)),?\s+(?:make (?:that|it)\s+)?"""
    // "I have two, actually one is broken" and "Monday, actually Tuesday is better" start a new thought.
    private val newThought = anyCase(
        """^(?:\s+(?:of|is|are|was|were|has|have|had|will|would|can|could|might|works?|sounds|looks|seems)\b|')""",
    )
    // "The first one, actually one of the best": here "one" is not a number.
    private val counts = anyCase(
        """\b(?:at|by|until|till|around|about|before|after|for|is|are|was|have|has|had|got|get|need|want|number""" +
            """|press|page|step|only|to|from|buy|bring|order|take)\s+$""",
    )
    private val monthsOrWords = setOf("may", "march", "august")
    private val small = (
        "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen " +
            "eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety"
        ).words()
    private val number = small.joinToString("|").let { """(?:\d[\d:,.]*\d|\d|$it)(?:[ -](?:$it))?""" }
    private const val HALF_DAY = """(?:\s*[ap]\.?\s?m\b\.?)?"""
    private const val DAY = "(?:mon|tues|wednes|thurs|fri|satur|sun)day|today|tomorrow|tonight"
    private const val MONTH =
        "january|february|march|april|may|june|july|august|september|october|november|december"
    private val sameKind = listOf(number to HALF_DAY, DAY to "", MONTH to "").map { (kind, extra) ->
        anyCase("""\b((?:$kind)$extra)$CORRECTION((?:at|on|in|by|for)\s+)?((?:$kind)$extra)(?!\w)""")
    }
    private val linkBefore = anyCase("""\b(?:at|on|in|by|for)\s+$""")

    private val spaces = pattern("""[ \t]{2,}""")
    private val spaceBeforeMark = pattern("""[ \t]+([,.;:!?]+)(?=\s|$)""")
    private val commas = pattern(""",(?:\s*,)+""")
    private val commaBeforeMark = pattern(""",\s*([.!?;:])(?=\s|$)""")
    private val markThenComma = pattern("""([.!?])(?:,|\s+[,.])(?=\s|$)""")
    private val markAtStart = pattern("""(^|[.!?]\s|\n)[ \t]*[,.;:]+(?:[ \t]+|$)""")
    private val dotsAtStart = pattern("""^\.{2,}""")
    private val abbreviation = anyCase("""\b(?:[a-z]\.[a-z]|etc|vs|approx|dr|mr|mrs|ms|st)\.\s+$|\.\.\.?\s+$""")
    private val lowerStart = pattern("""(^|[.!?]\s+|\n\s*(?:[-•]\s|\d+\.\s)?)([a-z])(?![a-z]*[A-Z_])""")

    // "A episode" and "a hour", but not "a user", "a one-off", "a European" or "plan a allows".
    private val aBeforeVowel = pattern(
        """(?<![\w'.-])(?:a|(?<![^.!?\n] )A)""" +
            // The letter: "press a again", "a over b".
            """(?! (?:again|also|although|across|about|above|after|against|along|around|into|instead|over|onto""" +
            """|every(?:one|body|thing|where| \w+)?|each|either|always|only|already|until|under|unless|upon|up""" +
            """|equals|equal (?:to|\w))\b)""" +
            """(?= (?:hour|honest|heir|(?!another)[ai][a-z]{3}|e(?!u|we)[a-z]{3}|o(?!ne|nce|ui)[a-z]{3}""" +
            """|un(?!i|anim|ary)|up|ugly|ultra|umbrella|urgent|urban|utter)[a-z]*(?<!s)(?![\w']|\.\w))""",
    )

    private val steps = listOf(
        ::removeFillers, ::applyScratchThat, Restarts::drop, Unfinished::drop, ::removeRepeats, ::fixArticles,
        ::applySameKindCorrections, ::tidy, ::capitalizeSentences,
    )

    fun clean(said: String): String = steps.fold(said) { text, step -> safely(text, step) }

    fun capitalizeSentences(text: String): String =
        lowerStart.replace(text) { m ->
            if (abbreviation.containsMatchIn(text.take(m.groups[2]!!.range.first))) m.value
            else m.group(1) + m.group(2)!!.uppercase()
        }

    private fun fixArticles(text: String) = aBeforeVowel.replace(text) { m ->
        if (Unfinished.namedA.containsMatchIn(text.take(m.start))) m.value else m.value + "n"
    }

    private fun tidy(said: String): String {
        var text = spaces.replace(said, " ")
        text = spaceBeforeMark.replace(text, "$1")
        text = commas.replace(text, ",")
        text = commaBeforeMark.replace(text, "$1")
        text = markThenComma.replace(text, "$1")
        text = markAtStart.replace(text, "$1")
        text = dotsAtStart.replace(text, "")
        return text.trim(' ', '\t')
    }

    private fun removeFillers(said: String): String {
        val paused = pausedFillers.replace(said, " ")
        var text = fillers.replace(paused) { m ->
            val isName = m.value.length > 1 && m.value.all(Char::isUpperCase)
            if (isName || yes.containsMatchIn(paused.take(m.start))) m.value else ""
        }
        text = openingMm.replace(text, "$1")
        text = stutter.replace(text, "")
        return tidy(shortStutter.replace(text, ""))
    }

    private fun removeRepeats(said: String): String {
        val once = doubled.replace(said) { if (it.value == "A A") it.value else it.group(1)!! }
        val sure = doubledUnsure.replace(once) { m ->
            val before = once.take(m.start)
            val word = m.group(1)!!
            val meant = opensClause.containsMatchIn(before) || (word.lowercase() in particles && takesWord.containsMatchIn(before))
            if (meant) m.value else word
        }
        return doubledPhrase.replace(sure) { if (isMeantTwice(it, sure.take(it.start))) it.value else it.group(1)!! }
    }

    /** Repeated numbers are often real ("five five five one"), and so are "New York, New York" and "half and half and half". */
    private fun isMeantTwice(m: MatchResult, before: String): Boolean {
        val phrase = m.group(1)!!
        val words = phrase.split(blank).map { it.lowercase() }
        return meantTwice.containsMatchIn(phrase) || (isTitle(phrase) && ',' in m.value) ||
            words.any { it in small || it.all(Char::isDigit) } || words.toSet().size == 1 || opensClause.containsMatchIn(before)
    }

    private val blank = pattern("""\s+""")

    /** True when every run of letters starts with its only capital. */
    private fun isTitle(phrase: String): Boolean {
        var inWord = false
        for (c in phrase) {
            if ((c.isUpperCase() && inWord) || (c.isLowerCase() && !inWord)) return false
            inWord = c.isUpperCase() || c.isLowerCase()
        }
        return phrase.any(Char::isUpperCase)
    }

    /** Drops the sentence before "scratch that". */
    private fun applyScratchThat(said: String): String {
        var text = said
        var at = 0
        while (true) {
            val match = scratch.find(text, at) ?: return text
            if (!isScratch(match, text.take(match.start))) {
                at = match.groups[2]!!.range.last + 1
                continue
            }
            val before = text.take(match.start)
            val keep = sentenceStart.findAll(before).lastOrNull()?.end ?: 0
            text = before.take(keep) + text.drop(match.end)
            at = keep
        }
    }

    /** True for the instruction, false for "the cat will scratch that" or with nothing to remove. */
    private fun isScratch(m: MatchResult, before: String): Boolean {
        val paused = pause.containsMatchIn(m.group(1)!!)
        if (before.isBlank() || (!paused && partOfSentence.containsMatchIn(before))) return false
        val saidAlone = paused || m.group(2).equals("scratch", ignoreCase = true)
        return saidAlone && !please.containsMatchIn(before)
    }

    private val please = anyCase("""\bplease$""")

    /** "At 2, actually 3" becomes "at 3". Only a number, day or month can replace its own kind. */
    private fun applySameKindCorrections(said: String): String {
        var text = said
        for (kind in sameKind) {
            while (true) {
                val now = text
                val changed = kind.replace(now) { corrected(it, now) }
                if (changed == now) break
                text = changed
            }
        }
        return text
    }

    /** Keeps "on" in "tomorrow, actually on Monday" unless the first version had its own link word. */
    private fun corrected(m: MatchResult, text: String): String {
        val before = text.take(m.start)
        val new = m.group(3)!!
        val isOrdinary = newThought.containsMatchIn(text.drop(m.end)) ||
            (m.group(1).equals("one", ignoreCase = true) && !counts.containsMatchIn(before)) ||
            (new.lowercase() in monthsOrWords && !new.first().isUpperCase())
        if (isOrdinary) return m.value
        val kept = (if (linkBefore.containsMatchIn(before)) "" else m.group(2).orEmpty()) + new
        return if (m.value.first().isUpperCase()) kept.replaceFirstChar { it.uppercaseChar() } else kept
    }
}
