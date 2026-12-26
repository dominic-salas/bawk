package app.bawk.voice.ui

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS
import android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS
import android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import app.bawk.voice.data.Store
import app.bawk.voice.service.BawkService
import app.bawk.voice.speech.ModelState
import app.bawk.voice.speechModel
import kotlinx.coroutines.delay

@Composable
fun HomeScreen(store: Store, openSettings: () -> Unit) {
    val context = LocalContext.current
    val settings by store.settings.collectAsState()
    val service by BawkService.running.collectAsState()
    fun micAllowed() = context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
    var mic by remember { mutableStateOf(micAllowed()) }
    fun isUnlimited() = context.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(context.packageName)
    var unlimited by remember { mutableStateOf(isUnlimited()) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        mic = micAllowed()
        // After two refusals Android stops asking, so the app's own settings page is the way in.
        if (!mic) context.startActivity(Intent(ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null)))
    }
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(1_000)
            now = System.currentTimeMillis()
            mic = micAllowed()
            unlimited = isUnlimited()
        }
    }
    var trial by rememberSaveable { mutableStateOf("") }
    val model by context.speechModel.state.collectAsState()
    val canWrite = model == ModelState.Ready
    val ready = canWrite && mic && service != null

    Page("Bawk", Type.brand) {
        if (!ready) {
            item {
                Card {
                    Words("Finish setup", style = Type.heading, color = palette.heading)
                    Step(canWrite, "Get the speech model", if (model == ModelState.Missing) "Get" else "Open", openSettings)
                    Step(mic, "Allow the microphone", "Allow") {
                        val wanted = listOf(Manifest.permission.RECORD_AUDIO) +
                            if (Build.VERSION.SDK_INT >= 33) listOf(Manifest.permission.POST_NOTIFICATIONS) else emptyList()
                        ask.launch(wanted.toTypedArray())
                    }
                    Step(service != null, "Turn on Bawk in Accessibility", "Open") {
                        context.startActivity(Intent(ACTION_ACCESSIBILITY_SETTINGS))
                    }
                    if (service == null) {
                        // Android asks apps to say what they use this for before the person turns it on.
                        Note(
                            "Accessibility lets Bawk see when you are in a text field and type there. Bawk also reads which app or website is open to pick your tone, reads nearby text to spell names, " +
                                "undoes what it typed, and presses Send when you say so. Nothing it sees leaves this phone. If Android says the " +
                                "setting is restricted, open App info for Bawk, tap the three dots, and allow restricted settings.",
                        )
                        TextAction("Open App info") {
                            context.startActivity(Intent(ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null)))
                        }
                    }
                }
            }
        }
        if (service != null && !unlimited) {
            item {
                Card {
                    Words("Keep Bawk running", style = Type.heading, color = palette.heading)
                    Words("The phone may close Bawk to save battery, and then the bubble is gone until you open it. Choose “All apps”, tap Bawk and pick “Don't optimize”.")
                    Button("Open battery settings") {
                        try {
                            context.startActivity(Intent(ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                        } catch (_: ActivityNotFoundException) {
                            context.startActivity(Intent(ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null)))
                        }
                    }
                }
            }
        }
        if (ready) {
            item {
                Card {
                    val snoozed = now < settings.snoozedUntil
                    val minutes = (settings.snoozedUntil - now) / 60_000 + 1
                    Switch(
                        "Bubble", if (snoozed) "Hidden for $minutes more min" else "Shows when you tap a text field",
                        on = settings.bubbleOn && !snoozed,
                    ) { on -> store.change { it.copy(bubbleOn = on, snoozedUntil = 0) } }
                }
            }
            item {
                Card {
                    Words("Try it", style = Type.heading, color = palette.heading)
                    Field("", trial, hint = "Tap here, then tap the bubble", lines = 4) { trial = it }
                }
            }
        }
        item {
            Card {
                Words("How it works", style = Type.heading, color = palette.heading)
                Words("Tap the bubble and talk. In chats it finishes when you stop talking. Elsewhere, tap the check. The X throws it away.")
                Words("After it types, you have a few seconds to tap Undo, or Full words to get it without short forms.")
                Words("Hold the bubble to talk, and let go to insert. Slide away first to cancel.")
                Words("Drag the bubble to move it. Drag it to the bottom to hide it for an hour.")
            }
        }
        item {
            Card {
                Words("Things to say", style = Type.heading, color = palette.heading)
                for ((said, does) in SAYINGS) Column {
                    Words("“$said”")
                    Note(does)
                }
            }
        }
    }
}

private val SAYINGS = listOf(
    "I'm on my way, press send" to "Types it and sends it. In chats, each “new line” goes as its own message",
    "Make it formal" to "Rewrites the selected text, or what you just said. “Make it casual” works too",
    "My address" to "Types text you saved. Add your own under Words, Snippets",
    "Abbreviate talk to you soon as T T Y S" to "Adds a short form for chats",
    "Coffee at 2, actually 3" to "Keeps only the last time",
    "Undo" to "Goes one step back, as often as you like. Highlight something Bawk typed earlier to undo just that",
    "Scratch that" to "Removes the sentence before it. On its own, it takes back what was just typed",
    "New line, new paragraph" to "Breaks the line",
    "Number one milk, number two eggs" to "Makes a numbered list",
    "Bullet point milk, bullet point eggs" to "Makes a bulleted list",
    "Camel case user name" to "Writes userName. Snake, kebab and pascal case work too",
)

@Composable
private fun Step(done: Boolean, text: String, action: String, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
) {
    Mark(done)
    Words(text, Modifier.weight(1f), color = if (done) palette.muted else palette.body)
    if (done) Note("Done") else Button(action, onClick = onClick)
}
