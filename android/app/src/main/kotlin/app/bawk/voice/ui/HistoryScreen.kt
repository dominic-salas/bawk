package app.bawk.voice.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.text.format.DateUtils
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import app.bawk.voice.core.HistoryEntry
import app.bawk.voice.data.Store
import app.bawk.voice.service.BawkService

private fun appName(context: Context, packageName: String): String = runCatching {
    context.packageManager.run { getApplicationLabel(getApplicationInfo(packageName, 0)).toString() }
}.getOrDefault(packageName)

@Composable
fun HistoryScreen(store: Store) {
    val history by store.history.collectAsState()
    val settings by store.settings.collectAsState()
    var search by rememberSaveable { mutableStateOf("") }
    var sure by rememberSaveable { mutableStateOf(false) }

    Page("History") {
        if (history.isEmpty()) {
            item {
                Note(if (settings.keepHistory) "What you dictate shows up here, on this phone only." else "History is off. You can turn it on in Settings.")
            }
        } else {
            item { Field("", search, hint = "Search", plain = true) { search = it } }
            items(history.filter { search.isBlank() || it.text.contains(search.trim(), ignoreCase = true) }, key = { it.id }) { Entry(it, store) }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (sure) {
                        Button("Delete everything") {
                            store.clearHistory()
                            sure = false
                        }
                        Button("Keep", main = false) { sure = false }
                    } else {
                        Button("Clear history", main = false) { sure = true }
                    }
                }
            }
        }
    }
}

@Composable
private fun Entry(entry: HistoryEntry, store: Store) {
    val context = LocalContext.current
    var heard by rememberSaveable { mutableStateOf(false) }
    Card {
        val name = remember(entry.app) { appName(context, entry.app) }
        Note("$name · ${DateUtils.getRelativeTimeSpanString(entry.id)}")
        if (entry.tookMs > 0) Words("%.1f s".format(entry.tookMs / 1000f), style = Type.data, color = palette.muted)
        Words(if (entry.failed) "Not written yet. The recording is kept on this phone." else if (heard) entry.raw else entry.text)
        Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(4.dp)) {
            if (entry.failed) {
                TextAction("Retry") { BawkService.running.value?.retry(entry.id) }
            } else {
                TextAction("Copy") {
                    context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Dictation", if (heard) entry.raw else entry.text))
                }
                if (entry.raw.isNotEmpty() && entry.raw != entry.text) {
                    TextAction(if (heard) "Show cleaned" else "Show as heard") { heard = !heard }
                }
            }
            TextAction("Delete") { store.forget(entry.id) }
        }
    }
}
