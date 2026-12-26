package app.bawk.voice.ui

import android.content.Context
import android.content.Intent
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.graphics.drawable.toBitmap
import app.bawk.voice.core.AppRule
import app.bawk.voice.core.AppRules
import app.bawk.voice.core.Category
import app.bawk.voice.core.Settings
import app.bawk.voice.core.Style
import app.bawk.voice.data.Store
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private class InstalledApp(val packageName: String, val name: String, val icon: ImageBitmap)

private fun installedApps(context: Context): List<InstalledApp> {
    val packages = context.packageManager
    return packages.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
        .distinctBy { it.activityInfo.packageName }
        .filter { it.activityInfo.packageName != context.packageName }
        .map { InstalledApp(it.activityInfo.packageName, it.loadLabel(packages).toString(), it.loadIcon(packages).toBitmap(96, 96).asImageBitmap()) }
        .sortedBy { it.name.lowercase() }
}

private val SAMPLES = mapOf(
    Style.TEXTING to "hey are you free for lunch tmrw? let's do 12 if that works for you",
    Style.FORMAL to "Hey, are you free for lunch tomorrow? Let's do 12 if that works for you.",
    Style.CASUAL to "Hey are you free for lunch tomorrow? Let's do 12 if that works for you",
    Style.VERY_CASUAL to "hey are you free for lunch tomorrow? let's do 12 if that works for you",
    Style.EXCITED to "Hey, are you free for lunch tomorrow? Let's do 12 if that works for you!",
)

private const val EMAIL_SAMPLE = "Hello,\n\nWould it be possible to meet at 11am tomorrow? I have two hours.\n\nThanks,\nSam"

private val COVERS = mapOf(
    Category.PERSONAL to "Discord, Messages, WhatsApp, Reddit and other personal apps",
    Category.WORK to "Slack, Teams, Google Chat and LinkedIn",
    Category.EMAIL to "Gmail, Outlook and other mail apps. Puts your greeting and sign-off on their own lines",
    Category.OTHER to "Every other app",
)

@Composable
fun ToneScreen(store: Store) {
    val context = LocalContext.current
    val settings by store.settings.collectAsState()
    val apps by produceState<List<InstalledApp>?>(null) { value = withContext(Dispatchers.IO) { installedApps(context) } }
    var search by rememberSaveable { mutableStateOf("") }
    var open by rememberSaveable { mutableStateOf<String?>(null) }

    Page("Tone") {
        item { Note("Pick a style for each kind of app. A single app can have its own.") }
        items(Category.entries) { category ->
            Card {
                Words(category.label, style = Type.heading, color = palette.heading)
                Note(COVERS.getValue(category))
                val chosen = settings.styleOf(category)
                Styles(category.styles, chosen) { style -> store.change { it.copy(styles = it.styles + (category to style)) } }
                Words(if (category == Category.EMAIL && chosen == Style.FORMAL) EMAIL_SAMPLE else SAMPLES.getValue(chosen))
                if (chosen == Style.TEXTING) Switch("Shortest forms too", "u, ur, r u, ppl, prob, plz and b4", settings.veryShort) { on ->
                    store.change { it.copy(veryShort = on) }
                }
            }
        }
        item { Heading("Your apps") }
        item { Field("", search, hint = "Search apps", plain = true) { search = it } }
        val list = apps
        if (list == null) {
            item { Note("Loading apps") }
        } else {
            val shown = list.filter { it.name.contains(search.trim(), ignoreCase = true) }
                .sortedByDescending { it.packageName in settings.apps }
            if (shown.isEmpty()) item { Note("No app with that name") }
            items(shown, key = { it.packageName }) { app ->
                AppCard(app, settings, open == app.packageName, { open = if (open == app.packageName) null else app.packageName }) { rule ->
                    store.change { it.copy(apps = if (rule == AppRule()) it.apps - app.packageName else it.apps + (app.packageName to rule)) }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Styles(styles: List<Style>, chosen: Style?, onChoose: (Style) -> Unit) =
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        for (style in styles) Choice(style.label, style == chosen) { onChoose(style) }
    }

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun AppCard(app: InstalledApp, settings: Settings, open: Boolean, onOpen: () -> Unit, onRule: (AppRule) -> Unit) {
    val rule = settings.apps[app.packageName] ?: AppRule()
    val tone = AppRules.toneFor(app.packageName, settings)
    val enabled = AppRules.isEnabled(app.packageName, settings.apps)
    Card {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 48.dp).clickable(onClickLabel = if (open) "Close" else "Change", onClick = onOpen),
            Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
        ) {
            Image(app.icon, null, Modifier.size(36.dp))
            Column(Modifier.weight(1f)) {
                Words(app.name, style = Type.strong, color = palette.heading, maxLines = 1)
                Note(if (enabled) "${tone.style.label} · ${tone.category.label}" else "Bubble off")
            }
            if (rule != AppRule()) Words("Changed", style = Type.small)
        }
        if (open) {
            Switch(
                "Show the bubble here", if (AppRules.isPrivate(app.packageName)) "Off by default in money and password apps" else null,
                enabled,
            ) { on -> onRule(rule.copy(enabled = on.takeIf { it == AppRules.isPrivate(app.packageName) })) }
            Note("Style")
            Styles(tone.category.styles, tone.style) { onRule(rule.copy(style = it)) }
            Note("Kind of app")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                for (category in Category.entries) Choice(category.label, category == tone.category) {
                    onRule(rule.copy(category = category.takeIf { it != AppRules.defaultCategory(app.packageName) }, style = null))
                }
            }
            if (rule != AppRule()) TextAction("Use the defaults") { onRule(AppRule()) }
        }
    }
}
