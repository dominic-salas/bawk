package app.bawk.voice.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class CommandTest {
    @Test
    fun `press send counts only at the end`() {
        for (one in listOf("Undo.", "undo", "Undo that.", "Un-do")) assertEquals(true, Command.isUndo(one), one)
        assertEquals(false, Command.isUndo("Undo the last commit."))
        assertEquals("omw", Command.withoutSend("omw\npress send"))
        assertEquals("I'm there", Command.withoutSend("I'm there and hit send"))
        assertEquals("", Command.withoutSend("Press send."))
        for (text in listOf("press send when ur done", "ok send it", "I didn't send", "compress send")) assertNull(Command.withoutSend(text), text)
    }

    @Test
    fun `lines are separate messages, lists are not`() {
        assertEquals(listOf("idk", "maybe"), Command.messages("idk\nmaybe"))
        assertEquals(1, Command.messages("- milk\n- eggs").size)
    }

    @Test
    fun `restyling and undoing need the whole dictation`() {
        assertEquals(Style.FORMAL, Command.style("Make it formal."))
        assertEquals(Style.CASUAL, Command.style("make that casual"))
        assertNull(Command.style("Make it polite."))
        assertNull(Command.style("Make it formal for the wedding."))
        assertTrue(Command.isUndo("Scratch that."))
        assertFalse(Command.isUndo("Don't scratch that."))
    }

    @Test
    fun `send buttons are told apart from other sending`() {
        for (label in listOf("Send", "Send message", "Send end-to-end encrypted message")) assertTrue(FieldGuard.isSend(label), label)
        for (label in listOf("Send a photo", "Send feedback", "Resend", "Send gift", null)) assertFalse(FieldGuard.isSend(label), label)
    }

    @Test
    fun `chat text can be made formal`() {
        val full = app.bawk.voice.core.style.ShortForms.inFull("idk if ur coming tmrw, lmk bc I'm omw rn")
        assertEquals("I don't know if you're coming tomorrow, let me know because I'm on my way right now", full)
    }

    @Test
    fun `websites pick the tone in a browser`() {
        val s = Settings()
        assertEquals(Tone(Category.PERSONAL, Style.CASUAL), AppRules.toneFor("com.android.chrome", s, "discord.com/channels/1"))
        assertEquals(Category.EMAIL, AppRules.toneFor("com.android.chrome", s, "https://mail.google.com/mail").category)
        assertEquals(Category.OTHER, AppRules.toneFor("com.android.chrome", s, "notdiscord.com").category)
        val rule = s.copy(apps = mapOf("com.android.chrome" to AppRule(category = Category.WORK)))
        assertEquals(Category.WORK, AppRules.toneFor("com.android.chrome", rule, "discord.com").category)
    }

    @Test
    fun `a message is only sent while the chat is still open`() {
        val chrome = "com.android.chrome"
        assertTrue(AppRules.maySend(Category.PERSONAL, "com.whatsapp", Settings()))
        assertTrue(AppRules.maySend(Category.PERSONAL, chrome, Settings(), "discord.com/channels/1"))
        assertFalse(AppRules.maySend(Category.PERSONAL, chrome, Settings(), "example.com/form"))
        assertFalse(AppRules.maySend(Category.OTHER, chrome, Settings(), "discord.com/channels/1"))
    }

    @Test
    fun `a short form typed back in full twice is turned off`() {
        val fix = Corrections.find("see you tmrw then", "see you tomorrow then")
        val once = Settings().suggest(fix)
        assertTrue(once.withoutShorts.isEmpty() && once.suggestions.isEmpty())
        assertEquals(setOf("tomorrow"), once.suggest(fix).withoutShorts)
        val own = Settings(shorts = listOf(Short("talk to you soon", "ttys")))
        val back = Corrections.find("ok ttys", "ok talk to you soon")
        assertTrue(own.suggest(back).suggest(back).shorts.isEmpty())
    }

    @Test
    fun `something learned from one fix is forgotten after one`() {
        val own = Settings(shorts = listOf(Short("talk to you soon", "ttys")))
        assertTrue(own.suggest(Corrections.find("ok ttys", "ok talk to you soon")).shorts.isEmpty())
    }
}
