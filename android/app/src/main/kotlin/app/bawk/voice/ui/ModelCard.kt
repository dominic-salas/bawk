package app.bawk.voice.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import app.bawk.voice.deleteSpeechModel
import app.bawk.voice.speech.ModelState
import app.bawk.voice.speechModel

/** The speech model, which has to be downloaded once. */
@Composable
fun ModelCard() = Card {
    Words("Speech model", style = Type.heading, color = palette.heading)
    ModelPart()
}

@Composable
private fun ModelPart() {
    val context = LocalContext.current
    val model = context.speechModel
    val state by model.state.collectAsState()
    var sure by rememberSaveable { mutableStateOf(false) }

    @Composable
    fun Start(text: String) = Button(text) { model.download() }

    when (val now = state) {
        ModelState.Missing -> {
            Words("Bawk turns speech into text on this phone, without internet. It needs a speech model first, which is best fetched on Wi-Fi.")
            Start(if (model.isPartial) "Continue download" else "Download, 501 MB")
            Note("It takes 663 MB once unpacked, and 1.3 GB while it unpacks.")
        }
        is ModelState.Downloading -> Fetching("Downloading", now.part, model::stop)
        is ModelState.Unpacking -> Fetching("Unpacking", now.part, model::stop)
        is ModelState.Failed -> {
            Words(now.reason, color = palette.error)
            Start("Try again")
        }
        ModelState.Ready -> {
            Words("Ready. Your voice and text stay on this phone.")
            if (sure) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button("Delete model") {
                        context.deleteSpeechModel()
                        sure = false
                    }
                    Button("Keep", main = false) { sure = false }
                }
            } else {
                TextAction("Delete the speech model") { sure = true }
            }
        }
    }
}

@Composable
private fun Fetching(what: String, part: Float, onStop: () -> Unit) {
    val view = LocalView.current
    // Android pauses apps once the screen is off, and the download with them.
    DisposableEffect(view) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }
    Progress(what, part)
    Note("Keep this screen open until it is done.")
    TextAction("Stop", onClick = onStop)
}
