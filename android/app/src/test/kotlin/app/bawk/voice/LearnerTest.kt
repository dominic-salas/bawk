package app.bawk.voice

import app.bawk.voice.core.Suggestion
import app.bawk.voice.service.Learner
import org.junit.Assert.assertEquals
import org.junit.Test

class LearnerTest {
    private val found = mutableListOf<Suggestion>()
    private val learner = Learner { found += it }

    private fun type(vararg texts: String) = texts.forEach { learner.onTextChanged("chat", it) }

    @Test fun `words selected and replaced by an abbreviation are learned when the message is sent`() {
        learner.watch("ok talk to you soon", "chat")
        type("ok t", "ok tt", "ok tty", "ok ttys", "", "a new message that is typed by hand")
        assertEquals(listOf(Suggestion("talk to you soon", "ttys")), found)
    }

    @Test fun `a whole message can be deleted and abbreviated`() {
        learner.watch("for your information", "chat")
        type("", "f", "fy", "fyi")
        learner.settle()
        assertEquals(listOf(Suggestion("for your information", "fyi")), found)
    }

    @Test fun `the start of another word is not an abbreviation`() {
        learner.watch("the good news", "chat")
        type("the good news", "", "g", "gn", "gna", "gnar")
        learner.settle()
        assertEquals(emptyList<Suggestion>(), found)
    }

    @Test fun `sending without a fix teaches nothing`() {
        learner.watch("for your information", "chat")
        type("for your information", "", "ok", "ok sounds good to me")
        learner.settle()
        assertEquals(emptyList<Suggestion>(), found)
    }
}
