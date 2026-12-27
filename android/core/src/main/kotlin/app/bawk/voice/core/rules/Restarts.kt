package app.bawk.voice.core.rules

import java.util.regex.Matcher

/**
 * Drops a phrase that was broken off and begun again: "it's not, it doesn't work".
 *
 * The speech model writes a comma after a short pause and a full stop after a long one, just as it
 * does between whole sentences, so only the words can tell. What goes is a beginning that stops
 * right after its verb, when the same person or thing follows with another verb and goes on from
 * there. When the first try could be an answer or a sentence of its own, all the words stay.
 */
internal object Restarts {
    private const val WHO = "(?:I|you|he|she|it|we|they|this|that|there)"
    private const val NAMED = """(?<who>$WHO|(?:the|my|your|our|their|this|that) \w+)"""
    private val people = "i you he she we they".words().toSet()
    private val modal = "can could will would should might must may".words().toSet()
    private val families = listOf(
        "am is are was were".words().toSet(), "do does did".words().toSet(), "have has had".words().toSet(), modal,
    )
    private val verb = families.flatten().sortedByDescending { it.length }.joinToString("|").let { "(?:$it)" }
    private const val NOT =
        "(?:(?:'s|'re|'m| am| is| are| was| were) not" +
            "| (?:(?:is|are|was|were|do|does|did|have|has|had|could|would|should|ca|wo)n't|cannot))"
    private const val TO =
        "(?:'m|'re|'s| am| is| are| was| were) (?:going to|gonna|trying to|about to|supposed to)"
    private const val SHORT =
        "(?:I'm|(?:you|we|they)'re|(?:he|she|it|that|there|what|who)'s|(?:I|you|we|they)'ve" +
            "|(?:I|you|he|she|it|we|they)'(?:ll|d))"
    private const val THEN = "(?:and then|and|but|so)"
    private const val WHEN = "(?:if|when|once|until|unless|because|since|while)"
    private const val SOMEONE = "(?:I|you|he|she|it|we|they)"
    // "It's, I'm afraid, too late" is one sentence.
    private val afresh =
        """(?!I'm (?:afraid|sure|sorry|guessing|told)\b)(?:$SHORT|$WHO $verb(?:n't)?|let's|let me)"""

    // Where a sentence begins, or goes on after "I think". Behind other words, such as "if it was, it
    // was my fault" and "he said it's not, it doesn't last", the first part belongs to what is said.
    private const val FROM =
        """(?:^|(?<=[.!?\n] )|(?<=\n)|(?<=\bI think )|(?<=\bI guess )|(?<=\bfeel like ))"""
    private const val LEAD =
        "(?<lead>(?:(?:and then|and|but|so|because|like|oh|well|then|also|plus|now|right now|maybe" +
            "|basically|honestly|I think|I guess|I feel like|I mean|bro|dude|man|yo),? ){0,3})"
    private const val NO_LEAD = "(?<lead>)"
    private const val A = "(?:a|an|the|my|your|our|their)"
    private const val BREAK = """(?<mark>,|\?|\.{1,3})"""
    private const val MAYBE_BREAK = """(?<mark>,|\?|\.{1,3}|)"""
    private const val OOPS = "(?:(?:I mean|no,? wait|wait,? no|wait|sorry|or rather),? )?"
    private const val GOES_ON = """(?= [\w'])(?! (?:and|or|but)\b)"""
    // The speech model can end a question with a full stop: "Do you ski."
    private val answers = anyCase(
        """(?:\?|\b(?:yes|yeah|yep|yup|no|nah|nope|sure|of course|ok|okay)[,.!]?""" +
            """|(?:^|[.!?\n] ?)$verb(?:n't)? \w[^.!?\n]*\.) $""",
    )
    private val later = anyCase(
        "(?:was|were) (?:am|is|are)|had (?:have|has)|could can|would will|should could",
    )

    private val pauses = setOf("", ",")

    /** What counts as broken off, once the words look like it. */
    private class Rule(
        first: String,
        again: String,
        lead: String = LEAD,
        pause: String = BREAK,
        then: String = GOES_ON,
        val brokenOff: (Matcher, String) -> Boolean = { _, _ -> true },
    ) {
        val looks = anyCase("$FROM$lead$first$pause $OOPS(?<again>(?:\\k<lead>)?$again)$then").toPattern()
    }

