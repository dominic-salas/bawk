package app.bawk.voice.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class TypedHistoryTest {
    private var history = TypedHistory()
    private val tone = Tone(Category.PERSONAL, Style.TEXTING)
    private var field = ""

    private fun now(from: Int = field.length, to: Int = from) = FieldText("chat", "chat/1", field, from, to)

    /** Dictates [text] at the end, or over [over]. */
    private fun type(text: String, over: String = "") {
        val end = if (over.isEmpty()) {
            field += (if (field.isEmpty()) "" else " ") + text
            field.length
        } else field.indexOf(over).let { at -> field = field.replaceRange(at, at + over.length, text); at + text.length }
        history.add(1, "chat", text, text, tone, over, now(end))
    }

    /** The person changes the field by hand, one step after the other. */
    private fun byHand(vararg texts: String) = texts.forEach { field = it; history.follow("chat/1", it) }

    private fun restyle(new: String, from: Int = field.length, to: Int = from) {
        val found = history.find(now(from, to))!!
        field = field.replaceRange(found.start, found.end, new)
        history.changed(found, new)
    }

    private fun undo(from: Int = field.length, to: Int = from): String? {
        val found = history.find(now(from, to)) ?: return null
        field = field.replaceRange(found.cut, found.before)
        history.undone(found)
        return field
    }

    @Test fun `undo goes back one step each time`() {
        type("omw rn"); type("lmk"); restyle("see you soon"); restyle("talk later")
        assertEquals("omw rn see you soon", undo())
        assertEquals("omw rn lmk", undo())
        assertEquals("omw rn", undo())
        assertEquals("", undo())
        assertNull(undo())
    }

    @Test fun `words typed by hand stay`() {
        type("I'm on my way"); byHand("$field to", "$field to the store. brb")
        assertEquals("to the store. brb", undo())
        field = ""; type("see you"); byHand("see them")
        assertNull(undo())
    }

    @Test fun `the same word typed by hand is never taken`() {
        type("ok"); byHand("o", "", "s", "sure ok")
        assertNull(undo()); assertNull(undo(0, 7))
        byHand(""); type("ok"); byHand("ok ok", "ok ok ok"); byHand("k ok ok", " ok ok")
        assertNull(undo())
        field = "thanks"; history = TypedHistory(listOf(HistoryEntry(1, "chat", "thanks", undone = false)))
        assertNull(undo(0, 6))
        field = ""; type("ok"); byHand("ok ok"); byHand("ok")
        assertNull(undo())
    }

    @Test fun `short words are found again wherever they moved`() {
        type("ok"); byHand("h ok", "hey ok", "hey ok o", "hey ok ok", "hey ok ok then")
        assertEquals("hey ok then", undo())
        assertNull(undo())
    }

    @Test fun `each of two equal dictations goes back to its own text`() {
        field = "one two"; type("ok", over = "one"); type("ok", over = "two")
        assertEquals("one ok", undo(0, 2))
        assertEquals("one two", undo())
        assertNull(undo())
    }

    @Test fun `several edits at once lose a short piece but not a long one`() {
        type("see you there later"); byHand("hey see you there later ok")
        assertEquals("hey ok", undo())
        field = ""; type("ok"); byHand("hey ok then")
        assertNull(undo())
    }

    @Test fun `small differences don't matter, but an emoji added by hand does`() {
        type("omw, lmk when ur there 🙃"); byHand("hey Omw lmk  when ur there 🙃 ok")
        assertEquals("hey ok", undo(3))
        field = ""; type("omw lmk when ur there"); byHand("omw 😂 lmk when ur there")
        assertNull(undo())
    }

    @Test fun `highlighted text goes back, whatever came after it`() {
        type("meet at 7"); restyle("pull up at 7"); type("ok"); type("bring chips")
        assertEquals("meet at 7 ok bring chips", undo(2, 9))
        assertEquals("ok bring chips", undo(0, 9))
        assertEquals("ok", undo(3, 14))
    }

    @Test fun `a sent message is only undone when it is highlighted`() {
        type("ok see you"); history.cleared("chat"); field = "ok see you"
        assertNull(undo())
        assertEquals("", undo(0, 10))
    }

    @Test fun `an old message with a new wording can be undone at once`() {
        type("meet at 7"); history.cleared("chat"); field = "meet at 7"
        restyle("pull up at 7", 0, 9)
        assertEquals("meet at 7", undo())
    }

    @Test fun `talking over selected text brings that text back`() {
        field = "old words"; type("new words", over = "old words")
        assertEquals("old words", undo())
        assertNull(undo())
        field = ""; type("first one"); type("second one", over = "first one")
        assertEquals("first one", undo())
        assertEquals("", undo())
    }

    @Test fun `another field of the same app is left alone`() {
        type("ok")
        assertNull(history.find(FieldText("chat", "chat/2", "ok", 2, 2)))
        assertEquals("", undo())
    }

    @Test fun `when the place is not known, only longer text counts, and only once`() {
        fun seen(text: String) = FieldText("chat", "chat/1", text, text.length, text.length, whole = false)
        history.add(1, "chat", "ok", "", tone, "", null)
        assertNull(history.find(seen("ok")))
        history.add(2, "chat", "see you at 7", "", tone, "", null)
        assertEquals(0, history.find(seen("see you at 7"))?.start)
        assertNull(history.find(seen("see you at 7 see you at 7")))
    }

    @Test fun `after a restart, highlighted text still goes back`() {
        history = TypedHistory(listOf(
            HistoryEntry(5, "chat", "pull up at 7", versions = listOf("meet at 7", "pull up at 7")), HistoryEntry(6, "chat", "the old one"),
            HistoryEntry(7, "chat", "taken out again", undone = true),
        ))
        field = "pull up at 7 the old one taken out again"
        assertNull(undo())
        assertNull(undo(26, 30))
        assertEquals("meet at 7 the old one taken out again", undo(0, 12))
        assertEquals("meet at 7 taken out again", undo(10, 21))
    }

    @Test fun `an empty field counts as empty, whatever hint it shows`() {
        assertEquals("", TypedHistory.afterChange("Message", 5, 5, 0))
        assertEquals("Mess", TypedHistory.afterChange("Mess", 5, 1, 0))
        assertEquals("a", TypedHistory.afterChange("a", 0, 0, 1))
        assertEquals("a", TypedHistory.afterChange("a", null, 0, 0))
        assertEquals("a", TypedHistory.afterChange("a", 0, -1, -1))
    }

    // The cases below came out of a review.

    @Test fun `only what stood right there comes back to life`() {
        type("yes"); history.cleared("chat"); byHand("yes")
        field = "yes"; type("no", over = "yes")
        assertEquals("yes", undo())
        assertNull(undo())
    }

    @Test fun `the same words typed in another field are left alone`() {
        type("on my way home")
        val search = "told him on my way home"
        assertNull(history.find(FieldText("chat", "chat/2", search, search.length, search.length)))
        assertEquals("", undo())
    }

    @Test fun `one highlighted word does not stand for an older dictation around it`() {
        type("im on my way home"); restyle("on my way home"); history.cleared("chat")
        field = "he is on my way home now"
        assertNull(undo(16, 20))
        assertEquals("he is im on my way home now", undo(6, 20))
        field = ""; history = TypedHistory(); type("im on my way home"); restyle("on my way home")
        assertEquals("im on my way home", undo(10, 14))
    }

    @Test fun `an equal word from before is not taken for one that has not landed yet`() {
        val early = FieldText("chat", "chat/1", "ok hello", 8, 8)
        assertEquals(false, history.hasLanded("ok", early))
        assertEquals(true, history.hasLanded("Ok.", FieldText("chat", "chat/1", "ok hello ok. ", 13, 13)))
        history.add(1, "chat", "ok", "ok", tone, "", early)
        field = "ok hello ok"
        assertNull(undo())
    }

    @Test fun `new text that happens to hold the same word is not the dictation`() {
        type("hello"); byHand("hi, say hello!")
        assertNull(undo())
        field = ""; type("see you soon"); byHand("see you soon ", "see you soon s", "see you soon see you soon", "see you soon")
        assertNull(undo())
        field = ""; type("ok"); byHand("ok then ok")
        assertNull(undo())
    }

    @Test fun `dictating the same word twice keeps both`() {
        type("ok"); type("ok")
        assertEquals("ok", undo())
        assertEquals("", undo())
    }

    @Test fun `punctuation added by hand is not lost`() {
        type("we lost the match"); byHand("we lost! the match", "we lost!!! the match")
        assertNull(undo())
        byHand("we lost the match")
        assertEquals("", undo())
        field = ""; type("yo, don't go"); byHand("yo don't go", "yo don’t go")
        assertEquals("", undo())
    }
}
