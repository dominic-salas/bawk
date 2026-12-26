package app.bawk.voice.core.style

import app.bawk.voice.core.ChatHabits
import app.bawk.voice.core.rules.anyCase
import app.bawk.voice.core.rules.group
import app.bawk.voice.core.rules.pattern

/** The Texting style: short forms, digits and small letters. The short forms are in [ShortForms]. */
internal object Texting {
    // The speech model writes these in capitals.
    private val shouted = pattern("""\b(?:LOL|LMAO|OMG|WTF|BTW|IDK|TBH|NGL|IMO|IMHO|FR|RN|BRB|GG|SMH|OK|ASAP|IRL|FYI|JK|NVM|LMK|IDC|OMW|AFK|TLDR|TTYL|TTYS|WDYM|NP)\b""")
    private val clock = anyCase("""\b(\d{1,2}(?::\d\d)?) ([ap])\.?m\b""")
    // "One" stays a word, and so does "one or two".
    private val digits = listOf("two", "three", "four", "five", "six", "seven", "eight", "nine").withIndex().associate { (i, w) -> w to "${i + 2}" }
    private val smallNumber = anyCase("""(?<![\w-])(?<!\bone or )(?<!\bthe )(?:${digits.keys.joinToString("|")})(?![\w-])""")

    fun shorten(text: String, habits: ChatHabits): String {
        var out = ShortForms.apply(text, habits)
        out = smallNumber.replace(out) { digits.getValue(it.value.lowercase()) }
        out = clock.replace(out) { it.group(1) + it.group(2)!!.lowercase() + "m" }
        out = ShortForms.units(out, habits)
        val own = habits.shorts.map { it.write }.toSet()
        return shouted.replace(out) { if (it.value in own) it.value else it.value.lowercase() }
    }
}
