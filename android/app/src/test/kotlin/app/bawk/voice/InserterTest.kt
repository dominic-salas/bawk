package app.bawk.voice

import app.bawk.voice.service.Box
import app.bawk.voice.service.Boxes
import app.bawk.voice.service.Field
import app.bawk.voice.service.Insertion
import app.bawk.voice.service.Inserter
import app.bawk.voice.service.Look
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

private const val CHAT = "chat"

class InserterTest {
    /** A phone with one field in front, which can turn into another one at any look. */
    private class Phone(var text: String = "", var field: Field = Field(CHAT, secret = false)) : Boxes {
        var from = text.length
        var to = text.length
        var key = "a"
        var dead = false
        var says = true
        var onLook: () -> Unit = {}

        private inner class Screen(private val works: Boolean) : Box {
            override val key = this@Phone.key
            override fun look(far: Int): Look? {
                onLook()
                return if (works && says) Look(text, from, to, 0, true) else null
            }
            override fun write(text: String) = replace(from, to, text)
            override fun replace(from: Int, to: Int, text: String): Boolean {
                if (!works) return true
                this@Phone.text = this@Phone.text.replaceRange(from, to, text)
                moveTo(from + text.length)
                return true
            }
            override fun replaceBefore(count: Int, text: String) = replace(from - count, from, text)
            override fun moveTo(cursor: Int) { from = cursor; to = cursor }
        }

        override fun box(packageName: String): Box? = Screen(works = !dead).takeIf { field.takes(packageName) }
        override fun plainBox(packageName: String): Box? = Screen(works = true).takeIf { field.takes(packageName) }
    }

    private val secret = Field(CHAT, secret = true)
    private val other = Field("bank", secret = false)

    @Test fun `text goes in at the cursor and over a selection`() = runBlocking {
        val phone = Phone("see you there")
        phone.from = 4; phone.to = 7
        assertEquals(Insertion.DONE, Inserter(phone).insert("them", CHAT))
        assertEquals("see them there", phone.text)
    }

    @Test fun `nothing is typed, read or changed in a password field or another app`() = runBlocking {
        for (field in listOf(secret, other)) {
            val phone = Phone("hunter2", field)
            val inserter = Inserter(phone)
            assertEquals(Insertion.FAILED, inserter.insert("hello", CHAT))
            assertNull(inserter.around(CHAT))
            assertEquals("", inserter.selected(CHAT))
            assertFalse(inserter.waitUntilEmpty(CHAT))
            assertEquals("hunter2", phone.text)
        }
    }

    @Test fun `the slow second way checks the field again`() = runBlocking {
        for (field in listOf(secret, other)) {
            // A connection that leads nowhere, and the cursor moves while that is found out.
            val phone = Phone("x").apply { dead = true }
            var looks = 0
            phone.onLook = { if (++looks == 5) phone.field = field }
            Inserter(phone).insert("hello", CHAT)
            assertEquals("x", phone.text)
        }
        val phone = Phone("x").apply { dead = true }
        assertEquals(Insertion.DONE, Inserter(phone).insert("hello", CHAT))
        assertEquals("x hello", phone.text)
    }

    @Test fun `undo leaves a field alone that has changed since it was read`() = runBlocking {
        for (change in listOf<(Phone) -> Unit>({ it.field = secret }, { it.field = other }, { it.key = "b" }, { it.text = "hello you" }, { it.from = 0 })) {
            val phone = Phone("hello there")
            val inserter = Inserter(phone)
            val around = inserter.around(CHAT)
            assertNotNull(around)
            change(phone)
            val before = phone.text
            assertFalse(inserter.swap(around!!, 0..4, ""))
            assertEquals(before, phone.text)
        }
    }

    @Test fun `a part is swapped and the cursor stays where it was`() = runBlocking {
        val phone = Phone("hello there")
        val inserter = Inserter(phone)
        assertTrue(inserter.swap(inserter.around(CHAT)!!, 0..4, "hi"))
        assertEquals("hi there", phone.text)
        assertEquals(phone.text.length, phone.from)
    }
}
