package app.bawk.voice.service

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.InputMethod
import android.graphics.Rect
import android.os.Build
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import android.view.inputmethod.EditorInfo
import androidx.annotation.RequiresApi
import app.bawk.voice.core.FieldGuard
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

/** The text field that has the cursor. */
data class Field(val packageName: String, val secret: Boolean) {
    /** Whether a dictation meant for this app may be put here. */
    fun takes(packageName: String): Boolean = !secret && this.packageName == packageName
}

/** Reads which text field is active and what is on the screen. */
class Fields(private val service: AccessibilityService) : Boxes {

    /** The active field, or null when nothing can be typed into. */
    fun current(): Field? {
        val editor = editor()
        val node = focusedNode()
        if (editor == null && node?.isEditable != true) return null
        val packageName = editor?.packageName ?: node?.packageName?.toString() ?: return null
        val secret = FieldGuard.isSecret(editor?.inputType ?: 0, false, editor?.hintText, editor?.label) || node?.let(::isSecret) == true
        // Old values can linger for a moment after an app switch, so a mismatch is only trusted when it warns.
        if (!secret && editor != null && node != null && node.packageName?.toString() != editor.packageName) return null
        return Field(packageName, secret)
    }

    /** Where the active field is on the screen. */
    fun place(): Rect? = focusedNode()?.takeIf { it.isEditable }?.let { node -> Rect().also(node::getBoundsInScreen) }

    // The way in is taken first and the field is checked after it: Android cuts the old way off when the cursor moves.
    override fun box(packageName: String): Box? {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return plainBox(packageName)
        val input = startedInput() ?: return null
        val connection = input.currentInputConnection ?: return null
        val box = KeyboardBox(key(packageName, input.currentInputEditorInfo), connection)
        return box.takeIf { current()?.takes(packageName) == true }
    }

    override fun plainBox(packageName: String): Box? {
        val node = focusedNode()?.takeIf { it.isEditable && it.packageName?.toString() == packageName && !isSecret(it) } ?: return null
        return NodeBox(key(packageName), node).takeIf { current()?.takes(packageName) == true }
    }

    /** Whether the box that [node] is may be read: not one for a password or a code, and in this app. */
    fun mayRead(node: AccessibilityNodeInfo?, packageName: String): Boolean =
        node != null && node.isEditable && node.packageName?.toString() == packageName && !isSecret(node)

    private fun isSecret(node: AccessibilityNodeInfo): Boolean = FieldGuard.isSecret(node.inputType, node.isPassword, *labels(node))

    private fun labels(node: AccessibilityNodeInfo): Array<CharSequence?> = arrayOf(
        node.hintText,
        node.contentDescription,
        node.labeledBy?.text,
        node.viewIdResourceName?.substringAfter("id/"),
    )

    private fun focusedNode(): AccessibilityNodeInfo? = service.findFocus(AccessibilityNodeInfo.FOCUS_INPUT)

    /** The app in front, for a dictation that starts without a text field. */
    fun frontApp(): String = service.rootInActiveWindow?.packageName?.toString().orEmpty()

    /** The address shown by a browser, or an empty string. */
    fun site(packageName: String): String {
        val bar = BROWSERS[packageName] ?: return ""
        val root = service.rootInActiveWindow ?: return ""
        return root.findAccessibilityNodeInfosByViewId("$packageName:id/$bar").firstOrNull()?.text?.toString().orEmpty()
    }

    /** Presses the send button of the app in front. It is often greyed out until the app has seen the text. */
    suspend fun pressSend(packageName: String): Boolean = withContext(Dispatchers.Default) {
        repeat(SEND_TRIES) {
            delay(SEND_WAIT_MS)
            val button = sendButton(packageName)
            if (button?.performAction(AccessibilityNodeInfo.ACTION_CLICK) == true) return@withContext true
        }
        false
    }

    private fun sendButton(packageName: String): AccessibilityNodeInfo? {
        val root = service.rootInActiveWindow?.takeIf { it.packageName?.toString() == packageName } ?: return null
        val queue = ArrayDeque(listOf(root))
        var seen = 0
        while (queue.isNotEmpty() && seen++ < MAX_SEND_NODES) {
            val node = queue.removeFirst()
            if (!node.isVisibleToUser) continue
            if (FieldGuard.isSend(node.contentDescription ?: node.text) && !node.isEditable) {
                generateSequence(node) { it.parent }.take(3).firstOrNull { it.isClickable }?.let { return it.takeIf { button -> button.isEnabled } }
            }
            for (i in 0 until node.childCount) node.getChild(i)?.let(queue::addLast)
        }
        return null
    }

    /** Tells the text fields of an app apart. */
    fun key(packageName: String): String = key(packageName, editor())

    private fun key(packageName: String, editor: EditorInfo?) =
        "$packageName/${editor?.fieldId ?: focusedNode()?.viewIdResourceName ?: 0}"

    private fun editor(): EditorInfo? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) startedInput()?.currentInputEditorInfo else null

    @RequiresApi(Build.VERSION_CODES.TIRAMISU)
    private fun startedInput(): InputMethod? =
        service.inputMethod?.takeIf { it.currentInputStarted && (it.currentInputEditorInfo?.inputType ?: 0) != 0 }

    /** Top edge of the on-screen keyboard, or null while it is hidden. */
    fun keyboardTop(): Int? {
        val keyboard = service.windows.firstOrNull { it.type == AccessibilityWindowInfo.TYPE_INPUT_METHOD } ?: return null
        val bounds = Rect().also(keyboard::getBoundsInScreen)
        return bounds.top.takeIf { bounds.height() > 0 }
    }

    /** Text near the field in this app, for spelling names. Fields for passwords, codes and numbers are skipped. */
    fun screenText(packageName: String): String {
        val root = service.rootInActiveWindow?.takeIf { it.packageName?.toString() == packageName } ?: return ""
        val out = StringBuilder()
        val queue = ArrayDeque(listOf(root))
        var seen = 0
        while (queue.isNotEmpty() && seen++ < MAX_NODES && out.length < MAX_SCREEN_TEXT) {
            val node = queue.removeFirst()
            if (node.isPassword || !node.isVisibleToUser) continue
            if (node.isEditable && (isSecret(node) || FieldGuard.isNumber(node.inputType))) continue
            (node.text ?: node.contentDescription)?.takeIf { it.isNotBlank() }?.let { out.append(it).append('\n') }
            for (i in 0 until node.childCount) node.getChild(i)?.let(queue::addLast)
        }
        return out.toString()
    }

    private companion object {
        const val MAX_NODES = 400
        const val MAX_SCREEN_TEXT = 4_000
        const val MAX_SEND_NODES = 1_500
        const val SEND_TRIES = 6
        const val SEND_WAIT_MS = 120L
        val BROWSERS = mapOf(
            "com.android.chrome" to "url_bar", "com.brave.browser" to "url_bar", "com.microsoft.emmx" to "url_bar",
            "org.mozilla.firefox" to "mozac_browser_toolbar_url_view", "com.sec.android.app.sbrowser" to "location_bar_edit_text",
        )
    }
}
