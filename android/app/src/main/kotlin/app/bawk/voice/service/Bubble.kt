package app.bawk.voice.service

import android.accessibilityservice.AccessibilityService
import android.graphics.PixelFormat
import android.graphics.Rect
import android.view.Gravity
import android.view.WindowManager
import android.view.WindowManager.LayoutParams
import app.bawk.voice.core.Settings
import app.bawk.voice.data.Store
import kotlin.math.roundToInt

interface BubbleActions {
    fun start(held: Boolean)
    fun finish()
    fun cancel()
    fun retry(id: Long)
    fun dismiss()
    fun undo()
    fun lengthen()
    fun snooze()
}

/** Owns the bubble's window: where it is, how big it is, and whether it shows. */
class Bubble(
    private val service: AccessibilityService,
    private val store: Store,
    private val textBox: () -> Rect?,
    private val actions: BubbleActions,
) : BubbleView.Host {
    private val windows = service.getSystemService(WindowManager::class.java)
    private val view = BubbleView(service, this)
    private val preview = PreviewView(service)
    private val previewLayout = overlay().apply {
        flags = flags or LayoutParams.FLAG_NOT_TOUCHABLE
        title = "Bawk words"
    }
    private var previewing = false
    private var keepOff: Rect? = null
    private val snoozeTarget = SnoozeTarget(service)
    private val layout = overlay()
    private val snoozeLayout = overlay().apply { flags = flags or LayoutParams.FLAG_NOT_TOUCHABLE }
    private var shown = false
    private var keyboardTop: Int? = null
    private var fractionX = 1f
    private var fractionY = 0.45f
    private var dragging = false

    private fun overlay() = LayoutParams(
        LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT,
        LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
        LayoutParams.FLAG_NOT_FOCUSABLE or LayoutParams.FLAG_NOT_TOUCH_MODAL or LayoutParams.FLAG_LAYOUT_IN_SCREEN,
        PixelFormat.TRANSLUCENT,
    ).apply { gravity = Gravity.TOP or Gravity.START }

    fun place(settings: Settings, keyboardTop: Int?) {
        this.keyboardTop = keyboardTop
        view.configure(settings.bubbleScale, settings.bubbleOpacity)
        if (!dragging) {
            fractionX = settings.bubbleX
            fractionY = settings.bubbleY
        }
        settle()
    }

    fun show(wanted: Boolean) {
        if (wanted == shown) return
        shown = wanted
        if (wanted) {
            view.wake()
            position()
            windows.addView(view, layout)
        } else {
            endDrag()
            words("")
            windows.removeViewImmediate(view)
        }
    }

    fun render(state: DictationState) {
        view.render(state)
        if (state !is DictationState.Recording) words("")
        if (state != DictationState.Idle) show(true)
        settle()
    }

    /** Shows what was heard so far, next to the bubble. An empty text takes it away. */
    fun words(text: String) {
        if (text.isEmpty() || !shown) {
            if (previewing) windows.removeViewImmediate(preview)
            previewing = false
            return
        }
        if (!previewing) {
            previewing = true
            keepOff = textBox()
            besideBubble()
            windows.addView(preview, previewLayout)
        }
        preview.show(text)
    }

    /** Above the bubble or under it, wherever less of the text field is covered. */
    private fun besideBubble() {
        val area = windows.currentWindowMetrics.bounds
        previewLayout.width = preview.wantedWidth(area.width() - 2 * view.edge)
        previewLayout.height = preview.wantedHeight
        val roomX = area.width() - previewLayout.width
        previewLayout.x = (layout.x + (layout.width - previewLayout.width) / 2).coerceIn(minOf(view.edge, roomX), maxOf(view.edge, roomX - view.edge))
        previewLayout.y = freeTop(
            above = layout.y - previewLayout.height - view.edge,
            below = layout.y + layout.height + view.edge,
            height = previewLayout.height,
            room = view.edge * 4..(keyboardTop ?: area.height()),
            field = keepOff?.let { it.top..it.bottom },
        )
    }

    fun level(value: Float) = view.level(value)

    fun remove() {
        show(false)
    }

    private fun settle() {
        if (!shown) return
        position()
        windows.updateViewLayout(view, layout)
        if (previewing) {
            besideBubble()
            windows.updateViewLayout(preview, previewLayout)
        }
    }

    private fun position() {
        val area = windows.currentWindowMetrics.bounds
        layout.width = view.wantedWidth
        layout.height = view.wantedHeight
        val bottom = minOf(area.height() - view.edge, (keyboardTop ?: area.height()) - view.edge)
        val roomX = (area.width() - layout.width).coerceAtLeast(0)
        val roomY = (bottom - layout.height).coerceAtLeast(0)
        layout.x = (fractionX * roomX).roundToInt()
        layout.y = (fractionY * area.height()).roundToInt().coerceIn(minOf(view.edge * 4, roomY), roomY)
    }

    override fun onTap() = actions.start(held = false)
    override fun onHold() = actions.start(held = true)
    override fun onFinish() = actions.finish()
    override fun onCancel() = actions.cancel()
    override fun onRetry(id: Long) = actions.retry(id)
    override fun onDismiss() = actions.dismiss()
    override fun onUndo() = actions.undo()
    override fun onLengthen() = actions.lengthen()

    override fun onDrag(centerX: Float, centerY: Float) {
        val area = windows.currentWindowMetrics.bounds
        if (!dragging) {
            dragging = true
            snoozeLayout.width = snoozeTarget.wantedWidth
            snoozeLayout.height = snoozeTarget.wantedHeight
            snoozeLayout.x = (area.width() - snoozeLayout.width) / 2
            snoozeLayout.y = area.height() - snoozeLayout.height - view.edge * 6
            windows.addView(snoozeTarget, snoozeLayout)
        }
        layout.x = (centerX - layout.width / 2).roundToInt().coerceIn(0, (area.width() - layout.width).coerceAtLeast(0))
        layout.y = (centerY - layout.height / 2).roundToInt().coerceIn(0, (area.height() - layout.height).coerceAtLeast(0))
        snoozeTarget.over = overSnooze(centerY)
        if (shown) windows.updateViewLayout(view, layout)
    }

    override fun onDrop(centerX: Float, centerY: Float) {
        if (!dragging) return
        endDrag()
        if (overSnooze(centerY)) {
            actions.snooze()
            return
        }
        val area = windows.currentWindowMetrics.bounds
        // The bubble rests on the nearer side, so it never sits over the text.
        fractionX = if (centerX < area.width() / 2f) 0f else 1f
        fractionY = (layout.y.toFloat() / area.height()).coerceIn(0f, 1f)
        val (x, y) = fractionX to fractionY
        store.change { it.copy(bubbleX = x, bubbleY = y) }
        settle()
    }

    private fun overSnooze(centerY: Float): Boolean = centerY >= snoozeLayout.y

    private fun endDrag() {
        if (!dragging) return
        dragging = false
        windows.removeViewImmediate(snoozeTarget)
    }
}

/** The better of two places for something [height] tall, inside [room]. [above] wins when both are as good. */
internal fun freeTop(above: Int, below: Int, height: Int, room: IntRange, field: IntRange?): Int {
    fun covered(top: Int) = if (field == null) 0 else (minOf(top + height, field.last) - maxOf(top, field.first)).coerceAtLeast(0)
    return listOf(above, below).filter { it >= room.first && it + height <= room.last }.minByOrNull(::covered)
        ?: if (above >= room.first) above else below
}
