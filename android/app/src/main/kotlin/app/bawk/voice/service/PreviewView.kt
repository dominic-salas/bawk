package app.bawk.voice.service

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.text.LineBreaker
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.util.TypedValue
import android.view.View
import app.bawk.voice.R
import kotlin.math.ceil

/** The words that were heard so far, in two see-through lines. Touches go to the app under it. */
@SuppressLint("ViewConstructor")
class PreviewView(context: Context) : View(context) {
    private val dp = resources.displayMetrics.density
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = GROUND }
    private val words = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = resources.getFont(R.font.sofia_sans)
        textSize = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 16f, resources.displayMetrics)
        color = TEXT
    }
    private var heard = ""
    private var shown = 0
    private var from = 0
    private var lines: StaticLayout? = null
    private val more = Runnable { reveal() }

    init {
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
    }

    fun wantedWidth(room: Int): Int = minOf(room, (WIDTH * dp).toInt())
    internal val visible: String get() = heard.substring(from, shown)
    val wantedHeight: Int get() = ceil(LINES * (words.fontMetrics.bottom - words.fontMetrics.top) + 2 * PAD_Y * dp).toInt()

    /** All words so far. They arrive a few at a time, and appear one after another. */
    fun show(text: String) {
        if (!text.startsWith(heard.take(shown))) {
            shown = 0
            from = 0
        }
        heard = text
        removeCallbacks(more)
        reveal()
    }

    fun clear() {
        removeCallbacks(more)
        heard = ""
        shown = 0
        from = 0
        lines = null
    }

    private fun reveal() {
        val left = heard.substring(shown).count { it == ' ' } + 1
        repeat((left + CATCH_UP - 1) / CATCH_UP) {
            shown = heard.indexOf(' ', shown + 1).takeIf { shown < heard.length && it > 0 } ?: heard.length
        }
        lay()
        if (shown < heard.length) postDelayed(more, WORD_MS)
    }

    /** Whole lines leave at the top, so that the words that stay don't move sideways. */
    private fun lay() {
        val room = width - (2 * PAD_X * dp).toInt()
        if (room <= 0) return
        var layout = layout(room)
        if (layout.lineCount > LINES) {
            from = layout.getLineStart(layout.lineCount - LINES)
            layout = layout(room)
        }
        lines = layout
        invalidate()
    }

    private fun layout(room: Int): StaticLayout = StaticLayout.Builder.obtain(heard, from, shown, words, room)
        .setBreakStrategy(LineBreaker.BREAK_STRATEGY_SIMPLE)
        .setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE)
        .build()

    override fun onSizeChanged(width: Int, height: Int, oldWidth: Int, oldHeight: Int) {
        if (width == oldWidth) return
        from = 0
        lay()
    }

    override fun onDetachedFromWindow() {
        clear()
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        val text = lines ?: return
        val top = (height - text.height) / 2f
        val corner = 4 * dp
        canvas.drawRoundRect(0f, minOf(0f, top), width.toFloat(), height.toFloat(), corner, corner, fill)
        canvas.save()
        canvas.translate(PAD_X * dp, top)
        text.draw(canvas)
        canvas.restore()
    }

    private companion object {
        const val GROUND = 0xD91B1B1B.toInt()
        const val TEXT = 0xFFF2F2F0.toInt()
        const val WIDTH = 340
        const val PAD_X = 14
        const val PAD_Y = 8
        const val LINES = 2
        const val WORD_MS = 70L
        const val CATCH_UP = 8
    }
}
