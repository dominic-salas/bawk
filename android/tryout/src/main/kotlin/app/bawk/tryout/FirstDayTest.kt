package app.bawk.tryout

import android.Manifest
import android.annotation.SuppressLint
import android.app.UiAutomation
import android.graphics.Rect
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.BySelector
import androidx.test.uiautomator.Configurator
import androidx.test.uiautomator.Direction
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.UiObject2
import androidx.test.uiautomator.Until
import java.util.regex.Pattern
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.FixMethodOrder
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.MethodSorters

/**
 * A new person's first day with the app: set it up, download the real speech model, and dictate.
 * The microphone has to hear the sentence of try.sh again and again.
 */
@RunWith(AndroidJUnit4::class)
@FixMethodOrder(MethodSorters.NAME_ASCENDING)
class FirstDayTest {
    private lateinit var device: UiDevice

    @Before
    fun connect() {
        // By default a test like this one turns every accessibility service off, and Bawk is one.
        Configurator.getInstance().uiAutomationFlags = UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES
        device = UiDevice.getInstance(InstrumentationRegistry.getInstrumentation())
        device.wakeUp()
    }

    @Test
    fun a_setUp() {
        openBawk()
        find(By.text("Finish setup"))
        picture("1-first-start")

        find(By.text("Allow")).click()
        find(By.text("While using the app"))
        settle()
        find(By.text("While using the app")).click()
        if (Build.VERSION.SDK_INT >= 33) find(By.text("Allow").pkg(Pattern.compile(".*permissioncontroller"))).click()

        find(By.text("Get")).click()
        find(By.textStartsWith("Download, ")).click()
        assertNotNull("The download never started", device.wait(Until.findObject(By.textContains("Downloading")), SOON))
        picture("2-downloading")
        assertNotNull("The model never got ready", device.wait(Until.findObject(By.textStartsWith("Ready.")), DOWNLOAD))
        picture("3-model-ready")

        shell("settings put secure enabled_accessibility_services $BAWK/$BAWK.service.BawkService")
        shell("settings put secure accessibility_enabled 1")
        find(By.text("Home")).click()
        find(By.text("Keep Bawk running"))
        assertNull("Setup is not finished", device.wait(Until.findObject(By.text("Finish setup")), 3_000))
        picture("4-set-up")
    }

    @Test
    fun b_dictateIntoAnotherApp() {
        openBoxes()
        assumeTrue("The simulated microphone gives no sound to any app", loudest() > QUIET)
        find(By.desc(BoxesActivity.NOTE)).click()
        val before = System.currentTimeMillis()
        dictate("5-other-app")
        Log.i(TAG, "Dictation finished ${System.currentTimeMillis() - before} ms after the first tap")
        val typed = textOf(BoxesActivity.NOTE)
        Log.i(TAG, "Typed into another app: $typed")
        assertSaid(typed)

        undo()
        assertTrue("Undo left: ${textOf(BoxesActivity.NOTE)}", waitFor { textOf(BoxesActivity.NOTE).isEmpty() })
    }

    @Test
    fun c_stayAwayFromSecrets() {
        openBoxes()
        for (name in listOf(BoxesActivity.PASSWORD, BoxesActivity.PIN)) {
            find(By.desc(BoxesActivity.NOTE)).click()
            find(IDLE)
            find(By.desc(name)).click()
            assertTrue("The bubble shows on: $name", device.wait(Until.gone(IDLE), SOON))
            Thread.sleep(1_500)
            assertNull("The bubble came back on: $name", device.findObject(IDLE))
            picture("6-" + name.lowercase().replace(' ', '-'))
        }
    }

    @Test
    fun d_dictateIntoBawkItself() {
        openBawk()
        val hint = "Tap here, then tap the bubble"
        scrollTo(By.desc(hint)).click()
        assumeTrue("The simulated microphone gives no sound to any app", loudest() > QUIET)
        dictate("7-try-it")
        val box = By.pkg(BAWK).clazz("android.widget.EditText")
        waitFor { !find(box).text.isNullOrEmpty() }
        assertSaid(find(box).text.orEmpty())
        device.pressBack()
    }

    @Test
    fun e_everyPage() {
        for (night in listOf("yes", "no")) {
            shell("cmd uimode night $night")
            Thread.sleep(2_000)
            openBawk()
            for (page in listOf("Home", "Tone", "Words", "History", "Settings")) {
                tab(page)
                Thread.sleep(800)
                picture("page-${page.lowercase()}-${if (night == "yes") "dark" else "light"}")
            }
        }
        tab("History")
        if (loudest > QUIET) assertNotNull("History is empty", device.wait(Until.findObject(By.textContains("old portrait")), SOON))
    }

    private fun openBawk() {
        shell("am start -W -n $BAWK/.ui.MainActivity")
        find(By.pkg(BAWK).text("Settings"))
        settle()
    }

