package app.bawk.voice.core.rules

/** Writes spoken numbers, times, money and percentages with digits. */
internal object Numbers {
    private val units = (
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " +
            "seventeen eighteen nineteen"
        ).words().withIndex().associate { (i, w) -> w to i }
    private val tens = "twenty thirty forty fifty sixty seventy eighty ninety".words()
        .withIndex().associate { (i, w) -> w to (i + 2) * 10 }
    private val scales = mapOf("thousand" to 1_000L, "million" to 1_000_000L, "billion" to 1_000_000_000L)
    private val ordinals = (
        "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth " +
            "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth"
        ).words().withIndex().associate { (i, w) -> w to i + 1 } + ("thirtieth" to 30)

    private fun either(words: Collection<String>) = words.sortedByDescending { it.length }.joinToString("|")

    private val word = either(units.keys + tens.keys + scales.keys + "hundred")
    private val small = units.filterValues { it < 10 }.keys.joinToString("|")
    private val ordinal = either(ordinals.keys)
    private const val DIGITS = """\d[\d,]*(?:\.\d+)?"""
    private const val MONTHS =
        "January|February|March|April|May|June|July|August|September|October|November|December"

    private val span = anyCase("""(?<!\d-)\b(?:$word)\b(?:(?:[ -]| and )(?:$word)\b)*""")
    private val spaceOrDash = pattern("[ -]")
    private val scaledAnd = pattern("(?:hundred|thousand|million) and ")
    private val and = anyCase(" and ")
    // In "twenty fifteen minute sessions" the pair is two numbers, not the year 2015.
    private const val COUNTED_NOUN =
        """(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?|dollars?|cents?|bucks|percent|per cent|people|men""" +
            """|women|children|feet|foot|inch|inches|miles?|pounds?|grams?|kilos?|watts?|volts?|amps?|mm|cm|km|kg|lbs?|k|%)"""
    private val beforeCounted = anyCase("""^[ -]$COUNTED_NOUN\b""")
    // "Bugs one two three" and "one two three or four" list numbers, they don't spell out 123.
    private val listed = anyCase(
        """\b(?:step|part|chapter|form|(?!this|yes|tests|says|always)\w{2,}[^\Wsui]s)(?: are| were)?[,:]?\s+$""",
    )
    private val goesOn = anyCase(
        """^(?:,?\s+(?:$word|\d+)\b|\s*%|,?\s+go(?=\s*(?:[.!]|$))""" +
            """|\s+(?:$COUNTED_NOUN|times|of|guys|kids|things)\b)""",
    )
    private val oneMore = anyCase("""^,?\s+(?:and|or|to|through) ($word|\d+)\b""")
    private val inBigger = anyCase("""\b(?:$word)(?: and)?[ -]$""")
    private val scaleNext = anyCase("""^[ -](?:hundred|thousand|million|billion)\b""")
    // With commas or full stops it is one number only in a test, in a code, or as a whole sentence.
    private val codeBefore = anyCase(
        """\b(?:test(?:s|ing)?|check|mic|pin|code|passcode|password|combination|extension)(?: is| was)?[,:]?\s+$""",
    )
    private val begins = pattern("""(?:^|[.!?\n])\s*$""")
    private val ends = anyCase("""^\s*(?:$|[.!?\n]|,? test)""")
    private val counted = countedWith(",? ")
    private val countedSlowly = countedWith("""\. """)
    private val betweenCounted = pattern("[,.]? ")
    private val anyWord = pattern("""\w+""")
    private val lastCounted =
        anyCase("""\b(\d(?:,? \d){2,},? (?:and|or)) (four|five|six|seven|eight|nine)\b""")
    private val dashAndLetter = anyCase("^-[a-z]")

    private fun countedWith(gap: String) = anyCase(
        """(?<![\w${'$'}.:-])(?<!\d )(?<!\d, )(?:$small|\d)\b(?:$gap(?:$small|\d)\b){2,}+(?!-|[.:,/]\d)""",
    )