    private val rules = listOf(
        // "It's not, it doesn't", "I can't, I couldn't", "the file isn't, the file wasn't".
        Rule("$NAMED(?<one>$NOT)", """\k<who>(?<two>$NOT)(?! be\b)""", pause = MAYBE_BREAK) { m, text ->
            denied(m, text)
        },
        Rule("(?<who>that|this)(?<one>$NOT)", """it(?<two>$NOT)(?! be\b)""", pause = MAYBE_BREAK) { m, text ->
            denied(m, text)
        },
        // "I was, I am", "we should, we could".
        Rule("$NAMED (?<one>$verb)", """\k<who> (?<two>$verb)(?! not)""", pause = MAYBE_BREAK) { m, text ->
            said(m, text) && changed(m) && inOrder(m)
        },
        // "I'm going to, I'm trying to". Not "I have to, I want to": both may be meant.
        Rule("(?<who>$WHO)$TO", """\k<who>$TO""", pause = MAYBE_BREAK) { m, text ->
            said(m, text)
        },
        // "Can you, could you", "is it, was it".
        Rule("(?<one>$verb) (?<who>$WHO)", """(?<two>$verb) \k<who>""", pause = MAYBE_BREAK) { m, _ -> asked(m) },
        // "It's, it was", "let me, let's", "there's a, there are": nothing ends like that.
        Rule("(?:$SHORT|let me)", afresh, then = "(?=,? )"),
        Rule("(?:$SHORT|$WHO $verb) $A", afresh),
        Rule("there(?:'s| $verb) $A", "there(?:'s| $verb)", pause = ""),
        // "If you, when you get home", "and then we, and then they left".
        Rule("$WHEN $SOMEONE", "$WHEN $SOMEONE", lead = NO_LEAD),
        Rule("$THEN $SOMEONE", "$THEN $SOMEONE", lead = NO_LEAD),
    )

    fun drop(said: String): String {
        var text = said
        do {
            val before = text
            for (rule in rules) text = drop(rule, text)
        } while (text != before)
        return text
    }

    private fun drop(rule: Rule, said: String): String {
        var text = said
        var at = 0
        while (at <= text.length) {
            val m = rule.looks.matcher(text)
            if (!m.find(at)) break
            at = m.start()
            if (rule.brokenOff(m, text)) text = text.take(at) + secondTry(m) + text.drop(m.end()) else at++
        }
        return text
    }

    /** "Is it any good? It's not. It doesn't last." and "yeah I was, I am still tired". */
    fun isAnswer(before: String) = answers.containsMatchIn(before)

    private fun isAnswer(m: Matcher, text: String) =
        isAnswer(text.substring(maxOf(0, m.start() - 300), m.start()))

    private fun denied(m: Matcher, text: String): Boolean {
        // Run together, "it's not it doesn't" is one slip. "He can't he has no car" may be two thoughts.
        // So may "he isn't he doesn't live here", but things don't answer.
        val isThing = m.group("who").lowercase() !in people
        if (m.group("mark").isEmpty() && !related(m) && (family(m.group("one")) != 0 || !isThing)) return false
        // "I'm not. I don't like it." is how people answer, and things don't.
        val answer = m.group("mark") !in pauses && m.group("who").lowercase() in people && !related(m)
        return !answer && !isAnswer(m, text)
    }

    // After a long pause it was an answer: "I am. I was just tired."
    private fun said(m: Matcher, text: String) = m.group("mark") in pauses && !isAnswer(m, text)

    // "I can, I will win" is meant that way, unlike "I can, I could" and "we should, we could".
    private fun changed(m: Matcher): Boolean {
        val verbs = setOf(m.group("one").lowercase(), m.group("two").lowercase())
        return verbs.size == 2 && related(m) && (!modal.containsAll(verbs) || "could" in verbs || "would" in verbs)
    }

    // Without a pause "I do I did it yesterday" and "you should you would love it" may be answers.
    private fun inOrder(m: Matcher) =
        m.group("mark").isNotEmpty() || later.matches("${m.group("one")} ${m.group("two")}")

    private fun asked(m: Matcher): Boolean =
        !m.group("one").equals(m.group("two"), ignoreCase = true) && (m.group("mark") == "," || related(m))

    private fun related(m: Matcher) = family(m.group("one")) == family(m.group("two"))

    private fun family(said: String): Int {
        val verb = said.lowercase().trim()
        if (verb.endsWith(" not")) return 0
        val bare = when (val short = verb.removeSuffix("n't")) {
            "ca", "cannot" -> "can"
            "wo" -> "will"
            else -> short
        }
        return families.indexOfFirst { bare in it }
    }

    private fun secondTry(m: Matcher): String {
        val lead = m.group("lead")
        var again = m.group("again")
        if (!again.startsWith(lead, ignoreCase = true)) again = lead + asBegun(again, small = true)
        return asBegun(again, small = m.group().first().isLowerCase())
    }

    private val myself = anyCase("""^I\b""")

    private fun asBegun(text: String, small: Boolean): String = when {
        !small -> text.replaceFirstChar(Char::uppercaseChar)
        myself.containsMatchIn(text) -> text
        else -> text.replaceFirstChar(Char::lowercaseChar)
    }
}
