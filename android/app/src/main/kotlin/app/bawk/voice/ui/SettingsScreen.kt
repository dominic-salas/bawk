package app.bawk.voice.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import app.bawk.voice.core.Settings
import app.bawk.voice.core.json
import app.bawk.voice.core.style.Spelling
import app.bawk.voice.data.Store
import app.bawk.voice.speech.PreviewModel
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun SettingsScreen(store: Store) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val settings by store.settings.collectAsState()
    var backup by rememberSaveable { mutableStateOf("") }

    val saveTo = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { file ->
        if (file != null) scope.launch {
            backup = withContext(Dispatchers.IO) {
                try {
                    val text = json.encodeToString(Settings.serializer(), store.settings.value.forBackup())
                    context.contentResolver.openOutputStream(file)!!.use { it.write(text.encodeToByteArray()) }
                    "Saved"
                } catch (_: IOException) {
                    "Could not save the file"
                }
            }
        }
    }
    val restoreFrom = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { file ->
        if (file != null) scope.launch {
            backup = withContext(Dispatchers.IO) {
                try {
                    val text = context.contentResolver.openInputStream(file)!!.use { it.readBytes().decodeToString() }
                    val restored = json.decodeFromString(Settings.serializer(), text)
                    store.change { it.restoredFrom(restored) }
                    "Restored"
                } catch (_: IOException) {
                    "Could not read the file"
                } catch (_: IllegalArgumentException) {
                    "That is not a Bawk backup"
                }
            }
        }
    }

    Page("Settings") {
        item { ModelCard() }
        item {
            Card {
                Words("Bubble", style = Type.heading, color = palette.heading)
                if (PreviewModel.isFor(context)) {
                    Switch("Show words while I talk", "A quick first look at what was heard. The text that is typed is more exact", settings.showWords) { on ->
                        store.change { it.copy(showWords = on) }
                    }
                }
                Slider("Size", settings.bubbleScale, 0.8f..1.5f) { value -> store.change { it.copy(bubbleScale = value) } }
                Slider("Opacity when idle", settings.bubbleOpacity, 0.25f..1f) { value -> store.change { it.copy(bubbleOpacity = value) } }
            }
        }
        item { KeyCard(store) }
        item {
            Card {
                Words("Chats", style = Type.heading, color = palette.heading)
                Switch("Finish when I stop talking", "Inserts after a 2.5 second pause, so one tap is enough", settings.stopInChats) { on ->
                    store.change { it.copy(stopInChats = on) }
                }
                Switch("Send line by line", "When you say “press send”, each line you made with “new line” goes as its own message", settings.sendLines) { on ->
                    store.change { it.copy(sendLines = on) }
                }
            }
        }
        item {
            Card {
                Words("Spelling", style = Type.heading, color = palette.heading)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for (each in Spelling.entries) Choice(each.label, each == settings.spelling) { store.change { it.copy(spelling = each) } }
                }
                Note("Color or colour, center or centre. The speech model itself only knows English.")
            }
        }
        item {
            Card {
                Words("Privacy", style = Type.heading, color = palette.heading)
                Words("Your voice, your text and what is on your screen stay on this phone. Bawk only goes online to download its speech model.")
                Switch("Use text on screen", "Reads nearby text to spell names", settings.useScreenText) { on ->
                    store.change { it.copy(useScreenText = on) }
                }
                Switch("Learn from my fixes", "Change “for your information” to “fyi” once and chats use it. New spellings are suggested, and a name you fix twice is added", settings.learnFromFixes) { on ->
                    store.change { it.copy(learnFromFixes = on) }
                }
                Switch("Keep history", "Stays on this phone. A recording that failed is kept too, so you can try it again. Turning this off deletes both", settings.keepHistory) { on ->
                    store.change { it.copy(keepHistory = on) }
                }
            }
        }
        item {
            Card {
                Words("Backup", style = Type.heading, color = palette.heading)
                Note("Saves your tones, words and snippets to a file.")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button("Save", main = false) { saveTo.launch("bawk-backup.json") }
                    Button("Restore", main = false) { restoreFrom.launch(arrayOf("application/json", "text/*", "application/octet-stream")) }
                }
                if (backup.isNotEmpty()) Words(backup)
            }
        }
        item { HelpCard() }
    }
}
