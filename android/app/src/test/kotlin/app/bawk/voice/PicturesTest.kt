package app.bawk.voice

import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.SystemClock
import android.view.View
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import app.bawk.voice.core.AppRule
import app.bawk.voice.core.HistoryEntry
import app.bawk.voice.core.Snippet
import app.bawk.voice.core.Style
import app.bawk.voice.core.Suggestion
import app.bawk.voice.core.Term
import app.bawk.voice.service.BubbleView
import app.bawk.voice.service.DictationState
import app.bawk.voice.ui.BawkTheme
import app.bawk.voice.ui.Main
import app.bawk.voice.ui.Tab
import java.io.File
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Draws every screen and bubble state, so a crash or a blank page fails the build. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(qualifiers = "w411dp-h891dp-420dpi")
class PicturesTest {
    private val out = File("build/pictures").apply { mkdirs() }

    private fun save(name: String, view: View, width: Int, height: Int) {
        view.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY))
        view.layout(0, 0, width, height)
        val picture = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        view.draw(Canvas(picture))
        val pixels = IntArray(width * height).also { picture.getPixels(it, 0, width, 0, 0, width, height) }
        assertTrue("$name is blank", pixels.distinct().size > 5)
        File(out, "$name.png").outputStream().use { picture.compress(Bitmap.CompressFormat.PNG, 90, it) }
    }

    private fun screens(suffix: String) {
        val store = RuntimeEnvironment.getApplication().store
        store.change {
            it.withTerm(Term("Kathryn", listOf("Catherine"))).withSnippet(Snippet("my home address", "12 Example St\nSpringfield"))
                .suggest(listOf(Suggestion("pod press", "PodPress")))
                .copy(apps = mapOf("com.example.chat" to AppRule(style = Style.VERY_CASUAL)))
        }
        store.remember(HistoryEntry(System.currentTimeMillis() - 60_000, "com.whatsapp", "Coffee at 3", "um coffee at 2 actually 3"))
        for (tab in Tab.entries) {
            val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
            activity.setContent { BawkTheme { Main(store, tab) } }
            shadowOf(android.os.Looper.getMainLooper()).idle()
            val root = activity.window.decorView
            save("${tab.name.lowercase()}$suffix", root, root.width, root.height)
        }
    }

    @Test fun light() = screens("")

    @Test @Config(qualifiers = "+night") fun dark() = screens("-dark")

    @Test fun bubble() {
        val host = object : BubbleView.Host {
            override fun onTap() = Unit
            override fun onHold() = Unit
            override fun onFinish() = Unit
            override fun onCancel() = Unit
            override fun onRetry(id: Long) = Unit
            override fun onDismiss() = Unit
            override fun onUndo() = Unit
            override fun onLengthen() = Unit
            override fun onDrag(centerX: Float, centerY: Float) = Unit
            override fun onDrop(centerX: Float, centerY: Float) = Unit
        }
        val states = mapOf(
            "idle" to DictationState.Idle,
            "recording" to DictationState.Recording(SystemClock.elapsedRealtime(), held = false),
            "held" to DictationState.Recording(SystemClock.elapsedRealtime(), held = true),
            "done" to DictationState.Done(canLengthen = true),
            "working" to DictationState.Working,
            "long" to DictationState.Notice("Download the speech model in the Bawk app. ".repeat(3), 1),
            "retry" to DictationState.Notice("The phone could not read the speech", 1),
        )
        for ((name, state) in states) {
            val view = BubbleView(RuntimeEnvironment.getApplication(), host)
            view.render(state)
            repeat(34) { view.level(((it * 7) % 10) / 10f) }
            val phone = view.resources.displayMetrics.widthPixels
            assertTrue("$name is wider than the phone", view.wantedWidth < phone)
            save("bubble-$name", view, view.wantedWidth, view.wantedHeight)
        }
    }
}
