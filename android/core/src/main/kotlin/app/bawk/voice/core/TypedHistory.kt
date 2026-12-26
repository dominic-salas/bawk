package app.bawk.voice.core

/**
 * A text field as it is now, with the selection from [from] to [to].
 * [key] tells the fields of an app apart. [whole] is false when [text] may only be a part of the field.
 */
class FieldText(val packageName: String, val key: String, val text: String, val from: Int, val to: Int, val whole: Boolean = true) {
    val selected: String get() = text.substring(from, to)
}

/** One dictation as it stands in a text field, with the wordings it had before. */
class Piece internal constructor(
    /** The same as its [HistoryEntry]. */
    val id: Long,
    val packageName: String,
    val raw: String,
    val tone: Tone,
    /** The selected text it was typed over, which comes back at the very end. */
    val replaced: String,
    val versions: List<String>,
    /** False once its message was sent, cleared or deleted. Then it only counts when it is highlighted. */
    internal var live: Boolean = true,
) {
    val text: String get() = versions.last()

    /** Where it stands, as far as that is known. */
    internal var spot: Spot? = null

    /** The older dictation that it was typed over. */
    internal var under: Piece? = null
}

internal class Spot(val key: String, val start: Int, val end: Int)

/** Where a piece stands in the field, and what one undo puts there. */
class Found internal constructor(val piece: Piece, val field: FieldText, val start: Int, val end: Int) {
    val before: String get() = piece.versions.getOrElse(piece.versions.size - 2) { piece.replaced }

    /** The part of the field to swap for [before]. */
    val cut: IntRange get() = TypedHistory.cut(this.field.text, start, end, before)
}

/**
 * Remembers what this app typed and follows it while the text around it changes,
 * so that undo can go back step by step and never touches words typed by hand.
 */
class TypedHistory(kept: List<HistoryEntry> = emptyList()) {
    // What was typed before a restart only counts when it is highlighted.
    private val pieces = ArrayDeque(
        kept.filter { !it.failed && !it.undone && it.text.isNotBlank() }.sortedBy { it.id }.takeLast(MAX).map {
            Piece(it.id, it.app, it.raw.ifBlank { it.text }, Tone(it.category, it.style), it.replaced, it.versions.ifEmpty { listOf(it.text) }, live = false)
        },
    )

    /** The last known text of each field that has a piece with a known place. */
    private val texts = mutableMapOf<String, String>()

    /** [field] is read right after typing, with the cursor behind [text]. Null when it can't be read. */
    fun add(id: Long, packageName: String, text: String, raw: String, tone: Tone, replaced: String, field: FieldText?): Piece {
        val piece = Piece(id, packageName, raw, tone, replaced, listOf(text.trim()))
        if (field != null && field.whole) {
            val stood = standing(field.key)
            follow(field.key, field.text, field.to)
            atCursor(piece.text, field)?.let { put(piece, field, it.first, it.last + 1) }
            piece.under = stood.lastOrNull { it.spot == null && it.text == replaced.trim() }
        }
        pieces.addLast(piece)
        if (pieces.size > MAX) pieces.removeFirst()
        return piece
    }

    /** True once [text] stands right before the cursor. The same words somewhere else were typed earlier. */
    fun hasLanded(text: String, field: FieldText): Boolean = atCursor(text.trim(), field) != null

    private fun atCursor(text: String, field: FieldText): IntRange? =
        places(text, field.text).lastOrNull { it.last < field.to && field.text.isBare(it.last + 1, field.to) }

    /** The message was sent or cleared, so a plain "undo" no longer means these. */
    fun cleared(packageName: String) = pieces.forEach { if (it.packageName == packageName) it.leave() }

    /** Whether anything typed in this app can still be meant by a plain "undo". */
    fun follows(packageName: String): Boolean = pieces.any { it.live && it.packageName == packageName }

