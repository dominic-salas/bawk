package app.bawk.voice.service

import android.accessibilityservice.InputMethod
import android.os.Build
import android.os.Bundle
import android.view.accessibility.AccessibilityNodeInfo
import androidx.annotation.RequiresApi

/** What stands around the cursor. [offset] is where [text] starts in the field, or less than 0 when the app does not say. */
class Look(val text: String, val from: Int, val to: Int, val offset: Int, val whole: Boolean) {
    val before: String get() = text.substring(0, from)
    val selected: String get() = text.substring(from, to)
    val after: String get() = text.substring(to)
}

/** The text field that has the cursor, for one look or change. Each later one needs a new box, so that it is checked again. */
interface Box {
    /** Tells the fields of an app apart. */
    val key: String

    /** Reads up to [far] characters on each side of the cursor. Null when the app does not answer. */
    fun look(far: Int): Look?

    /** Puts [text] at the cursor, over what is selected. False when it surely did not arrive. */
    fun write(text: String): Boolean

    /** Puts [text] in the place of a part of the field, and the cursor behind it. */
    fun replace(from: Int, to: Int, text: String): Boolean

    /** The same for the [count] characters before the cursor, where the app does not say how far into the field that is. */
    fun replaceBefore(count: Int, text: String): Boolean

    fun moveTo(cursor: Int)
}

/** Hands out the active field. */
interface Boxes {
    /** The field, but only while it belongs to [packageName] and holds no password, code or other secret. */
    fun box(packageName: String): Box?

    /** The same field, reached the older and slower way. */
    fun plainBox(packageName: String): Box?
}

/** Uses the connection a keyboard has. Android cuts it off as soon as the cursor goes to another field. */
@RequiresApi(Build.VERSION_CODES.TIRAMISU)
class KeyboardBox(override val key: String, private val connection: InputMethod.AccessibilityInputConnection) : Box {

    override fun look(far: Int): Look? {
        val seen = connection.getSurroundingText(far, far, 0) ?: return null
        val text = seen.text.toString()
        // Text selected from right to left has its start behind its end.
        val from = minOf(seen.selectionStart, seen.selectionEnd).coerceIn(0, text.length)
        val to = maxOf(seen.selectionStart, seen.selectionEnd).coerceIn(from, text.length)
        val whole = (seen.offset == 0 || seen.offset < 0 && from < far) && text.length - to < far
        return Look(text, from, to, seen.offset, whole)
    }

    override fun write(text: String): Boolean {
        connection.commitText(text, 1, null)
        return true
    }

    override fun replace(from: Int, to: Int, text: String): Boolean {
        // Deleting skips the word a keyboard still has underlined, but typing over a selection does not.
        connection.setSelection(from, to)
        return write(text)
    }

    override fun replaceBefore(count: Int, text: String): Boolean {
        connection.commitText("", 1, null)
        connection.deleteSurroundingText(count, 0)
        return write(text)
    }

    override fun moveTo(cursor: Int) = connection.setSelection(cursor, cursor)
}

/** Rewrites the field as a whole. The only way on Android 11 and 12. */
class NodeBox(override val key: String, private val node: AccessibilityNodeInfo) : Box {

    override fun look(far: Int): Look? {
        if (!node.refresh()) return null
        val text = if (node.isShowingHintText) "" else node.text?.toString().orEmpty()
        val (start, end) = node.textSelectionStart to node.textSelectionEnd
        if (start !in 0..text.length || end !in 0..text.length) return Look(text, text.length, text.length, 0, true)
        return Look(text, minOf(start, end), maxOf(start, end), 0, true)
    }

    override fun write(text: String): Boolean {
        val now = look(0) ?: return false
        return replace(now.from, now.to, text)
    }

    override fun replace(from: Int, to: Int, text: String): Boolean {
        val now = look(0)?.text ?: return false
        if (from !in 0..to || to > now.length) return false
        val arguments = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, now.replaceRange(from, to, text))
        }
        if (!node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, arguments)) return false
        moveTo(from + text.length)
        return true
    }

    override fun replaceBefore(count: Int, text: String): Boolean = false // Always says where the text starts.

    override fun moveTo(cursor: Int) {
        val arguments = Bundle().apply {
            putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, cursor)
            putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, cursor)
        }
        node.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, arguments)
    }
}
