package app.bawk.voice.core.style

import app.bawk.voice.core.rules.anyCase
import app.bawk.voice.core.rules.group
import app.bawk.voice.core.rules.pattern

/** Formal text: full words, and in an email a greeting and a sign-off on lines of their own. */
internal object Letters {
    private val full = listOf(
        """gonna""" to "going to",
        """wanna""" to "want to",
        """I gotta""" to "I have to",
        """gotta""" to "got to",
        """kinda""" to "kind of",
        """lemme""" to "let me",
        """gimme""" to "give me",
        """tryna""" to "trying to",
        """dunno""" to "don't know",
        """(?:cuz|cus|'cause)""" to "because",
    ).map { (from, to) -> anyCase("""(?<![\w'@/.])$from(?![\w'@/]|\.\w)""") to to }

    private const val NAME = """[A-Z][\w'’-]*"""
    private const val NOT_NAMES =
        "I|I'm|I've|I'd|I'll|The|This|That|My|We|It|Just|There|Thanks|Thank|Hope|Attached|Is|Are|Can|Could|Would|Do|Did|What|When|Where|How|Your|You|Please|If|As"
    private val greeting = pattern(
        """^((?i:hi|hello|hey|dear|good morning|good afternoon|good evening))((?:,? (?!(?:$NOT_NAMES)\b)$NAME){0,3})(?:[.,!]\s+|\s+(?=[A-Z]))(?=\S)""",
    )
    private const val THANKS =
        "thanks again|thanks so much|many thanks|thanks|thank you so much|thank you|cheers|best regards|kind regards|regards|best|take care|sincerely|have a good one|have a great weekend|have a great day"
    private val signOff = pattern("""(?<=[.!?])\s+((?i:$THANKS))(?:[,.!]? ((?!(?:$NOT_NAMES)\b)$NAME(?: $NAME)?)|[,.!]?)[.,!]?\s*$""")

    fun write(text: String): String = full.fold(text) { all, (from, to) ->
        from.replace(all) { if (it.value.first().isUpperCase()) to.replaceFirstChar(Char::uppercase) else to }
    }

    /** Puts the greeting and the sign-off on lines of their own. Adds no words. */
    fun layOut(text: String): String {
        var out = greeting.replace(text) { m ->
            val names = m.group(2).orEmpty().replace(",", "")
            m.group(1)!!.replaceFirstChar(Char::uppercase) + names + ",\n\n"
        }
        val body = out.substringAfter("\n\n", "")
        if (body.isNotEmpty()) out = out.dropLast(body.length) + body.replaceFirstChar(Char::uppercase)
        val greeted = out != text
        return signOff.replace(out) { m ->
            // "That's great. Thanks." on its own is a reply, not a letter.
            if (!greeted && m.group(2) == null) return@replace m.value
            "\n\n" + m.group(1)!!.replaceFirstChar(Char::uppercase) + "," + m.group(2)?.let { "\n$it" }.orEmpty()
        }
    }
}