    /** The text of a field changed. Moves the known places along. [typedUpTo] is the cursor when this app typed the new part. */
    fun follow(key: String, text: String, typedUpTo: Int? = null) {
        val old = texts[key] ?: return
        if (old == text) return
        texts[key] = text
        val most = minOf(old.length, text.length)
        val same = (0 until most).firstOrNull { old[it] != text[it] } ?: most
        val sameEnd = (0 until most).firstOrNull { old[old.length - 1 - it] != text[text.length - 1 - it] } ?: most
        val end = old.length - minOf(sameEnd, most - same)
        val moved = text.length - old.length
        if (typedUpTo != null && moved > 0 && typedUpTo >= moved && text.removeRange(typedUpTo - moved, typedUpTo) == old) {
            for (piece in standing(key)) piece.spot = piece.spot!!.let { if (it.start >= typedUpTo - moved) Spot(key, it.start + moved, it.end + moved) else it }
            return
        }
        for (piece in standing(key)) {
            val spot = piece.spot!!
            // From "ok ok" to "ok" it can't be known which one is gone, and from "ok" to "ok ok" not which one is new.
            val either = same + sameEnd > most && spot.start >= most - sameEnd && spot.end <= same + maxOf(-moved, 0)
            val rewritten = end > same && end + moved > same && maxOf(end, end + moved) - same > SMALL_FIX
            when {
                either -> piece.leave()
                spot.start >= same && spot.end <= end -> {
                    val again = if (piece.isLong()) places(piece.text, text).filter { it.first >= minOf(same, spot.start) && it.last < maxOf(end, spot.end) + maxOf(moved, 0) } else emptyList()
                    if (again.size == 1) piece.spot = Spot(key, again[0].first, again[0].last + 1) else piece.leave()
                }
                spot.end <= same -> Unit
                spot.start >= end -> piece.spot = Spot(key, spot.start + moved, spot.end + moved)
                rewritten -> piece.leave()
                else -> piece.spot = Spot(key, minOf(spot.start, same), maxOf(spot.end, end) + moved)
            }
        }
        if (standing(key).isEmpty()) texts.remove(key)
    }

    /**
     * The newest piece under the selection, or without a selection the newest one still in the field.
     * A piece whose place isn't known has to be long enough to tell from words typed by hand.
     */
    fun find(field: FieldText): Found? {
        if (field.whole) follow(field.key, field.text)
        val taken = if (field.whole) standing(field.key).map { it.spot!! } else emptyList()
        for (piece in pieces.asReversed()) {
            if (piece.packageName != field.packageName) continue
            val spot = piece.spot?.takeIf { it.key == field.key && field.whole }
            if (spot == null && !piece.isLong()) continue
            val places = places(piece.text, field.text).filter { place ->
                if (spot != null) place.meets(spot.start, spot.end) else taken.none { place.meets(it.start, it.end) }
            }
            val place = when {
                // One word of it is enough where it surely stands. Anywhere else all of it has to be highlighted.
                field.from < field.to -> places.firstOrNull { it.meets(field.from, field.to) && (spot != null || field.covers(it)) }
                spot != null -> places.firstOrNull()
                // One that stands in another field is not the one meant here.
                else -> places.singleOrNull()?.takeIf { piece.live && piece.spot == null }
            }
            if (place != null) return Found(piece, field, place.first, place.last + 1)
        }
        return null
    }

    /** One step back was done. Gives the piece as it is now, or null when it is gone. */
    fun undone(found: Found): Piece? {
        val old = found.piece
        if (old.versions.size > 1) return swap(old, old.versions.dropLast(1), old.tone, found, found.before)
        pieces.remove(old)
        val field = wrote(found, found.before)
        // An older dictation that this one was typed over stands there again.
        if (field.whole && found.before.isNotBlank()) {
            val under = old.under?.takeIf { it in pieces && it.spot == null }
            if (under != null) places(under.text, field.text).firstOrNull { it.meets(found.start, found.start + found.before.length) }?.let {
                under.live = true
                put(under, field, it.first, it.last + 1)
            }
        }
        return null
    }

    /** The piece got another wording, which now stands in its place. */
    fun changed(found: Found, text: String, tone: Tone = found.piece.tone): Piece =
        swap(found.piece, found.piece.versions + text.trim(), tone, found, text)

    private fun swap(old: Piece, versions: List<String>, tone: Tone, found: Found, text: String): Piece {
        val at = pieces.indexOf(old)
        // It was just seen in the field, so a plain "undo" can mean it again.
        val new = Piece(old.id, old.packageName, old.raw, tone, old.replaced, versions)
        new.under = old.under
        if (at >= 0) pieces[at] = new else pieces.addLast(new)
        val field = wrote(found, text)
        if (field.whole) put(new, field, found.start, found.start + text.length)
        return new
    }

