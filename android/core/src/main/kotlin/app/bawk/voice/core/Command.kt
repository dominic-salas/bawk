package app.bawk.voice.core

import app.bawk.voice.core.rules.anyCase
import app.bawk.voice.core.rules.start

/** Things to do instead of typing. Each must be the whole dictation, or its very end, so ordinary sentences stay text. */
object Command {
    private val undo = anyCase("""^(?:(?:scratch|undo) (?:that|it)|un[ -]?do)[.!]?$""")
    private val restyle = anyCase("""^(?:make|write) (?:it|this|that) (?:more )?(formal|professional|casual)[.!]?$""")
    private val send = anyCase("""(?:^|[\s,.]+)(?:(?:and|then) )?(?:press|hit) send[.!]?\s*$""")
    private val listLine = Regex("""^(?:- |\d+\. )""")

    fun isUndo(raw: String): Boolean = undo.matches(raw.trim())

    /** The style asked for by "make it formal", said about the text before it or the selected text. */
    fun style(raw: String): Style? {
        val wanted = restyle.find(raw.trim())?.groupValues?.get(1)?.lowercase() ?: return null
        return if (wanted == "casual") Style.CASUAL else Style.FORMAL
    }

    /** The text without "press send" at its end, or null when that was not said. */
    fun withoutSend(text: String): String? = send.find(text)?.let { text.take(it.start).trimEnd() }

    /** The separate messages to send. A list stays in one piece. */
    fun messages(text: String): List<String> {
        val lines = text.lines().filter { it.isNotBlank() }
        return if (lines.any(listLine::containsMatchIn)) listOf(text) else lines
    }
}