    private fun openBoxes() {
        shell("am start -W -n app.bawk.tryout/.BoxesActivity")
        find(By.desc(BoxesActivity.NOTE))
        settle()
    }

    /** A tap during the change from one app to another is lost. */
    private fun settle() {
        device.waitForIdle()
        Thread.sleep(1_500)
    }

    private fun tab(name: String) {
        val tabs = device.findObjects(By.pkg(BAWK).text(name))
        tabs.maxByOrNull { it.visibleBounds.centerY() }?.click()
    }

    /** What this app itself hears from the microphone, in the time that one whole sentence takes. */
    @SuppressLint("MissingPermission")
    private fun loudest(): Int {
        if (loudest >= 0) return loudest
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        instrumentation.uiAutomation.grantRuntimePermission(instrumentation.context.packageName, Manifest.permission.RECORD_AUDIO)
        val sound = ShortArray(RATE / 10)
        val microphone = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, RATE * 2,
        )
        try {
            microphone.startRecording()
            repeat(100) {
                val count = microphone.read(sound, 0, sound.size)
                for (n in 0 until count) loudest = maxOf(loudest, abs(sound[n].toInt()))
            }
        } finally {
            microphone.release()
        }
        Log.i(TAG, "The loudest sound at the microphone: $loudest of 32767")
        return loudest
    }

    /** Records long enough for one whole sentence, whenever it began. */
    private fun dictate(name: String) {
        find(IDLE).click()
        val pill = find(By.descStartsWith("Listening"))
        Thread.sleep(LISTEN)
        picture("$name-listening")
        assertTrue("The words don't show while someone talks", "Bawk words" in shell("dumpsys window windows"))
        val area = pill.visibleBounds
        device.click(area.right - area.height() / 2, area.centerY())
        Log.i(TAG, "Microphone: " + shell("dumpsys audio").lines().filter { "silenced" in it || "source client" in it }.takeLast(4))
        val said = mutableListOf<String>()
        val until = System.currentTimeMillis() + WRITE
        while (System.currentTimeMillis() < until) {
            val says = bubbleSays()
            if (says != said.lastOrNull()) said += says
            if (says.startsWith("Typed.")) return picture("$name-typed")
            if (says == "Bawk") break
            Thread.sleep(100)
        }
        picture("$name-failed")
        throw AssertionError("It did not type. The bubble said: $said")
    }

    private fun undo() {
        val area: Rect = find(By.descStartsWith("Typed.")).visibleBounds
        device.click(area.left + area.height() + area.height() / 2, area.centerY())
    }

    /** The bubble is a view without a name, unlike the parts of the app's own pages. */
    private fun bubbleSays(): String =
        device.findObject(By.pkg(BAWK).clazz("android.view.View").desc(BUBBLE))?.contentDescription.orEmpty()

    private fun textOf(box: String): String {
        val text = find(By.desc(box)).text.orEmpty()
        return if (text == box) "" else text
    }

    private fun assertSaid(text: String) {
        val plain = text.lowercase()
        for (part in listOf("turning away", "very like the old portrait")) assertTrue("“$part” is not in: $text", part in plain)
        assertEquals("It starts with a capital: $text", text.first().uppercaseChar(), text.first())
    }

    private fun find(what: BySelector): UiObject2 = device.wait(Until.findObject(what), SOON) ?: run {
        picture("not-found")
        Log.i(TAG, "On the screen: " + device.findObjects(By.textContains("")).mapNotNull { it.text })
        Log.i(TAG, "With the cursor: " + device.findObjects(By.focused(true)).map { "${it.applicationPackage} ${it.className} ${it.contentDescription}" })
        Log.i(TAG, "Keyboard: " + shell("dumpsys input_method").lines().filter { "mInputShown" in it || "mCurClient" in it || "packageName=" in it })
        throw AssertionError("Not on the screen: $what")
    }

    private fun scrollTo(what: BySelector): UiObject2 {
        val list = find(By.scrollable(true))
        repeat(8) {
            device.findObject(what)?.let { return it }
            list.scroll(Direction.DOWN, 0.5f)
        }
        return find(what)
    }

    private fun waitFor(met: () -> Boolean): Boolean {
        repeat(20) {
            if (met()) return true
            Thread.sleep(250)
        }
        return false
    }

    private fun picture(name: String) {
        shell("screencap -p $PICTURES/$name.png")
    }

    private fun shell(command: String) = device.executeShellCommand(command)

    private companion object {
        const val RATE = 16_000
        const val QUIET = 300
        var loudest = -1
        const val TAG = "BawkTryout"
        const val PICTURES = "/data/local/tmp/bawk"
        const val BAWK = "app.bawk.voice"
        const val SOON = 20_000L
        const val DOWNLOAD = 15 * 60_000L
        const val WRITE = 120_000L
        const val LISTEN = 19_000L
        val BUBBLE: Pattern = Pattern.compile("(?!Tap here).+", Pattern.DOTALL)
        val IDLE: BySelector = By.pkg(BAWK).desc("Bawk")
    }
}
