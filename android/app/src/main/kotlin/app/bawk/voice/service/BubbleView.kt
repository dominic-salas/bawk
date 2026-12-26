package app.bawk.voice.service

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.os.SystemClock
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import app.bawk.voice.R
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.hypot
import kotlin.math.min
import kotlin.math.sin

// The bubble sits on top of other apps, so it is dark in both themes. Red means it is listening.
private const val GROUND = 0xFF1B1B1B.toInt()
private const val RIM = 0xFF454545.toInt()
private const val DIM = 0xFF454545.toInt()
private const val BRIGHT = 0xFFF2F2F0.toInt()
private const val ON_BRIGHT = 0xFF121212.toInt()
private const val WARNING = 0xFFEF8773.toInt()
private const val PANEL_CORNER = 4
private const val CONTROL_CORNER = 3
internal const val LIVE = 0xFFFF4D38.toInt()

/** Draws the bubble in each of its states and turns touches into actions. */
@SuppressLint("ViewConstructor")
class BubbleView(context: Context, private val host: Host) : View(context) {
    interface Host {
        fun onTap()
        fun onHold()
        fun onFinish()
        fun onCancel()
        fun onRetry(id: Long)
        fun onDismiss()
        fun onUndo()
        fun onLengthen()
        fun onDrag(centerX: Float, centerY: Float)
        fun onDrop(centerX: Float, centerY: Float)
    }