    /** The field after [text] took the place of [found]. The other pieces in it move along. */
    private fun wrote(found: Found, text: String): FieldText {
        val field = found.field
        val cut = cut(field.text, found.start, found.end, text)
        val now = field.text.replaceRange(cut, text)
        if (field.whole && field.key in texts) {
            texts[field.key] = now
            for (piece in standing(field.key)) {
                val spot = piece.spot!!
                val by = text.length - (cut.last + 1 - cut.first)
                if (piece === found.piece) piece.spot = null
                else if (spot.start > cut.last) piece.spot = Spot(spot.key, spot.start + by, spot.end + by)
                else if (spot.end > cut.first) piece.leave()
            }
        }
        val cursor = cut.first + text.length
        return FieldText(field.packageName, field.key, now, cursor, cursor, field.whole)
    }

    private fun put(piece: Piece, field: FieldText, start: Int, end: Int) {
        texts[field.key] = field.text
        piece.spot = Spot(field.key, start, end)
    }

    private fun standing(key: String) = pieces.filter { it.spot?.key == key }

    private fun Piece.leave() {
        live = false
        spot = null
    }

    private fun Piece.isLong() = word.findAll(text).take(SURE_WORDS).count() == SURE_WORDS

    private fun FieldText.covers(place: IntRange) = text.isBare(place.first, from) && text.isBare(to, place.last + 1)

    /** True when no word stands between these places. */
    private fun String.isBare(from: Int, to: Int) = (from until to).none { this[it].isLetterOrDigit() }

    private fun IntRange.meets(start: Int, end: Int) = first < end && last >= start

    /** Every place where [text] stands in [field]. Capitals and spaces may differ and punctuation may be gone, but anything added by hand counts. */
    private fun places(text: String, field: String): List<IntRange> {
        val words = word.findAll(text).toList()
        if (words.isEmpty()) return if (text.isEmpty()) emptyList() else generateSequence(field.indexOf(text)) { field.indexOf(text, it + 1) }
            .takeWhile { it >= 0 }.map { it until it + text.length }.toList()
        val head = text.take(words.first().range.first)
        val tail = text.drop(words.last().range.last + 1)
        val inner = words.zipWithNext { a, b ->
            val signs = text.substring(a.range.last + 1, b.range.first).trim()
            val quoted = signs.split(Regex("\\s+")).joinToString("\\s+") { part ->
                part.split('\'', '’').joinToString("['’]") { if (it.isEmpty()) "" else Regex.escape(it) }
            }
            when {
                signs.isEmpty() -> "\\s+"
                signs.all { it in SOFT } -> "(?:\\s*$quoted\\s*|\\s+)"
                else -> "\\s*$quoted\\s*"
            }
        }
        val pattern = words.indices.joinToString("") { Regex.escape(words[it].value) + inner.getOrElse(it) { "" } }
        return Regex("(?<![\\p{L}\\p{N}])$pattern(?![\\p{L}\\p{N}])", RegexOption.IGNORE_CASE).findAll(field).map { m ->
            val start = if (field.substring(0, m.range.first).endsWith(head)) m.range.first - head.length else m.range.first
            val end = m.range.last + 1
            start until if (field.startsWith(tail, end)) end + tail.length else end
        }.toList()
    }

    companion object {
        private const val MAX = HISTORY_LIMIT

        /** Fewer words than this could just as well have been typed by hand. */
        private const val SURE_WORDS = 3
        private const val SOFT = ".,!?;:'\"’“”…-"

        /** A slip corrected by hand. A bigger replacement is new text. */
        private const val SMALL_FIX = 2
        private val word = Regex("[\\p{L}\\p{N}]+")

        /** The part of [field] to swap for [text]. Taking words out also takes the space before them. */
        fun cut(field: String, start: Int, end: Int, text: String): IntRange = when {
            text.isNotEmpty() -> start until end
            start > 0 && field[start - 1] == ' ' -> start - 1 until end
            start == 0 && field.getOrNull(end) == ' ' -> 0 until end + 1
            else -> start until end
        }

        /**
         * What a field holds after a change. An empty field reports its hint, such as "Message", as if it were its text.
         * The counts say how long the text really is.
         */
        fun afterChange(shown: String, before: Int?, removed: Int, added: Int): String =
            if (before != null && removed > 0 && added >= 0 && before - removed + added == 0) "" else shown
    }
}
