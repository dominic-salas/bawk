package app.bawk.voice.core.rules

/**
 * Drops a beginning that was given up in the middle: "people don't really they're not that good".
 *
 * Unlike [Restarts] this needs no pause between the two tries, because no sentence goes on that way.
 * Both tries have to deny something, or both have to end in the same words, so that dropping the
 * first one loses nothing. Anything less certain stays as it was said.
 */
internal object Unfinished {
    private val many = "are were do have".words().toSet()
    private val single = "is was does has".words().toSet()
    private val kinds = listOf(
        "is are was were".words(), "do does did".words(), "have has had".words(), "ca can could".words(),
        "wo will would".words(),
    )
    private const val CAN = 3
    private val denies = (many + single + "did had could would should".words()).joinToString("|")
        .let { "(?:(?:$it)(?:n't| not)|(?:ca|wo)n't|cannot|will not)" }
    private const val NOT_YET =
        "(?:really|even|just|actually|quite|exactly|necessarily|always|ever|fully)"
    private const val OFTEN =
        "(?:usually|still|just|also|often|generally|normally|typically|probably|honestly|actually|really)"
    private const val WHO = "(?:I|you|he|she|it|we|they)"
    private const val SHORT = "(?:I'm|(?:you|we|they)'re|(?:he|she|it|that|this)'s)"

    private const val START = 1
    private const val NOUN = 2
    private const val HOW_OFTEN = 3
    private const val ONE = 4
    private const val YET = 5
    private const val MARK = 6
    private const val AGAIN = 7
    private const val SAME = 8
    private const val BE = 9
    private const val TWO = 10
    private val deniedTwice = anyCase(
        """\b(?:($SHORT) not|([\w']+)( $OFTEN)? ($denies))( $NOT_YET)?(,|\.{3}|) """ +
            """(($WHO)(?:('m|'re|'s) not| ($denies)))(?= [\w'])(?! (?:and|or|but|be)\b)""",
    )

    // "If they don't really, they're not ..." and "the ones that don't": the first part has a job.
    private val hasAJob = anyCase(
        """\b(?:if|when|whenever|once|until|unless|whether|as|though|although|who|which|that|what|whatever""" +
            """|why|how|where|said|says)\b[^,.!?\n]*$""",
    )

    // "My brother cooks but I don't really, I'm not good at it" is a contrast, not a slip.
    private val contrast = anyCase("""\w[^.!?\n]*\bbut\b[^,.!?\n]*$""")

    // The same pronoun twice is a slip only where a sentence can begin: not in "have you tried it I
    // haven't really I'm not a fan".
    private val begins = anyCase(
        """(?:^|[.!?\n] ?|\b(?:and|but|so|because|like|think|guess|honestly|basically|well|oh),? )$""",
    )
    private val alone = anyCase(
        """(?:^|[.!?\n]) ?(?:(?:well|oh|honestly|actually|basically|like|and|but),? ){0,2}$""",
    )
    private val personal = "i you he she we they".words().toSet()
    private val noNoun = (
        "i you he she it we they me him her us them this that there here who which what whose why how when where " +
            "if and or but so because then than as like just also not to of in on at for with from by about now " +
            "maybe well oh yes no else"
        ).words().toSet()
    private val plural =
        "people men women children kids folks police most some many others both those these".words().toSet()
    private val pluralEnd = pattern("[^sui]s$")
    private val person = anyCase(
        "^(?:mom|mum|dad|mother|father|brother|sister|son|daughter|cousin|uncle|aunt|friend|wife|husband" +
            "|girlfriend|boyfriend|partner|boss|teacher|doctor|guy|girl|boy|man|woman|person|kid|dude|driver" +
            "|(?:some|any|every|no)(?:body|one))$",
    )
    private val hasBeen = anyCase("""^ (?:been|got)\b""")
    private val denial = anyCase("""\b(?:not|never|no|cannot|\w+n't)\b""")

    /** What a letter can name: "section A". Then it isn't the word "a". */
    val namedA = anyCase(
        """\b(?:an?|the|vitamin|plan|option|grade|part|section|group|team|class|letter|version|point|side""" +
            """|variable|track|flight|box|gate|block|building|room|unit|seat|row|model|key|button|column|wing""" +
            """|press|type|exit|level|answer|choice|item|step|appendix|apartment|floor|hepatitis|influenza|lane""" +
            """|lot|bin|company|table|figure|exhibit|hall|zone|platform|stage|phase|route|line|port|channel)\s$""",
    )
    private val fromBTo = anyCase("""\bfrom [a-z] to\s$""")
    private val lastA = anyCase("""\b(a),? $""")

    // "Her" and "his" can also stand alone: "I met her I think her name is Sue".
    private const val LEFT = "(?:a|an|the|my|your|our|their)"
    private const val A = "(?:a|an|the|my|your|his|her|our|their)"
    private const val LINK = "(?:to|in|on|at|for|from|with|of|into|by|about)"

    // "I left it at the I guess at the office" only thinks aloud.
    private const val ASIDE =
        """(?!(?: \w+ly| just| kind of| still| also| always| never| even| do){0,2}""" +
            """(?: (?:think|guess|mean|forget|forgot|believe|suppose|hope|swear|know|bet|assume|reckon)""" +
            """| (?:don't|do not|can't|cannot|didn't|couldn't) (?:\w+ly |even )?(?:know|remember|recall|think|tell)""" +
            """|(?:'d| would| wanna| want to) say| have no idea)\b)""" +
            """(?!(?:'m| am) (?:\w+ly |just |still )?(?:guess|think|assum|hop|bett)ing\b)""" +
            // "I was looking at the I was amazed at the size" says something new.
            """(?!(?:'m|'re|'s| am| are| is| was| were) (?!\w+ing\b|(?:in|on|at|from|to|with|for|by) ))"""