    private val dp = resources.displayMetrics.density
    private val slop = ViewConfiguration.get(context).scaledTouchSlop
    private val shape = RectF()
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    private val words = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = resources.getFont(R.font.sofia_sans)
        textSize = 16 * resources.displayMetrics.scaledDensityCompat()
        color = BRIGHT
    }
    private val digits = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = resources.getFont(R.font.martian_mono)
        textSize = 12 * resources.displayMetrics.scaledDensityCompat()
        color = BRIGHT
        textAlign = Paint.Align.RIGHT
        fontFeatureSettings = "tnum"
    }

    private var state: DictationState = DictationState.Idle
    private var scale = 1f
    private var restOpacity = 0.7f
    private var resting = false
    private val levels = FloatArray(COLUMNS)

    val edge: Int = (6 * dp).toInt()

    private var downX = 0f
    private var downY = 0f
    private var moved = false
    private var holding = false
    private var slidAway = false

    private val rest = Runnable {
        resting = true
        invalidate()
    }
    private val hold = Runnable {
        holding = true
        slidAway = false
        performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
        host.onHold()
    }

    init {
        contentDescription = "Bawk"
        isClickable = true
    }

    val wantedWidth: Int
        get() = when (val now = state) {
            DictationState.Idle -> circle()
            is DictationState.Recording, DictationState.Working -> (PILL_WIDTH * dp).toInt()
            is DictationState.Done -> (PILL_HEIGHT * dp + undoWidth() + if (now.canLengthen) lengthenWidth() else 0f).toInt()
            is DictationState.Notice -> notice(now).width + (40 * dp).toInt()
        }
    val wantedHeight: Int
        get() = when (val now = state) {
            DictationState.Idle -> circle()
            is DictationState.Notice -> maxOf((PILL_HEIGHT * dp).toInt(), notice(now).height + (24 * dp).toInt())
            else -> (PILL_HEIGHT * dp).toInt()
        }

    /** The message, on more than one line when the screen is too narrow for it. */
    private fun notice(now: DictationState.Notice): StaticLayout {
        words.textAlign = Paint.Align.LEFT
        val text = label(now)
        val widest = resources.displayMetrics.widthPixels - 4 * edge - (40 * dp).toInt()
        return StaticLayout.Builder.obtain(text, 0, text.length, words, min(widest, ceil(words.measureText(text)).toInt()))
            .setAlignment(Layout.Alignment.ALIGN_CENTER)
            .build()
    }

    private fun undoWidth() = words.measureText(UNDO) + 32 * dp
    private fun lengthenWidth() = words.measureText(LENGTHEN) + 32 * dp

    private fun circle(): Int = (maxOf(48f, 52 * scale) * dp).toInt()

    private fun label(notice: DictationState.Notice) = if (notice.retryId == null) notice.text else "${notice.text}\u00A0\u00A0·\u00A0\u00A0Retry"

    fun configure(scale: Float, restOpacity: Float) {
        this.scale = scale
        this.restOpacity = restOpacity
        invalidate()
    }

    fun render(next: DictationState) {
        if (next is DictationState.Recording) {
            levels.fill(0f)
            if (!next.held) performHapticFeedback(HapticFeedbackConstants.CONTEXT_CLICK)
        }
        state = next
        contentDescription = when (next) {
            DictationState.Idle -> "Bawk"
            is DictationState.Recording -> "Listening. Tap the right side to insert, the left side to cancel"
            DictationState.Working -> "Writing"
            is DictationState.Done -> "Typed. Undo, or tap the dots to talk again"
            is DictationState.Notice -> label(next)
        }
        wake()
    }

    /** Full size now, small and faint again after a few seconds without a touch. */
    fun wake() {
        resting = false
        removeCallbacks(rest)
        if (state == DictationState.Idle) postDelayed(rest, REST_MS)
        invalidate()
    }

    fun level(value: Float) {
        levels.copyInto(levels, 0, 1)
        levels[COLUMNS - 1] = value
        invalidate()
    }

    override fun onDetachedFromWindow() {
        removeCallbacks(rest)
        removeCallbacks(hold)
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        val faint = resting && state == DictationState.Idle
        val alpha = if (faint) restOpacity else 1f
        val saved = canvas.saveLayerAlpha(0f, 0f, width.toFloat(), height.toFloat(), (alpha * 255).toInt())
        when (val now = state) {
            DictationState.Idle -> drawIdle(canvas, if (faint) 0.72f else 1f)
            is DictationState.Recording -> drawRecording(canvas, now)
            DictationState.Working -> drawWorking(canvas)
            is DictationState.Done -> drawDone(canvas, now)
            is DictationState.Notice -> drawNotice(canvas, now)
        }
        canvas.restoreToCount(saved)
    }

    private fun ground(canvas: Canvas, inset: Float = dp) {
        shape.set(inset, inset, width - inset, height - inset)
        val round = PANEL_CORNER * dp
        fill.color = GROUND
        canvas.drawRoundRect(shape, round, round, fill)
        line.color = RIM
        line.strokeWidth = dp
        canvas.drawRoundRect(shape, round, round, line)
    }

    private fun drawIdle(canvas: Canvas, size: Float) {
        val full = min(width.toFloat(), 52 * scale * dp)
        val drawn = full * size
        ground(canvas, (width - drawn) / 2 + dp)
        drawMark(canvas, width / 2f, drawn / 9.5f)
    }

    private fun drawMark(canvas: Canvas, middle: Float, step: Float) {
        fill.color = BRIGHT
        for ((column, count) in MARK.withIndex()) {
            for (row in 0 until count) {
                val x = middle + (column - MARK.size / 2) * step
                canvas.drawCircle(x, height / 2f + (row - (count - 1) / 2f) * step, step * 0.34f, fill)
            }
        }
    }

    /** The dots to talk again, then what can still be changed about the text. */
    private fun drawDone(canvas: Canvas, now: DictationState.Done) {
        ground(canvas)
        drawMark(canvas, height / 2f, 5f * dp)
        words.textAlign = Paint.Align.LEFT
        var left = height.toFloat()
        for (text in listOfNotNull(UNDO, LENGTHEN.takeIf { now.canLengthen })) {
            line.color = RIM
            line.strokeWidth = dp
            canvas.drawLine(left, 12 * dp, left, height - 12 * dp, line)
            drawWords(canvas, text, left + 16 * dp, height / 2f)
            left += words.measureText(text) + 32 * dp
        }
    }

    private fun drawRecording(canvas: Canvas, now: DictationState.Recording) {
        ground(canvas)
        val middle = height / 2f
        val seconds = ((SystemClock.elapsedRealtime() - now.startedAt) / 1000).toInt()
        if (now.held) {
            words.textAlign = Paint.Align.LEFT
            val hint = if (slidAway) "Let go to cancel" else "Let go to insert"
            drawWords(canvas, hint, 20 * dp, middle)
            drawMeter(canvas, 140 * dp, width - 60 * dp, LIVE) { levels[it] }
        } else {
            drawButton(canvas, height / 2f, filled = false)
            val reach = 5 * dp
            line.color = BRIGHT
            line.strokeWidth = 2 * dp
            val x = height / 2f
            canvas.drawLine(x - reach, middle - reach, x + reach, middle + reach, line)
            canvas.drawLine(x - reach, middle + reach, x + reach, middle - reach, line)

            val end = width - height / 2f
            drawButton(canvas, end, filled = true)
            line.color = ON_BRIGHT
            line.strokeWidth = 2.5f * dp
            canvas.drawLine(end - 6 * dp, middle, end - 1.5f * dp, middle + 5 * dp, line)
            canvas.drawLine(end - 1.5f * dp, middle + 5 * dp, end + 7 * dp, middle - 5 * dp, line)
            drawMeter(canvas, height + 2 * dp, width - height - 40 * dp, LIVE) { levels[it] }
        }
        digits.color = if (seconds >= WARN_SECONDS) WARNING else BRIGHT
        val right = if (now.held) width - 18 * dp else width - height - 2 * dp
        val clock = "%d:%02d".format(seconds / 60, seconds % 60)
        canvas.drawText(clock, right, middle - (digits.ascent() + digits.descent()) / 2, digits)
    }

    private fun drawButton(canvas: Canvas, x: Float, filled: Boolean) {
        fill.color = if (filled) BRIGHT else DIM
        val reach = height / 2f - 7 * dp
        canvas.drawRoundRect(x - reach, height / 2f - reach, x + reach, height / 2f + reach, CONTROL_CORNER * dp, CONTROL_CORNER * dp, fill)
    }

    private fun drawWorking(canvas: Canvas) {
        ground(canvas)
        val phase = SystemClock.elapsedRealtime() / 140f
        drawMeter(canvas, 24 * dp, width - 24 * dp, BRIGHT) { 0.35f + 0.3f * sin(phase - it * 0.55f) }
        postInvalidateOnAnimation()
    }

    /** The voice level as rows of dots, lit from the middle out. */
    private fun drawMeter(canvas: Canvas, left: Float, right: Float, color: Int, level: (Int) -> Float) {
        val step = 5.5f * dp
        val columns = min(COLUMNS, ((right - left) / step).toInt())
        val start = left + ((right - left) - (columns - 1) * step) / 2
        for (column in 0 until columns) {
            val lit = level(COLUMNS - columns + column) * (ROWS / 2 + 1)
            for (row in 0 until ROWS) {
                fill.color = if (abs(row - ROWS / 2) < lit) color else DIM
                canvas.drawCircle(start + column * step, height / 2f + (row - ROWS / 2) * step, 1.7f * dp, fill)
            }
        }
    }

    private fun drawNotice(canvas: Canvas, now: DictationState.Notice) {
        ground(canvas)
        val text = notice(now)
        canvas.save()
        canvas.translate((width - text.width) / 2f, (height - text.height) / 2f)
        text.draw(canvas)
        canvas.restore()
    }

    private fun drawWords(canvas: Canvas, text: String, x: Float, middle: Float) {
        canvas.drawText(text, x, middle - (words.ascent() + words.descent()) / 2, words)
    }

    override fun performClick(): Boolean {
        super.performClick()
        when (val now = state) {
            DictationState.Idle -> host.onTap()
            is DictationState.Recording -> host.onFinish()
            DictationState.Working -> Unit
            is DictationState.Done -> host.onTap()
            is DictationState.Notice -> now.retryId?.let(host::onRetry) ?: host.onDismiss()
        }
        return true
    }

    @SuppressLint("ClickableViewAccessibility") // Plain taps go through performClick.
    override fun onTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                downX = event.rawX
                downY = event.rawY
                moved = false
                holding = false
                wake()
                removeCallbacks(rest)
                if (state == DictationState.Idle || (state is DictationState.Done && event.x < height)) postDelayed(hold, HOLD_MS)
            }
            MotionEvent.ACTION_MOVE -> {
                val distance = hypot(event.rawX - downX, event.rawY - downY)
                if (holding) {
                    slidAway = distance > SLIDE_AWAY * dp
                    invalidate()
                } else if (moved || distance > slop) {
                    moved = true
                    removeCallbacks(hold)
                    if (state == DictationState.Idle) host.onDrag(event.rawX, event.rawY)
                }
            }
            MotionEvent.ACTION_UP -> {
                removeCallbacks(hold)
                when {
                    holding -> if (slidAway) host.onCancel() else host.onFinish()
                    moved -> host.onDrop(event.rawX, event.rawY)
                    state is DictationState.Recording && event.x < height -> host.onCancel()
                    // The meter in the middle is not a button, so a stray touch ends nothing.
                    state is DictationState.Recording && event.x < width - height -> Unit
                    state is DictationState.Done && event.x >= height ->
                        if (event.x < height + undoWidth() || !(state as DictationState.Done).canLengthen) host.onUndo() else host.onLengthen()
                    else -> performClick()
                }
                holding = false
                wake()
            }
            MotionEvent.ACTION_CANCEL -> {
                removeCallbacks(hold)
                if (holding) host.onFinish()
                if (moved) host.onDrop(event.rawX, event.rawY)
                holding = false
                wake()
            }
        }
        return true
    }

    private companion object {
        const val UNDO = "Undo"
        const val LENGTHEN = "Full words"
        const val PILL_WIDTH = 252
        const val PILL_HEIGHT = 56
        const val COLUMNS = 34
        const val ROWS = 5
        const val REST_MS = 4_000L
        const val HOLD_MS = 280L
        const val SLIDE_AWAY = 96
        const val WARN_SECONDS = 270
        val MARK = intArrayOf(2, 5, 3, 4, 1)
    }
}

