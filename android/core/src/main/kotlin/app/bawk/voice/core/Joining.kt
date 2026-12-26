package app.bawk.voice.core

/** Fits dictated text to what is already in the field around the cursor. */
object Joining {
    // Only everyday openers are lowered mid-sentence. Any other capital could be a name.
    private val openers = (
        "the a an and but or so if in on at to for of with from by as is are was were be do does did can could " +
            "should would will it it's its this that these those there then than when where what who why how we you " +
            "he she they my your his her our their me not no yes also just maybe please because while let let's"
        ).split(" ").toSet()

    fun fit(text: String, before: CharSequence?, after: CharSequence?): String {
        if (text.isEmpty() || before.isNullOrEmpty()) return text + gapAfter(text, after)
        val last = before.last()
        val midSentence = before.trimEnd(' ').lastOrNull()?.let { it.isLetterOrDigit() || it in ",;(" } == true && last != '\n'
        val fitted = if (midSentence) lowerOpener(text) else text
        val gap = if (last.isWhitespace() || last in "([{\"'/@#-_" || text.first() in ".,;:!?)\n") "" else " "
        return gap + fitted + gapAfter(text, after)
    }

    private fun lowerOpener(text: String): String {
        val first = text.takeWhile { it.isLetter() || it == '\'' }
        return if (first.lowercase() in openers) first.replaceFirstChar { it.lowercase() } + text.drop(first.length) else text
    }

    private fun gapAfter(text: String, after: CharSequence?): String {
        val next = after?.firstOrNull() ?: return ""
        return if (next.isLetterOrDigit() && text.lastOrNull()?.isWhitespace() == false) " " else ""
    }
}
