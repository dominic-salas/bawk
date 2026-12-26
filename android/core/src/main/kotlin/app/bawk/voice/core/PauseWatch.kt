package app.bawk.voice.core

/**
 * Tells when a person has stopped talking, from loudness readings between 0 and 1. It compares each reading with
 * the quietest recent one, so a steady fan or car noise counts as quiet.
 */
class PauseWatch(private val readingMs: Int = 50, private val pauseMs: Int = 2_500) {
    private var floor = 1f
    private var peak = 0f
    private var talkedMs = 0
    private var quietMs = 0

    /** True once, after enough speech and then a full pause. */
    fun hear(level: Float): Boolean {
        floor = if (level < floor) level else floor + (level - floor) * DRIFT
        peak = maxOf(level, peak * PEAK_FADE)
        val talking = level > floor + maxOf(LEAST_RISE, (peak - floor) * SPEECH_SHARE)
        if (talking) {
            talkedMs += readingMs
            quietMs = 0
        } else if (talkedMs >= LEAST_TALK_MS) {
            quietMs += readingMs
        }
        return quietMs == pauseMs
    }

    private companion object {
        const val DRIFT = 0.004f
        const val PEAK_FADE = 0.999f
        const val LEAST_RISE = 0.12f
        const val SPEECH_SHARE = 0.3f
        const val LEAST_TALK_MS = 300
    }
}