/** Where the bubble is dropped to hide it for an hour. */
@SuppressLint("ViewConstructor")
class SnoozeTarget(context: Context) : View(context) {
    private val dp = resources.displayMetrics.density
    private val text = "Drop here to hide for 1 hour"
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val words = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = resources.getFont(R.font.sofia_sans)
        textSize = 16 * resources.displayMetrics.scaledDensityCompat()
        textAlign = Paint.Align.CENTER
    }

    var over = false
        set(value) {
            if (field != value) {
                field = value
                if (value) performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
                invalidate()
            }
        }

    val wantedWidth: Int get() = ceil(words.measureText(text) + 48 * dp).toInt()
    val wantedHeight: Int get() = (52 * dp).toInt()

    override fun onDraw(canvas: Canvas) {
        fill.color = if (over) BRIGHT else GROUND
        val round = PANEL_CORNER * dp
        canvas.drawRoundRect(0f, 0f, width.toFloat(), height.toFloat(), round, round, fill)
        words.color = if (over) ON_BRIGHT else BRIGHT
        canvas.drawText(text, width / 2f, height / 2f - (words.ascent() + words.descent()) / 2, words)
    }
}

private fun android.util.DisplayMetrics.scaledDensityCompat(): Float =
    android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP, 1f, this)
