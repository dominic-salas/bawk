package app.bawk.voice.data

import android.util.AtomicFile
import app.bawk.voice.core.HistoryEntry
import app.bawk.voice.core.Settings
import app.bawk.voice.core.json
import app.bawk.voice.core.with
import app.bawk.voice.report
import java.io.File
import java.io.IOException
import java.util.concurrent.Executors
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.getAndUpdate
import kotlinx.coroutines.flow.update
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer

/** Settings and history, kept in private files on the phone. */
class Store(private val folder: File) {
    private val writer = Executors.newSingleThreadExecutor()
    private val settingsFile = AtomicFile(File(folder, "settings.json"))
    private val historyFile = AtomicFile(File(folder, "history.json"))
    private val historyFormat = ListSerializer(HistoryEntry.serializer())
    private val recordings = File(folder, "recordings").apply { mkdirs() }

    private val _settings = MutableStateFlow(read(settingsFile, Settings.serializer()) ?: Settings())
    val settings: StateFlow<Settings> = _settings.asStateFlow()

    private val _history = MutableStateFlow(read(historyFile, historyFormat).orEmpty())
    val history: StateFlow<List<HistoryEntry>> = _history.asStateFlow()

    init {
        if (!_settings.value.keepHistory) forgetFailed()
        val wanted = _history.value.mapNotNull { it.recording }.toSet()
        recordings.listFiles()?.filter { it.name !in wanted }?.forEach { it.delete() }
    }

    fun change(edit: (Settings) -> Settings) {
        val kept = _settings.getAndUpdate(edit).keepHistory
        save(settingsFile, Settings.serializer()) { _settings.value }
        if (!_settings.value.keepHistory) {
            if (kept) clearHistory() else editHistory { list -> list.filter { it.failed } }
        }
    }

    fun remember(entry: HistoryEntry) {
        if (_settings.value.keepHistory || entry.failed) editHistory { it.with(entry) } else forget(entry.id)
    }

    /** Keeps the wordings of a dictation for undo, if history is on. */
    fun rewrote(id: Long, edit: (HistoryEntry) -> HistoryEntry) = editHistory { list -> list.map { if (it.id == id) edit(it) else it } }

    fun forget(id: Long) = editHistory { list -> list.filterNot { it.id == id } }

    /** Drops the recordings that could not be written, with the sound in them. */
    fun forgetFailed() {
        if (_history.value.any { it.failed }) editHistory { list -> list.filterNot { it.failed } }
    }

    /** Also what could not be read any more and was set aside. */
    fun clearHistory() {
        editHistory { emptyList() }
        damaged(historyFile).delete()
    }

    fun recordingFile(name: String): File = File(recordings, name)

    private fun editHistory(edit: (List<HistoryEntry>) -> List<HistoryEntry>) {
        val before = _history.value
        _history.update(edit)
        val kept = _history.value.mapNotNull { it.recording }.toSet()
        before.mapNotNull { it.recording }.filter { it !in kept }.forEach { recordingFile(it).delete() }
        save(historyFile, historyFormat) { _history.value }
    }

    private fun <T> read(file: AtomicFile, format: KSerializer<T>): T? = try {
        json.decodeFromString(format, file.readFully().decodeToString())
    } catch (_: java.io.FileNotFoundException) {
        null
    } catch (error: IOException) {
        keepDamaged(file, error)
    } catch (error: IllegalArgumentException) {
        keepDamaged(file, error)
    }

    /** Sets an unreadable file aside, so a later save does not destroy what it held. */
    private fun keepDamaged(file: AtomicFile, error: Exception): Nothing? {
        report("${file.baseFile.name} could not be read", error)
        file.baseFile.renameTo(damaged(file))
        return null
    }

    private fun damaged(file: AtomicFile) = File(folder, "${file.baseFile.name}.damaged")

    private fun <T> save(file: AtomicFile, format: KSerializer<T>, value: () -> T) {
        writer.execute {
            val out = file.startWrite()
            try {
                out.write(json.encodeToString(format, value()).encodeToByteArray())
                file.finishWrite(out)
            } catch (error: IOException) {
                file.failWrite(out)
                report("Could not save ${file.baseFile.name}", error)
            }
        }
    }
}
