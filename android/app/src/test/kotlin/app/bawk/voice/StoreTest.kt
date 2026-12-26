package app.bawk.voice

import app.bawk.voice.core.HistoryEntry
import app.bawk.voice.core.Term
import app.bawk.voice.data.Store
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class StoreTest {
    @get:Rule val folder = TemporaryFolder()

    private fun waitFor(what: () -> Boolean) {
        val end = System.currentTimeMillis() + 3_000
        while (!what() && System.currentTimeMillis() < end) Thread.sleep(20)
        assertTrue(what())
    }

    @Test fun `changes survive a restart`() {
        val store = Store(folder.root)
        store.change { it.withTerm(Term("Kathryn")) }
        store.remember(HistoryEntry(1, "a", "hello"))
        waitFor { Store(folder.root).run { settings.value.dictionary.size == 1 && history.value.size == 1 } }
    }

    @Test fun `a damaged file is set aside, not lost`() {
        File(folder.root, "settings.json").writeText("{broken")
        assertTrue(Store(folder.root).settings.value.dictionary.isEmpty())
        assertEquals("{broken", File(folder.root, "settings.json.damaged").readText())
    }

    @Test fun `erasing the history also erases a damaged one`() {
        File(folder.root, "history.json").writeText("{broken")
        val store = Store(folder.root)
        assertTrue(File(folder.root, "history.json.damaged").exists())
        store.clearHistory()
        assertFalse(File(folder.root, "history.json.damaged").exists())
    }

    @Test fun `turning history off deletes the texts and the kept recordings`() {
        val store = Store(folder.root)
        store.recordingFile("2.pcm").writeText("audio")
        store.remember(HistoryEntry(1, "a", "hello"))
        store.remember(HistoryEntry(2, "a", "", recording = "2.pcm"))
        store.change { it.copy(keepHistory = false) }
        assertTrue(store.history.value.isEmpty())
        assertFalse(store.recordingFile("2.pcm").exists())
    }

    @Test fun `without a history a failed recording is kept only until it is given up`() {
        val store = Store(folder.root)
        store.change { it.copy(keepHistory = false) }
        store.recordingFile("2.pcm").writeText("audio")
        store.remember(HistoryEntry(2, "a", "", recording = "2.pcm"))
        store.change { it.copy(learnFromFixes = false) }
        assertEquals(listOf(2L), store.history.value.map { it.id })
        store.forgetFailed()
        assertTrue(store.history.value.isEmpty())
        assertFalse(store.recordingFile("2.pcm").exists())
    }
}
