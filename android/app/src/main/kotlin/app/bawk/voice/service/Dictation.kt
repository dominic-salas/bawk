package app.bawk.voice.service

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.SystemClock
import app.bawk.voice.audio.Recorder
import app.bawk.voice.core.AppRules
import app.bawk.voice.core.Category
import app.bawk.voice.core.Cleanup
import app.bawk.voice.core.Command
import app.bawk.voice.core.Found
import app.bawk.voice.core.HistoryEntry
import app.bawk.voice.core.PauseWatch
import app.bawk.voice.core.Piece
import app.bawk.voice.core.Style
import app.bawk.voice.core.Tone
import app.bawk.voice.core.TypedHistory
import app.bawk.voice.core.Written
import app.bawk.voice.core.explain
import app.bawk.voice.core.style.ShortForms
import app.bawk.voice.data.Store
import app.bawk.voice.preview
import app.bawk.voice.report
import app.bawk.voice.speech.DictationException
import app.bawk.voice.speech.LiveSpeech
import app.bawk.voice.speech.Order
import app.bawk.voice.speech.Preview
import app.bawk.voice.speechModel
import app.bawk.voice.writer
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

sealed interface DictationState {
    data object Idle : DictationState
    data class Recording(val startedAt: Long, val held: Boolean) : DictationState
    data object Working : DictationState
    /** Just typed. The bubble offers to take it back for a few seconds. */
    data class Done(val canLengthen: Boolean) : DictationState
    data class Notice(val text: String, val retryId: Long? = null) : DictationState
}

