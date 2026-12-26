package app.bawk.voice.core.rules

// Android's regex engine always treats accented letters as letters. A desktop JVM, where the tests run,
// does so only when asked, and Android rejects that flag.
private val unicode = if (System.getProperty("java.vm.name") == "Dalvik") "" else "(?U)"

internal fun pattern(text: String) = Regex(unicode + text)

internal fun anyCase(text: String) = Regex(unicode + text, RegexOption.IGNORE_CASE)

internal fun MatchResult.group(index: Int): String? = groups[index]?.value

internal val MatchResult.start: Int get() = range.first

internal val MatchResult.end: Int get() = range.last + 1

internal fun String.words(): List<String> = split(' ', '\n').filter { it.isNotEmpty() }
