package app.bawk.voice.core

import app.bawk.voice.core.style.ShortForms
import app.bawk.voice.core.style.Spelling
import kotlin.test.Test
import kotlin.test.assertEquals

class StyleTest {
    private val texting = Tone(Category.PERSONAL, Style.TEXTING)
    private val email = Tone(Category.EMAIL, Style.FORMAL)

    private fun check(tone: Tone, vararg cases: Pair<String, String>, habits: ChatHabits = ChatHabits(), spelling: Spelling = Spelling.AMERICAN) {
        for ((said, wanted) in cases) assertEquals(wanted, Cleanup.process(said, tone, habits = habits, spelling = spelling), said)
    }

    @Test
    fun `texting uses short forms and small letters`() = check(
        texting,
        "I don't know, let me know." to "idk lmk",
        "By the way, I'm on my way." to "btw i'm omw",
        "Can we meet tomorrow at 5 PM?" to "can we meet tmrw at 5pm?",
        "Three people came." to "3 people came",
        "It's 100 kilometers per hour." to "it's 100 km/h",
    )

    @Test
    fun `short forms are only used where they keep the meaning`() = check(
        texting,
        "I could tell by the way he walks." to "i could tell by the way he walks",
        "He let me know yesterday." to "he let me know yesterday",
        "He promised to be honest." to "he promised to be honest",
        "Take a right now." to "take a right now",
        "He's the kind of guy who helps." to "he's the kind of guy who helps",
        "I don't know him." to "i don't know him",
        "It was a good cause." to "it was a good cause",
        "He's just kidding himself." to "he's just kidding himself",
        "I had to thank you." to "i had to thank you",
    )

    @Test
    fun `the shortest forms are a choice, and own forms win`() {
        check(texting, "Are you there, please?" to "r u there plz?", habits = ChatHabits(veryShort = true))
        check(
            texting, "Talk to you soon, by the way." to "ttys by the way",
            habits = ChatHabits(shorts = listOf(Short("talk to you soon", "ttys")), without = setOf("by the way")),
        )
        assertEquals(ShortForms.builtIn.size, ShortForms.builtIn.map { it.said }.toSet().size)
    }

    @Test
    fun `other styles keep the full words`() {
        check(Tone(Category.PERSONAL, Style.CASUAL), "I don't know, let me know." to "I don't know let me know")
        check(Tone(Category.WORK, Style.FORMAL), "I'm gonna be late, by the way" to "I'm going to be late, by the way.")
    }

    @Test
    fun `an email gets its greeting and sign-off on their own lines`() = check(
        email,
        "Hi Sarah, could we move it to 2 PM? Thanks, Alex." to "Hi Sarah,\n\nCould we move it to 2 PM?\n\nThanks,\nAlex",
        "That's great. Thanks." to "That's great. Thanks.",
        "Hello, I hope you are well. Best regards, Alex Kim." to "Hello,\n\nI hope you are well.\n\nBest regards,\nAlex Kim",
        "It works. Thanks, I will try it." to "It works. Thanks, I will try it.",
    )

    @Test
    fun `spelling follows the setting`() {
        val said = "The color of the center is gray, I realize."
        check(email, said to said)
        check(email, said to "The colour of the centre is grey, I realize.", spelling = Spelling.CANADIAN)
        check(email, said to "The colour of the centre is grey, I realise.", spelling = Spelling.BRITISH)
        check(email, "See color.com or size it." to "See color.com or size it.", spelling = Spelling.BRITISH)
    }

    @Test
    fun `mishearings that the words around them settle`() = check(
        email,
        "See you to morrow at 2.30." to "See you tomorrow at 2:30.",
        "Set it to 2.30 volts." to "Set it to 2.30 volts.",
        "Meet me at 645." to "Meet me at 6:45.",
        "It is 5 miles, sorry, 5 kilometers away." to "It is 5 kilometers away.",
    )

    @Test
    fun `a saved text can need the whole dictation`() {
        val saved = listOf(Snippet("my address, home address", "12 Example St", alone = true))
        assertEquals("12 Example St", Cleanup.process("Type my address.", texting, snippets = saved))
        assertEquals("i'll send my address", Cleanup.process("I'll send my address.", texting, snippets = saved))
    }
}
