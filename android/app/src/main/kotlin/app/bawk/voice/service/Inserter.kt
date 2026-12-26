package app.bawk.voice.service

import app.bawk.voice.core.FieldText
import app.bawk.voice.core.Joining
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

enum class Insertion { DONE, UNSURE, FAILED }

/**
 * Reads and changes the text field a dictation is for. Every step asks for the field again, and gets none
 * when the cursor has gone to another app or to a field that holds a secret.
 */
class Inserter(private val fields: Boxes) {

    /** Puts text at the cursor, trying the most reliable way first. */
    suspend fun insert(text: String, packageName: String): Insertion = withContext(Dispatchers.Default) {
        val typed = fields.box(packageName)?.let { type(it, text, packageName) } ?: Insertion.FAILED
        if (typed != Insertion.FAILED) typed
        else fields.plainBox(packageName)?.let { type(it, text, packageName) } ?: Insertion.FAILED
    }

    private suspend fun type(box: Box, text: String, packageName: String): Insertion {
        val seen = box.look(AROUND)
        val shown = if (seen == null) shownText(packageName) else null
        if (!box.write(Joining.fit(text, seen?.before, seen?.after))) return Insertion.FAILED
        if (seen == null) {
            // Right after an update of this app, Android can hand over a connection that leads nowhere.
            repeat(DEAD_CHECKS) {
                delay(CHECK_MS)
                if (shown == null || shownText(packageName) != shown) return Insertion.UNSURE
            }
            return Insertion.FAILED
        }
        repeat(CHECKS) {
            delay(CHECK_MS)
            val now = box.look(AROUND)
            if (now != null && (now.text != seen.text || now.from != seen.from)) return Insertion.DONE
        }
        // The text may still arrive late, so typing it a second way could double it.
        return Insertion.UNSURE
    }

    private fun shownText(packageName: String): String? = fields.plainBox(packageName)?.look(FAR)?.text

    /** The text around the cursor, and how far into the field it starts. */
    class Around(val field: FieldText, val offset: Int)

    suspend fun around(packageName: String): Around? = withContext(Dispatchers.Default) {
        val box = fields.box(packageName) ?: return@withContext null
        val now = box.look(FAR) ?: return@withContext null
        Around(FieldText(packageName, box.key, now.text, now.from, now.to, now.whole), now.offset)
    }

    /** Swaps a part of [seen] for [new], and leaves the cursor where it was unless it stood in that part. */
    suspend fun swap(around: Around, part: IntRange, new: String): Boolean = withContext(Dispatchers.Default) {
        val seen = around.field
        val box = fields.box(seen.packageName)?.takeIf { it.key == seen.key } ?: return@withContext false
        val now = box.look(FAR)
        if (now == null || now.text != seen.text || now.from != seen.from || now.to != seen.to) return@withContext false
        val end = part.last + 1
        if (around.offset < 0) {
            return@withContext seen.from == end && seen.to == end && box.replaceBefore(end - part.first, new)
        }
        if (!box.replace(around.offset + part.first, around.offset + end, new)) return@withContext false
        val cursor = when {
            seen.from != seen.to -> null
            seen.to > end -> seen.to + new.length - (end - part.first)
            seen.to < part.first -> seen.to
            else -> null
        }
        if (cursor != null) box.moveTo(around.offset + cursor)
        true
    }

    suspend fun selected(packageName: String): String = withContext(Dispatchers.Default) {
        fields.box(packageName)?.look(0)?.selected.orEmpty()
    }

    /** True once a chat has taken the message out of the field. */
    suspend fun waitUntilEmpty(packageName: String): Boolean = withContext(Dispatchers.Default) {
        repeat(SENT_CHECKS) {
            delay(CHECK_MS)
            if (fields.box(packageName)?.look(1)?.text?.isEmpty() == true) return@withContext true
        }
        false
    }

    private companion object {
        const val AROUND = 200
        const val FAR = 5_000
        const val CHECKS = 6
        const val DEAD_CHECKS = 15
        const val SENT_CHECKS = 30
        const val CHECK_MS = 60L
    }
}
