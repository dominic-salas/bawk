package app.bawk.voice

import android.app.ActivityManager
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.SystemClock
import android.view.View
import android.view.ViewGroup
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
import app.bawk.voice.service.PreviewView
import app.bawk.voice.ui.BawkTheme
import app.bawk.voice.ui.Main
import app.bawk.voice.ui.Tab
import java.io.File
import java.time.Duration
import org.junit.Assert.assertEquals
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
        val context = RuntimeEnvironment.getApplication()
        val memory = ActivityManager.MemoryInfo().apply { totalMem = 8_000_000_000 }
        shadowOf(context.getSystemService(ActivityManager::class.java)).setMemoryInfo(memory)
        val store = context.store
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

    @Test fun `the preview shows the last two lines of what was said`() {
        val activity = Robolectric.buildActivity(ComponentActivity::class.java).setup().get()
        val view = PreviewView(activity)
        val width = view.wantedWidth(view.resources.displayMetrics.widthPixels)
        activity.setContentView(view, ViewGroup.LayoutParams(width, view.wantedHeight))
        fun wait(millis: Long) = shadowOf(android.os.Looper.getMainLooper()).idleFor(Duration.ofMillis(millis))
        wait(100)
        val said = "I just got off the phone with the landlord and he said the heating should be fixed by Thursday, but honestly I don't believe him."
        view.show("I just got")
        assertEquals("one word at a time", "I", view.visible.trim())
        wait(3000)
        assertEquals("I just got", view.visible)
        save("preview-start", view, width, view.wantedHeight)
        val lines = mutableSetOf<String>()
        for (end in said.indices.filter { said[it] == ' ' && it > 10 } + said.length) {
            view.show(said.substring(0, end))
            wait(1000)
            assertTrue("${view.visible} ends ${said.substring(0, end)}", said.substring(0, end).endsWith(view.visible) && view.visible.isNotEmpty())
            lines += view.visible.take(8)
        }
        assertTrue("lines leave whole: $lines", lines.size in 2..5)
        save("preview-end", view, width, view.wantedHeight)
        view.show("Something else")
        wait(1000)
        assertEquals("Something else", view.visible)
    }
}
