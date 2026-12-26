package app.bawk.voice.ui

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.selection.selectable
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import app.bawk.voice.data.Store
import app.bawk.voice.store

enum class Tab(val label: String) { HOME("Home"), TONE("Tone"), WORDS("Words"), HISTORY("History"), SETTINGS("Settings") }

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { BawkTheme { Main(store) } }
    }
}

@Composable
fun Main(store: Store, first: Tab = Tab.HOME) {
    var tab by rememberSaveable { mutableStateOf(first) }
    Column(Modifier.fillMaxSize().background(palette.ground).windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
        Box(Modifier.weight(1f)) {
            when (tab) {
                Tab.HOME -> HomeScreen(store) { tab = Tab.SETTINGS }
                Tab.TONE -> ToneScreen(store)
                Tab.WORDS -> WordsScreen(store)
                Tab.HISTORY -> HistoryScreen(store)
                Tab.SETTINGS -> SettingsScreen(store)
            }
        }
        Row(Modifier.fillMaxWidth().border(1.dp, palette.line)) {
            for (each in Tab.entries) {
                Box(
                    Modifier.weight(1f).heightIn(min = 56.dp).selectable(each == tab, role = Role.Tab) { tab = each },
                    contentAlignment = Alignment.Center,
                ) {
                    Words(
                        each.label, style = if (each == tab) Type.small.copy(fontWeight = Type.strong.fontWeight) else Type.small,
                        color = if (each == tab) palette.heading else palette.muted, maxLines = 1,
                    )
                }
            }
        }
    }
}

/** The shared page frame: a title and a scrolling column. */
@Composable
fun Page(title: String, style: TextStyle = Type.title, content: LazyListScope.() -> Unit) = LazyColumn(
    Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp),
) {
    item { Words(title, Modifier.semantics { heading() }, style, palette.heading) }
    content()
}