    private val beforeTime = anyCase("""\b(?:at|by|until|till|around|before|after|from|to)\s+$""")
    private val halfDayNext = anyCase("""^\s*[ap]\.?\s?m\b""")
    private val afterAt = anyCase("""\bat $""")
    private val decimal =
        anyCase("""\b((?:$word)(?:[ -](?:$word))*|$DIGITS) point ((?:(?:$small|\d+)\b ?)+)""")
    private val leadingA = anyCase("""(?<!\bhalf )\ba (hundred|thousand)\b(?=(?: and)? (?:$word)\b)""")
    private val digitScale = anyCase("""(\d) (million|billion)\b""")

    private val amount = "($DIGITS|$small)"
    private val percent = anyCase("""\b$amount per ?cent\b""")
    private val dollarsAndCents = anyCase("""(?<![${'$'}\w.,-])$amount dollars? and (\d{1,2}|$small) cents?\b""")
    // "Two or three dollars" would read "two or $3", and "two dollar bills" are not worth $2.
    private const val ALONE = """(?<![${'$'}\w.,-])(?<! or )(?<! to )(?<! and )"""
    private val bigDollars = anyCase("""$ALONE$amount (million|billion) dollars?\b""")
    private val dollars = anyCase("""$ALONE$amount (?:dollars?|bucks)\b(?! (?:bills?|signs?|stores?|menus?)\b)""")

    private val clock =
        anyCase("""(?<![${'$'}.:\d])\b(\d{1,2}|$small)(?:(?::| | oh )(\d{1,2}))? ?([ap])\.?\s?m\b\.?(?! I\b)""")
    private val sentenceEnds = pattern("""^(?:\s*$|\s+[A-Z]|[A-Za-z])""")
    private val oClock = anyCase("""\b(\d{1,2}|$small) o'?clock\b""")
    private val hourAndMinute = anyCase(
        """\b(at|by|until|till|around|before|after|from|to) ([1-9]|1[0-2]|$small) ([1-5]\d)\b""" +
            """(?![.,:]?\d| ?[%\d]|[ -]$COUNTED_NOUN\b)""",
    )
    // A bare hour after "at": "coffee at three". Not "at one of", "at two different".
    private val bareHour = anyCase(
        """(?<!\blook )(?<!\blooking )(?<!\blooked )\bat ($small)""" +
            """(?=\s*(?:[.,!?;]|$|\s(?:today|tomorrow|tonight|on|in the|if|but|for|then)\b))""",
    )

    private val tensOrdinal = anyCase(
        """(?<!hundred )(?<!hundred and )(?<!thousand )\b(${tens.keys.joinToString("|")})[ -]""" +
            """(${ordinals.filterValues { it < 10 }.keys.joinToString("|")})\b(?! \w{3,}s\b)""",
    )
    private val endsDate =
        anyCase("""^(?:\s*(?:[.,!?;]|$)|\s+(?:of|at|and|or|to|through|until|if|for|is|was|works)\b)""")
    private val startsDate = anyCase("""\b(?:the|$MONTHS) $""")
    private val monthOrdinal = pattern("""\b($MONTHS) ($ordinal)\b""")
    // "March two" is a date, "May one of us go" is not.
    private val monthDay = pattern("""\b($MONTHS) ($small)(?=\s*(?:[.,!?;]|$))""")
    private val monthSuffix = pattern("""\b($MONTHS) (\d{1,2})(?:st|nd|rd|th)\b""")
    private val monthYear = pattern("""\b($MONTHS) (\d{1,2}) ((?:19|20)\d\d)\b""")

    fun toDigits(said: String): String {
        val dated = spokenOrdinals(said)
        var text = counted.replace(dated) { counted(it, dated) }
        text = text.let { said -> countedSlowly.replace(said) { counted(it, said) } }
        text = text.let { said -> decimal.replace(said) { decimal(it, said) } }
        text = leadingA.replace(text) { "one ${it.group(1)}" }
        // The scale word is tied to its digits so it is not read as a number of its own.
        text = digitScale.replace(text) { "${it.group(1)}\u00a0${it.group(2)}" }
        text = write(text).replace('\u00a0', ' ')

        text = lastCounted.replace(text) { "${it.group(1)} ${it.digit(2)}" }
        text = percent.replace(text) { "${it.digit(1)}%" }
        text = dollarsAndCents.replace(text) { "$" + it.digit(1) + "." + it.digit(2).padStart(2, '0') }
        text = bigDollars.replace(text) { "$" + it.digit(1) + " " + it.group(2) }
        text = dollars.replace(text) { "$" + it.digit(1) }
        return dates(times(text))
    }

