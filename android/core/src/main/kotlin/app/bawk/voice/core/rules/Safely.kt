package app.bawk.voice.core.rules

import java.util.logging.Logger

private val log = Logger.getLogger("Bawk")

/** Keeps the words when a rule fails: they are written without that rule. */
internal inline fun safely(text: String, rule: (String) -> String): String = try {
    rule(text)
} catch (error: Exception) {
    skipped(text, error)
} catch (error: StackOverflowError) { // a pattern can go too deep in a very long text
    skipped(text, error)
}

/** Type and place only: a message could carry words. */
@PublishedApi
internal fun skipped(text: String, error: Throwable): String {
    val where = error.stackTrace.firstOrNull { "app.bawk.voice" in it.className }
    log.warning("a writing rule failed: ${error.javaClass.simpleName} at ${where?.fileName}:${where?.lineNumber}")
    return text
}
