package app.bawk.voice.service

import app.bawk.voice.core.Corrections
import app.bawk.voice.core.Suggestion

/** Watches one inserted dictation for spellings the person then fixes by hand. */
class Learner(private val onFound: (List<Suggestion>) -> Unit) {
    private var inserted = ""
    private var packageName = ""
    private var latest = ""

    fun watch(text: String, packageName: String) {
        settle()
        inserted = text
        this.packageName = packageName
    }

    /** Whether a change in this app can still teach something. */
    fun watches(packageName: String): Boolean = inserted.isNotEmpty() && packageName == this.packageName

    fun onTextChanged(packageName: String, text: String) {
        if (!watches(packageName)) return
        if (text.isBlank()) {
            // Sent, or cleared to type it again. What was there counts now, before a new message replaces it.
            learn()
            latest = ""
        } else if (text.length * 2 >= inserted.length || Corrections.find(inserted, text).any(Corrections::isAbbreviation)) {
            latest = text
        } else if (latest.length * 2 < inserted.length) {
            // It looked like an abbreviation, but was the start of another word.
            latest = ""
        }
    }

    /** For a change the app makes itself, which teaches nothing. */
    fun forget() {
        inserted = ""
        latest = ""
    }

    /** Called when the field closes or a new dictation begins. */
    fun settle() {
        learn()
        inserted = ""
        latest = ""
    }

    private fun learn() {
        if (inserted.isEmpty() || latest.isEmpty()) return
        Corrections.find(inserted, latest).takeIf { it.isNotEmpty() }?.let(onFound)
    }
}
