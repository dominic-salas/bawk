package app.bawk.voice.core.style

import app.bawk.voice.core.rules.anyCase

/** Fixes in the raw speech that only the words around them can settle. Runs before every other rule. */
internal object Hearing {
    private val splitWords = listOf(
        """\bto[ -]morrow\b""" to "tomorrow",
        """(?<!\bday )(?<!\bnight )\bto night(?=\s*(?:[.,!?]|$))""" to "tonight",
    ).map { (heard, meant) -> anyCase(heard) to meant }

    // "At 2.30" is a time. "At 2.30 volts" and "update to 1.20" are not.
    private const val DAY = """today|tomorrow|tonight|(?:mon|tues|wednes|thurs|fri|satur|sun)day"""
    private const val HOUR = """(1[0-2]|[1-9])\.([0-5][05])"""
    private val times = listOf(
        """\b(at|by|until|till|around|before|after|$DAY) $HOUR(?![.\d]*\d|\s*[%${'$'}]|[ -]?(?:v|volts?|amps?|a|g|gigs?|ghz|mm|cm|m|km|kg|lbs?|k|x|percent|per|each|apiece|dollars?|bucks|cents?|million|billion|seconds?|minutes?|hours?|days?|weeks?|months?|years?|miles?|met(?:er|re)s?|inch(?:es)?|feet|kilos?|kilomet(?:er|re)s?|pounds?|grams?|stars?|times)\b)""",
        """()\b$HOUR(?= ?[ap]\.?m\b)""",
        // The model writes "six forty five" as 645. Only quarter hours are sure to be times.
        """\b(at|by|until|till|$DAY) (1[0-2]|[1-9])(15|30|45)(?=\s*(?:[.,!?;](?!\d)|$|\s(?:$DAY|on|in the|if|but|for|then|and|or|so|because)\b))""",
        """()(?<![\d.,:])\b(1[0-2]|[1-9])([0-5]\d)(?= ?[ap]\.?m\b)""",
    ).map(::anyCase)

    // "5 miles, sorry, 5 kilometers" corrects the unit, so only the second one was meant.
    private val sameKind = listOf(
        """miles (?:per|an) hour|mph|kilomet(?:er|re)s (?:per|an) hour|km/?h|kph""",
        """miles?|kilomet(?:er|re)s?|km|met(?:er|re)s?|feet|foot|yards?|inch(?:es)?|centimet(?:er|re)s?|cm|millimet(?:er|re)s?|mm""",
        """pounds?|lbs?|kilos?|kilograms?|kg|grams?|ounces?""",
        """(?:degrees? )?(?:fahrenheit|celsius)""",
    )
    private const val COUNT =
        """\d[\d,]*(?:\.\d+)?|(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty|hundred|thousand)[ -]?\b)+"""
    private const val CUE = """(?:(?:no|wait|sorry|actually|i mean|i meant|or rather)[,.]? )"""
    private val said = sameKind.map { anyCase("""(?<![\w.])($COUNT) ?(?:$it)[,.]? $CUE+(?=\1 ?(?:$it)\b)""") }
    private val saidUnit = sameKind.map { anyCase("""(?<![\w.])((?:$COUNT) ?)(?:$it)[,.]? $CUE+(?=(?:$it)\b)""") }

    fun fix(raw: String): String {
        var text = splitWords.fold(raw) { all, (heard, meant) -> heard.replace(all, meant) }
        for (time in times) text = time.replace(text) { m ->
            val before = m.groupValues[1]
            (if (before.isEmpty()) "" else "$before ") + m.groupValues[2] + ":" + m.groupValues[3]
        }
        for (again in said) text = again.replace(text, "")
        for (unit in saidUnit) text = unit.replace(text) { it.groupValues[1].trimEnd() + " " }
        return text
    }
}