    private fun times(said: String): String {
        var text = clock.replace(said) { m ->
            val hour = m.digit(1)
            val minute = m.group(2)
            if (hour.toInt() !in 1..12 || (minute != null && minute.toInt() > 59)) return@replace m.value
            val endsSentence = m.value.endsWith(".") && sentenceEnds.containsMatchIn(said.drop(m.end))
            val spoken = minute?.let { "$hour:${it.padStart(2, '0')}" } ?: hour
            "$spoken ${m.group(3)!!.uppercase()}M" + if (endsSentence) "." else ""
        }
        text = oClock.replace(text) { "${it.digit(1)} o'clock" }
        text = hourAndMinute.replace(text) { "${it.group(1)} ${it.digit(2)}:${it.group(3)}" }
        return bareHour.replace(text) { "at ${it.digit(1)}" }
    }

    private fun dates(said: String): String {
        var text = monthOrdinal.replace(said) { "${it.group(1)} ${ordinals.getValue(it.group(2)!!)}" }
        text = monthDay.replace(text) { "${it.group(1)} ${it.digit(2)}" }
        text = monthSuffix.replace(text) { "${it.group(1)} ${it.group(2)}" }
        return monthYear.replace(text) { "${it.group(1)} ${it.group(2)}, ${it.group(3)}" }
    }

    /** "The twenty third" becomes "the 23rd", while "a thirty second timer" is a length of time. */
    private fun spokenOrdinals(text: String): String = tensOrdinal.replace(text) { m ->
        val unit = m.group(2)!!.lowercase()
        val isDate = startsDate.containsMatchIn(text.take(m.start)) && endsDate.containsMatchIn(text.drop(m.end))
        if (unit == "second" && !isDate) return@replace m.value
        val value = tens.getValue(m.group(1)!!.lowercase()) + ordinals.getValue(unit)
        value.toString() + suffix(value)
    }

    private fun suffix(value: Int): String =
        if (value % 100 in 10..20) "th" else when (value % 10) { 1 -> "st"; 2 -> "nd"; 3 -> "rd"; else -> "th" }

    private fun smallDigit(text: String): String = units[text.lowercase()]?.toString() ?: text

    private fun MatchResult.digit(index: Int): String = smallDigit(group(index).orEmpty())

    private fun decimal(m: MatchResult, text: String): String {
        // "At one point five people left."
        if (m.group(1).equals("one", ignoreCase = true) && afterAt.containsMatchIn(text.take(m.start))) return m.value
        val whole = smallDigit(write(m.group(1)!!))
        val after = m.group(2)!!
        return "$whole.${after.words().joinToString("", transform = ::smallDigit)}" + if (after.endsWith(" ")) " " else ""
    }

    private fun belowHundred(words: List<String>): Int? = when (words.size) {
        1 -> units[words[0]] ?: tens[words[0]]
        2 -> tens[words[0]]?.let { ten -> units[words[1]]?.takeIf { it in 1..9 }?.plus(ten) }
        else -> null
    }

    private fun belowThousand(words: List<String>): Int? {
        val at = words.indexOf("hundred")
        if (at < 0) return belowHundred(words)
        val head = belowHundred(words.take(at))?.takeIf { it > 0 } ?: return null
        val tail = words.drop(at + 1)
        val low = if (tail.isEmpty()) 0 else belowHundred(tail) ?: return null
        return head * 100 + low
    }

    /** Value of a normally spoken number, or null when the words don't form one. */
    private fun cardinal(words: List<String>): Long? {
        var total = 0L
        var rest = words
        var lastScale = Long.MAX_VALUE
        while (rest.isNotEmpty()) {
            val at = rest.indexOfFirst { it in scales }
            val group = if (at < 0) rest else rest.take(at)
            val scale = if (at < 0) 1L else scales.getValue(rest[at])
            if (scale >= lastScale) return null
            total += (belowThousand(group) ?: return null) * scale
            lastScale = scale
            rest = if (at < 0) emptyList() else rest.drop(at + 1)
        }
        return total
    }

