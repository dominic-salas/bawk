package app.bawk.voice.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.unit.dp
import app.bawk.voice.core.TalkKey
import app.bawk.voice.data.Store
import app.bawk.voice.service.BawkService

private fun name(key: TalkKey): String {
    val held = listOf(0x1000 to "Ctrl", 0x02 to "Alt", 0x01 to "Shift", 0x10000 to "Meta").filter { (bit, _) -> key.modifiers and bit != 0 }
    return (held.map { it.second } + key.name.lowercase().replaceFirstChar(Char::uppercase)).joinToString(" + ")
}

/** Picks a key that starts and stops dictation: on a paired button, deck or keyboard, or a volume key. */
@Composable
fun KeyCard(store: Store) {
    val settings by store.settings.collectAsState()
    val service by BawkService.running.collectAsState()
    var waiting by remember { mutableStateOf(false) }
    DisposableEffect(service) { onDispose { service?.catchKey(null) } }
    Card {
        Words("Talk key", style = Type.heading, color = palette.heading)
        Note(
            "A key on a button, deck or keyboard paired with this phone, or a volume key. Press it to start and again to stop, " +
                "or hold it while you talk. Without a text field, the text is copied. A volume key keeps its own job outside text fields.",
        )
        settings.talkKey?.let { Words(name(it), style = Type.strong, color = palette.heading) }
        when {
            service == null -> Note("Turn on Bawk in Accessibility first.")
            waiting -> {
                Words("Press the key now")
                TextAction("Cancel") {
                    service?.catchKey(null)
                    waiting = false
                }
            }
            else -> Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(if (settings.talkKey == null) "Choose a key" else "Change", main = false) {
                    waiting = true
                    service?.catchKey { key ->
                        store.change { it.copy(talkKey = key) }
                        waiting = false
                    }
                }
                if (settings.talkKey != null) TextAction("Remove") { store.change { it.copy(talkKey = null) } }
            }
        }
        Note("There is also a Bawk tile you can add to quick settings.")
    }
}
