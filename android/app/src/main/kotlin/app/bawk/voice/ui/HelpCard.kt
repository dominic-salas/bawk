package app.bawk.voice.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import app.bawk.voice.R

private const val HOME = "https://github.com/dominic-salas/bawk"

private fun open(context: Context, address: String) = try {
    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(address)))
} catch (_: ActivityNotFoundException) {
    // A phone without a browser has nowhere to show it.
}

/** Opens forms on GitHub. Nothing is filled in, so nothing that was dictated can end up there. */
@Composable
fun HelpCard() {
    val context = LocalContext.current
    val version = context.packageManager.getPackageInfo(context.packageName, 0).versionName.orEmpty()
    var showLicences by rememberSaveable { mutableStateOf(false) }
    Card {
        Words("Help and about", style = Type.heading, color = palette.heading)
        Words("Found a bug, or missing something? This opens a form on GitHub in your browser. You write it, and nothing is sent until you press submit there.")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button("Report a bug", main = false) { open(context, "$HOME/issues/new?template=bug.yml") }
            Button("Request a feature", main = false) { open(context, "$HOME/issues/new?template=request.yml") }
        }
        TextAction("Source code and new versions") { open(context, HOME) }
        TextAction(if (showLicences) "Hide licences" else "Licences") { showLicences = !showLicences }
        if (showLicences) Note(context.resources.openRawResource(R.raw.notices).use { it.readBytes().decodeToString() })
        Words("Bawk $version", style = Type.data, color = palette.muted)
    }
}