    private fun year(words: List<String>): Int? {
        for (split in 1..2) {
            val head = belowHundred(words.take(split))
            val tail = belowHundred(words.drop(split))
            if (head in 18..21 && tail != null && tail >= 10) return head!! * 100 + tail
        }
        return null
    }

    private fun write(text: String): String = span.replace(text) { write(it, text) }

    private fun write(m: MatchResult, text: String): String {
        val original = m.value
        val after = text.drop(m.end)
        val lower = original.lowercase()
        val joined = " and " in lower
        val words = lower.split(spaceOrDash).filter { it != "and" }
        val digits = words.mapNotNull { w -> units[w]?.takeIf { it < 10 } }
        if (words.size >= 3 && digits.size == words.size && !joined) {
            // "One two three four-wheel drive" stays.
            return if (dashAndLetter.containsMatchIn(after)) original else phone(digits.joinToString(""))
        }
        if (joined && !scaledAnd.containsMatchIn(lower)) {
            // "five and six" is two numbers, not one.
            return original.split(and).joinToString(" and ", transform = ::write)
        }
        cardinal(words)?.let { return if (it < 10 && words.size == 1) original else group(it) }
        if (joined) return original
        year(words)?.let { if (!beforeCounted.containsMatchIn(after)) return it.toString() }
        // A pair such as "two thirty" is a time only where a time fits. "Fifty fifty" stays as it is.
        val isTime = beforeTime.containsMatchIn(text.take(m.start)) || halfDayNext.containsMatchIn(after)
        if (words.size <= 3 && !(isTime && (belowHundred(words.drop(1)) ?: 0) >= 10)) return original
        return separate(words) ?: original
    }

    /** "Testing one two three" is 123, also with the commas that the speech model adds as it likes. In a list the digits stay apart. */
    private fun counted(m: MatchResult, text: String): String {
        val before = text.substring(maxOf(0, m.start - 40), m.start)
        val after = text.drop(m.end)
        val values = m.value.split(betweenCounted).map { smallDigit(it).toLong() }
        val countsUp = values.indices.all { values[it] == values[0] + it }
        if (!countsUp || inBigger.containsMatchIn(before) || scaleNext.containsMatchIn(after)) return m.value
        val more = oneMore.find(after)?.group(1)?.lowercase()
        val next = more?.let { it.toLongOrNull() ?: cardinal(listOf(it)) } ?: 0
        val inList = listed.containsMatchIn(before) || goesOn.containsMatchIn(after) || next > values.last()
        val whole = codeBefore.containsMatchIn(before) || (begins.containsMatchIn(before) && ends.containsMatchIn(after))
        return when {
            '.' in m.value && (inList || !whole) -> m.value
            inList || (',' in m.value && !whole) -> anyWord.replace(m.value) { smallDigit(it.value) }
            values[0] == 1L -> values.joinToString("")
            else -> m.value
        }
    }

    /** A run of separate numbers, such as "two thirty": keeps each one apart. */
    private fun separate(words: List<String>): String? {
        val out = mutableListOf<Long>()
        var i = 0
        while (i < words.size) {
            val size = (words.size - i downTo 1).firstOrNull { cardinal(words.subList(i, i + it)) != null } ?: return null
            out += cardinal(words.subList(i, i + size))!!
            i += size
        }
        return out.joinToString(" ")
    }

    private fun phone(digits: String): String =
        if (digits.length == 10) "${digits.take(3)}-${digits.substring(3, 6)}-${digits.drop(6)}" else digits

    private fun group(value: Long): String {
        for (name in listOf("billion", "million")) {
            val tenth = scales.getValue(name) / 10
            if (value >= tenth * 10 && value % tenth == 0L) {
                val tenths = value / tenth
                return "${tenths / 10}${if (tenths % 10 == 0L) "" else ".${tenths % 10}"} $name"
            }
        }
        return if (value < 10_000) value.toString() else value.toString().reversed().chunked(3).joinToString(",").reversed()
    }
}