    // "In the, in my room".
    private val sameLink = anyCase("""\b($LINK) $LEFT,? (\1 $A \w)""")

    // "I went to the I drove to the store". Not "I love the I have a dream speech".
    private val sameEnd = anyCase(
        """(^|[.!?\n] |\n|\b(?:and|but|so|because|then) )($WHO)(?:'\w+)?(?: [\w']+){1,4}? ((?:$LINK )?$LEFT),? """ +
            """(\2$ASIDE(?! (?:in|of|on|at|for|to|and|or|as)\b)(?:'\w+| [\w']+)(?: [\w']+){0,3}? \3 \w)""",
    )

    fun drop(said: String): String {
        var text = deniedTwice.replace(said) { deniedOnce(it, said) }
        text = text.let { all -> sameLink.replace(all) { linkedOnce(it, all) } }
        return sameEnd.replace(text, ::endedOnce)
    }

    private fun deniedOnce(m: MatchResult, text: String): String {
        val before = text.substring(maxOf(0, m.start - 300), m.start)
        val first = (m.group(START) ?: m.group(NOUN)!!).substringBefore("'")
        val one = m.group(ONE) ?: "is not"
        val two = m.group(TWO)
        val yet = m.group(YET)?.trim()?.lowercase()
        val mark = m.group(MARK)!!
        val same = m.group(SAME)!!.lowercase()
        val certain = when {
            yet == null -> mark.isEmpty() && kind(one) == kind(two ?: "is not")
            mark == "," -> yet == "really" || yet == "even" || yet == "just"
            else -> true
        }
        if (!certain || hasAJob.containsMatchIn(before) || Restarts.isAnswer(before)) return m.value
        // "I can't really, I don't have the money" gives a reason, with or without the pause.
        val isReason = kind(one) >= CAN && kind(two ?: "is not") != kind(one)
        if (isReason || contrast.containsMatchIn(before)) return m.value
        val who = first.lowercase()
        if (who == same || (who == "that" || who == "this") && same == "it") {
            // "I don't really, I'm not that into it" is how people answer.
            val answer = mark.isNotEmpty() && same in personal && alone.containsMatchIn(before)
            // "I can't even" is a whole sentence.
            val whole = kind(one) == CAN && yet == "even"
            if (answer || whole || !begins.containsMatchIn(before)) return m.value
            val again = m.group(AGAIN)!!
            return if (same == "i") again else again.begunAs(first)
        }
        if (m.group(START) != null) return m.value
        val be = when (m.group(BE)?.lowercase()) {
            "'re" -> "are not"
            "'s" -> if (hasBeen.containsMatchIn(text.drop(m.end))) "has not" else "is not"
            else -> null
        }
        val verb = two ?: be ?: return m.value
        if (!fits(first, m.group(NOUN)!!, one, same, verb)) return m.value
        return "$first${m.group(HOW_OFTEN).orEmpty()} $verb"
    }

    /** Whether "they" can be the people, or "it" the thing, that the sentence began with. */
    private fun fits(noun: String, whole: String, one: String, same: String, two: String): Boolean {
        val small = noun.lowercase()
        val isNoun = noun == whole && small !in noNoun && !small.endsWith("ly")
        val isOther = same == "it" && (noun.first().isUpperCase() || person.containsMatchIn(noun))
        if (!isNoun || isOther || same !in setOf("they", "he", "she", "it")) return false
        val isMany = same == "they"
        return when (bare(one)) {
            in many -> isMany
            in single -> !isMany
            else -> bare(two) !in many + single || (small in plural || pluralEnd.containsMatchIn(small)) == isMany
        }
    }

    /** Whether the "a" at the end is a letter: "We're in section A, we have a good view". */
    private fun String.endsInLetter(): Boolean {
        val last = lastA.find(this) ?: return false
        val before = take(last.start)
        return last.group(1) == "A" || namedA.containsMatchIn(before) || fromBTo.containsMatchIn(before)
    }

    private fun linkedOnce(m: MatchResult, text: String): String {
        val again = m.groups[2]!!
        return if (text.take(again.range.first).endsInLetter()) m.value else again.value.begunAs(m.value)
    }

    private fun endedOnce(m: MatchResult): String {
        val again = m.group(4)!!
        val first = m.value.dropLast(again.length)
        if (first.endsInLetter()) return m.value
        // "I clicked the I agree to the terms button" names something.
        if (',' !in first && ' ' !in m.group(3)!!) return m.value
        if (denial.containsMatchIn(first) && !denial.containsMatchIn(again)) return m.value
        val who = m.group(2)!!
        return m.group(1) + if (who.first().isUpperCase()) again.begunAs(who) else again
    }

    private fun bare(verb: String) = verb.lowercase().removeSuffix(" not").removeSuffix("n't").replace("cannot", "can")

    private fun kind(verb: String) = kinds.indexOfFirst { bare(verb) in it }.let { if (it < 0) kinds.size else it }

    private fun String.begunAs(first: String) =
        replaceFirstChar { if (first.first().isUpperCase()) it.uppercaseChar() else it.lowercaseChar() }
}
