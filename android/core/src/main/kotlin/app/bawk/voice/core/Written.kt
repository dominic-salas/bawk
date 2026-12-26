package app.bawk.voice.core

import kotlinx.serialization.json.Json

/** What came out of one dictation: the finished [text], and the words as they were heard. */
data class Written(val text: String, val raw: String)

/** Settings, history and backups are kept as JSON. */
val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }

/** Why a dictation failed, in words for the bubble. */
fun explain(code: String): String = when (code) {
    "no_model" -> "Download the speech model in the Bawk app"
    "low_memory" -> "The phone is low on memory. Try again"
    "phone_failed" -> "The phone could not read the speech"
    else -> "Something went wrong. The recording is kept"
}