/** Runs one dictation at a time: record, write, insert, remember. */
class Dictation(
    private val context: Context,
    private val scope: CoroutineScope,
    private val store: Store,
    private val fields: Fields,
    private val inserter: Inserter,
    private val learner: Learner,
    private val onState: (DictationState) -> Unit,
    private val onLevel: (Float) -> Unit,
    /** All words heard so far, or nothing when there is no preview. */
    private val onWords: (String) -> Unit,
) {
    /** Holds pieces recorded before the writer is ready, then passes them on in order. */
    private class Outbox(private val stream: Deferred<LiveSpeech>) {
        private val waiting = ArrayDeque<ByteArray>()

        @OptIn(ExperimentalCoroutinesApi::class)
        @Synchronized
        fun send(audio: ByteArray? = null) {
            audio?.let(waiting::addLast)
            if (!stream.isCompleted || stream.isCancelled) return
            val open = stream.getCompleted()
            while (waiting.isNotEmpty()) open.send(waiting.removeFirst())
        }
    }

    private class Active(
        val id: Long,
        val packageName: String,
        val tone: Tone,
        val recorder: Recorder,
        val order: Deferred<Order>,
        val stream: Deferred<LiveSpeech>,
        val outbox: Outbox,
        val limit: Job,
        val preview: Preview.Live?,
    ) {
        val entry get() = HistoryEntry(
            id = id, app = packageName, text = "", recording = "$id.pcm", style = tone.style, category = tone.category,
        )
    }

    private var active: Active? = null
    private val history = TypedHistory(store.history.value)
    private var changedAt = 0L
    private var notice: Job? = null
    private var settling: Job? = null

    var state: DictationState = DictationState.Idle
        private set(value) {
            field = value
            // Without a history a recording is only there for the Retry button of the notice about it.
            val retrying = value == DictationState.Working || (value as? DictationState.Notice)?.retryId != null
            if (!retrying && !store.settings.value.keepHistory) store.forgetFailed()
            onState(value)
        }

    val isRecording: Boolean get() = active != null

    /** While a key is down, a pause in the speech does not end the recording. */
    var keyDown = false

    /** [anywhere] is for keys and the tile, which also work without a text field. The text is then copied. */
    fun start(held: Boolean, anywhere: Boolean = false) {
        if (active != null || state == DictationState.Working) return
        val settings = store.settings.value
        val field = fields.current()
        when {
            context.speechModel.folder() == null -> return tell(explain("no_model"))
            context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED ->
                return tell("Allow the microphone in the Bawk app")
            field == null && !anywhere -> return tell("Tap a text field first")
            field?.secret == true -> return
        }
        val app = field?.packageName ?: fields.frontApp()
        if (!AppRules.isEnabled(app, settings.apps)) return tell("Bawk is off in this app")
        learner.settle()
        val id = System.currentTimeMillis()
        val tone = AppRules.toneFor(app, settings, fields.site(app))
        val order = scope.async(Dispatchers.Default) {
            Order(settings, tone, if (settings.useScreenText) fields.screenText(app) else "")
        }
        val stream = scope.async(Dispatchers.Default) { context.writer.open(order.await()) }
        val outbox = Outbox(stream)
        // Holding the bubble already says when to stop.
        val pause = PauseWatch().takeIf { settings.stopInChats && !held && tone.category == Category.PERSONAL }
        val preview = if (settings.showWords && !isGame(app)) {
            context.preview.begin { words -> scope.launch { if (active?.id == id) onWords(words) } }
        } else {
            null
        }
        val recorder = Recorder(
            file = store.recordingFile("$id.pcm"),
            onAudio = { audio ->
                outbox.send(audio)
                preview?.add(audio)
            },
            onLevel = { level ->
                onLevel(level)
                if (pause?.hear(level) == true && !keyDown) scope.launch { if (active?.id == id) finish() }
            },
            onBroken = { scope.launch { finish() } },
        )
        if (!recorder.start()) {
            preview?.stop()
            order.cancel()
            scope.launch { runCatching { stream.await().cancel() } }
            store.recordingFile("$id.pcm").delete()
            return tell("The microphone is busy")
        }
        notice?.cancel()
        val limit = scope.launch {
            delay(LIMIT_MS)
            finish()
        }
        active = Active(id, app, tone, recorder, order, stream, outbox, limit, preview)
        state = DictationState.Recording(SystemClock.elapsedRealtime(), held)
    }

    private fun isGame(app: String): Boolean = try {
        context.packageManager.getApplicationInfo(app, 0).category == ApplicationInfo.CATEGORY_GAME
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

    fun cancel() {
        val dropped = take() ?: return
        dropped.recorder.stop()
        drop(dropped)
        state = DictationState.Idle
    }

    /** The service ends. */
    fun close() {
        cancel()
        if (!store.settings.value.keepHistory) store.forgetFailed()
    }

    private fun drop(dropped: Active) {
        giveUp(dropped)
        store.recordingFile("${dropped.id}.pcm").delete()
    }

    /** Stops the writing, and leaves the recording. */
    private fun giveUp(stopped: Active) {
        stopped.order.cancel()
        scope.launch { runCatching { stopped.stream.await().cancel() } }
    }

    fun finish() {
        val done = take() ?: return
        state = DictationState.Working
        scope.launch {
            withContext(Dispatchers.IO) { done.recorder.stop() }
            if (!done.recorder.heardSound) {
                drop(done)
                return@launch tell("The microphone heard nothing")
            }
            val entry = done.entry
            // Saved before anything can go wrong, so the recording is never lost.
            store.remember(entry)
            deliver(entry) {
                done.order.await()
                val stream = done.stream.await()
                done.outbox.send()
                stream.finish()
            }
        }
    }

    /** Writes a kept recording again, with the tone of the app it was meant for. */
    fun retry(id: Long) {
        val entry = store.history.value.find { it.id == id && it.failed } ?: return
        if (active != null || state == DictationState.Working) return
        notice?.cancel()
        state = DictationState.Working
        scope.launch {
            val order = Order(store.settings.value, Tone(entry.category, entry.style), "")
            deliver(entry) { context.writer.write(store.recordingFile(entry.recording!!), order) }
        }
    }

    fun dismissNotice() {
        if (state is DictationState.Notice || state is DictationState.Done) state = DictationState.Idle
    }

    private fun take(): Active? = active?.also {
        it.limit.cancel()
        it.preview?.stop()
        active = null
    }

    private suspend fun deliver(entry: HistoryEntry, ask: suspend () -> Written) {
        val started = SystemClock.elapsedRealtime()
        val answer = try {
            ask()
        } catch (error: Exception) {
            if (error is CancellationException) throw error
            store.remember(entry)
            report("This dictation failed", error)
            return tell(explain((error as? DictationException)?.code ?: "failed"), retryId = entry.id)
        }
        if (answer.text.isBlank()) {
            store.forget(entry.id)
            store.recordingFile(entry.recording!!).delete()
            return tell("No words were heard")
        }
        store.recordingFile(entry.recording!!).delete()
        ShortForms.requested(answer.raw)?.let { short ->
            store.forget(entry.id)
            store.change { it.withShort(short) }
            return tell("In chats, “${short.said}” is now ${short.write}")
        }
        val tone = Tone(entry.category, entry.style)
        if (Command.isUndo(answer.raw)) {
            store.forget(entry.id)
            return stepBack(entry.app)
        }
        Command.style(answer.raw)?.let { style ->
            store.forget(entry.id)
            return restyle(style, entry)
        }
        val message = Command.withoutSend(answer.text)
        val text = message ?: answer.text
        if (text.isEmpty()) store.forget(entry.id)
        else store.remember(entry.copy(text = text, raw = answer.raw, recording = null, tookMs = SystemClock.elapsedRealtime() - started))
        when {
            message == null -> insert(entry.id, text, answer.raw, tone, entry.app)
            !AppRules.maySend(entry.category, entry.app, store.settings.value, fields.site(entry.app)) -> {
                if (text.isNotEmpty()) insert(entry.id, text, answer.raw, tone, entry.app)
                tell("“Press send” only works in chats")
            }
            else -> send(entry.id, text, answer.raw, tone, entry.app)
        }
    }

    /** Types each line and presses the app's send button after it. Whatever could not be sent stays in the field. */
    private suspend fun send(id: Long, text: String, raw: String, tone: Tone, packageName: String) {
        val messages = if (store.settings.value.sendLines) Command.messages(text) else listOf(text).filter { it.isNotEmpty() }
        if (messages.isEmpty()) {
            if (fields.pressSend(packageName)) state = DictationState.Idle else tell("No send button found")
            return
        }
        learner.forget()
        for ((i, message) in messages.withIndex()) {
            val left = messages.drop(i).joinToString("\n")
            when (inserter.insert(message, packageName)) {
                Insertion.DONE -> Unit
                Insertion.UNSURE -> {
                    copy(left)
                    typed(id, packageName, message, raw, tone, "")
                    return tell("Typed but not sent. Also copied")
                }
                Insertion.FAILED -> {
                    copy(left)
                    return tell("Copied. There was no text field to type in")
                }
            }
            if (!fields.pressSend(packageName)) {
                val rest = messages.drop(i + 1).joinToString("") { "\n$it" }
                if (rest.isNotEmpty() && inserter.insert(rest, packageName) != Insertion.DONE) copy(left)
                typed(id, packageName, left, raw, tone, "")
                return tell("Typed, but no send button was found")
            }
            if (!inserter.waitUntilEmpty(packageName)) {
                if (i == messages.lastIndex) break
                copy(messages.drop(i + 1).joinToString("\n"))
                return tell("Stopped after ${i + 1} of ${messages.size}. The rest is copied")
            }
        }
        history.cleared(packageName)
        state = DictationState.Idle
    }

    private fun copy(text: String) {
        context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Dictation", text))
    }
    /** Whether a change in this app can move or clear something that was typed there. */
    fun follows(packageName: String): Boolean = history.follows(packageName)

    /** Something changed the text of a field. Once it is empty the message was sent or cleared, and "undo" is no longer about it. */
    fun fieldChanged(packageName: String, text: String) {
        fun use(text: String) = if (text.isBlank()) history.cleared(packageName) else history.follow(fields.key(packageName), text)
        val wait = changedAt + OWN_CHANGE_MS - SystemClock.elapsedRealtime()
        settling?.cancel()
        if (wait <= 0) return use(text)
        // This app's own change can empty the field for an instant. Only what is left after it counts.
        settling = scope.launch {
            delay(wait)
            use(text)
        }
    }

    /** For an error nobody expected. */
    fun failed() {
        val broken = take() ?: return tell("Something went wrong. Try again")
        broken.recorder.stop()
        if (!broken.recorder.heardSound) {
            drop(broken)
            return tell("Something went wrong. Try again")
        }
        giveUp(broken)
        store.remember(broken.entry)
        tell("Something went wrong", retryId = broken.id)
    }

    /** Goes one step back: to the wording before the last change, or to how it was before the dictation. */
    fun undo() = onLast { stepBack(it) }

    /** Writes the last dictation again with whole words. */
    fun lengthen() = onLast { app ->
        val found = find(app)
        if (found == null) tell("The text has changed, so it was left alone") else restyle(Style.CASUAL, found)
    }

    private fun onLast(work: suspend (app: String) -> Unit) {
        val app = fields.current()?.packageName ?: return dismissNotice()
        notice?.cancel()
        state = DictationState.Working
        scope.launch { work(app) }
    }

    /** What this app typed under the selection, or else what it typed last. Null when the field has none of it. */
    private suspend fun find(app: String): Found? = inserter.around(app)?.let { history.find(it.field) }

    private suspend fun stepBack(app: String) {
        val around = inserter.around(app) ?: return tell("Undo can't reach this text. Leave this app, come back and try again")
        val seen = around.field
        val found = history.find(seen)
            ?: return tell(if (seen.from < seen.to) "Not sure that Bawk typed that, so it was left alone" else "There is nothing left to undo")
        // One highlighted word is not enough of a reason to take out a whole message.
        if (seen.from < seen.to && found.before.isEmpty() && (seen.to - seen.from) * 2 < found.end - found.start) {
            return tell("Highlight all of it to take it out")
        }
        learner.forget()
        changedAt = SystemClock.elapsedRealtime()
        if (!inserter.swap(around, found.cut, found.before)) {
            return tell("This app does not let Bawk undo there")
        }
        val left = history.undone(found)
        if (left != null) keep(left) else store.rewrote(found.piece.id) { it.copy(undone = true) }
        // The button stays for as long as there is a step left.
        if (find(app) != null) offerUndo(canLengthen = false) else state = DictationState.Idle
    }

    /** Puts another wording in the place of [found]. The field is read again, because writing it can take a while. */
    private suspend fun swap(found: Found, text: String, tone: Tone): Boolean {
        val around = inserter.around(found.piece.packageName) ?: return false
        val now = history.find(around.field)?.takeIf { it.piece === found.piece } ?: return false
        learner.forget()
        changedAt = SystemClock.elapsedRealtime()
        if (!inserter.swap(around, now.start until now.end, text)) return false
        keep(history.changed(now, text, tone))
        return true
    }

    private suspend fun restyle(style: Style, found: Found) {
        val tone = found.piece.tone.copy(style = style)
        if (swap(found, write(found.piece.raw, tone), tone)) offerUndo(canLengthen = style == Style.TEXTING)
        else tell("The text has changed, so it was left alone")
    }

    /** "Make it formal": the selected text, or else the last dictation. */
    private suspend fun restyle(style: Style, entry: HistoryEntry) {
        val tone = Tone(entry.category, style)
        val selected = inserter.selected(entry.app)
        val found = find(entry.app)?.takeIf { selected.isBlank() || isWhole(it, selected) }
        when {
            found != null -> restyle(style, found)
            selected.isNotBlank() -> insertOver(selected, write(ShortForms.inFull(selected), tone), tone, entry)
            else -> tell("Select the text to change first")
        }
    }

    /** Whether the selection is one whole dictation, give or take the spaces and marks around it. */
    private fun isWhole(found: Found, selected: String) =
        selected.filter(Char::isLetterOrDigit).equals(found.piece.text.filter(Char::isLetterOrDigit), ignoreCase = true)

    private suspend fun write(raw: String, tone: Tone): String = withContext(Dispatchers.Default) {
        with(store.settings.value) { Cleanup.process(Command.withoutSend(raw) ?: raw, tone, dictionary, snippets, "", chatHabits, spelling) }
    }

    private fun offerUndo(canLengthen: Boolean) {
        state = DictationState.Done(canLengthen)
        notice?.cancel()
        notice = scope.launch {
            delay(DONE_MS)
            dismissNotice()
        }
    }

    /** Swaps selected text for another wording of it, and keeps it as something that can be undone. */
    private suspend fun insertOver(selected: String, text: String, tone: Tone, entry: HistoryEntry) {
        store.remember(entry.copy(text = text, raw = selected, recording = null, style = tone.style, category = tone.category))
        insert(entry.id, text, selected, tone, entry.app, rewritten = true)
    }

    private fun keep(piece: Piece) = store.rewrote(piece.id) {
        it.copy(text = piece.text, style = piece.tone.style, category = piece.tone.category, versions = piece.versions, replaced = piece.replaced)
    }

    /** Remembers what was just typed, and where. An app can be a little slow to show it. */
    private suspend fun typed(id: Long, packageName: String, text: String, raw: String, tone: Tone, replaced: String) {
        var field = inserter.around(packageName)?.field
        for (check in 1..SHOWN_CHECKS) {
            if (field == null || history.hasLanded(text, field)) break
            delay(RETURN_CHECK_MS)
            field = inserter.around(packageName)?.field
        }
        changedAt = SystemClock.elapsedRealtime()
        keep(history.add(id, packageName, text, raw, tone, replaced, field))
    }

    private suspend fun insert(id: Long, text: String, raw: String, tone: Tone, packageName: String, rewritten: Boolean = false) {
        // Talking over selected text replaces it, so undo has to bring it back.
        val replaced = inserter.selected(packageName)
        changedAt = SystemClock.elapsedRealtime()
        val result = inserter.insert(text, packageName)
        if (result == Insertion.FAILED) {
            copy(text)
            return tell("Copied. There was no text field to type in")
        }
        typed(id, packageName, text, raw, tone, replaced)
        // Fixing words that a style chose says nothing about how the person was heard.
        if (!rewritten && store.settings.value.learnFromFixes) learner.watch(text, packageName)
        if (result == Insertion.DONE) return offerUndo(canLengthen = tone.style == Style.TEXTING && !rewritten)
        copy(text)
        tell("Also copied, in case it did not appear")
    }

    private fun tell(text: String, retryId: Long? = null) {
        state = DictationState.Notice(text, retryId)
        notice?.cancel()
        notice = scope.launch {
            delay(if (retryId == null) NOTICE_MS else RETRY_NOTICE_MS)
            dismissNotice()
        }
    }

    private companion object {
        const val LIMIT_MS = 5 * 60_000L
        const val NOTICE_MS = 3_500L
        const val SHOWN_CHECKS = 4
        const val RETURN_CHECK_MS = 100L
        const val OWN_CHANGE_MS = 1_000L
        const val DONE_MS = 6_000L
        const val RETRY_NOTICE_MS = 20_000L
    }
}
