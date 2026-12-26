package app.bawk.voice.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class ToneTest {
    @Test fun `categories start with the expected styles`() {
        val s = Settings()
        assertEquals(Tone(Category.PERSONAL, Style.CASUAL), AppRules.toneFor("com.whatsapp", s))
        assertEquals(Tone(Category.WORK, Style.FORMAL), AppRules.toneFor("com.Slack", s))
        assertEquals(Tone(Category.EMAIL, Style.FORMAL), AppRules.toneFor("com.google.android.gm", s))
        assertEquals(Tone(Category.OTHER, Style.FORMAL), AppRules.toneFor("unknown.app", s))
    }

    @Test fun `category style applies to its apps and one app can differ`() {
        val s = Settings(
            styles = mapOf(Category.PERSONAL to Style.VERY_CASUAL),
            apps = mapOf("com.discord" to AppRule(style = Style.FORMAL), "a.b" to AppRule(category = Category.WORK)),
        )
        assertEquals(Style.VERY_CASUAL, AppRules.toneFor("com.whatsapp", s).style)
        assertEquals(Style.FORMAL, AppRules.toneFor("com.discord", s).style)
        assertEquals(Tone(Category.WORK, Style.FORMAL), AppRules.toneFor("a.b", s))
    }

    @Test fun `a style the category does not offer is ignored`() {
        val s = Settings(apps = mapOf("com.Slack" to AppRule(style = Style.VERY_CASUAL)))
        assertEquals(Style.FORMAL, AppRules.toneFor("com.Slack", s).style)
    }

    @Test fun `money and password apps are off until turned on`() {
        assertFalse(AppRules.isEnabled("com.example.mobilebanking", emptyMap()))
        assertFalse(AppRules.isEnabled("com.x8bit.bitwarden", emptyMap()))
        assertTrue(AppRules.isEnabled("com.whatsapp", emptyMap()))
        assertTrue(AppRules.isEnabled("com.td", mapOf("com.td" to AppRule(enabled = true))))
        assertFalse(AppRules.isEnabled("com.whatsapp", mapOf("com.whatsapp" to AppRule(enabled = false))))
    }
}

class FieldGuardTest {
    @Test fun `password types are refused`() {
        for (type in listOf(0x81, 0x91, 0xe1, 0x12)) assertTrue(FieldGuard.isSecret(type, false), "type $type")
        assertTrue(FieldGuard.isSecret(1, true))
    }

    @Test fun `labels that ask for secrets are refused`() {
        for (label in listOf("PIN", "Enter password", "pin_entry", "loginPassword", "Security code", "CVV", "Card number", "One-time code", "6-digit code", "Enter the code", "Code",
            "passCode", "PINInput", "PINCode", "OTPCode", "CVVField", "pin1", "otp1", "cvv2", "verification-code", "card-number", "2FA", "smsCode"))
            assertTrue(FieldGuard.isSecret(1, false, label), label)
    }

    @Test fun `ordinary fields are allowed`() {
        for (label in listOf("Message", "Spin the wheel", "Opinion", "Search", "Shipping address", "Write some code", "Postal code", "Phone number", "iPhone 15", "Pinterest", "address1", null))
            assertFalse(FieldGuard.isSecret(1, false, label), "$label")
        assertFalse(FieldGuard.isSecret(0x21, false), "email address")
        assertFalse(FieldGuard.isSecret(2, false), "number")
    }
}

class JoiningTest {
    @Test fun `spacing and capitals fit the cursor`() {
        assertEquals("The end.", Joining.fit("The end.", "", null))
        assertEquals(" The end.", Joining.fit("The end.", "Hello.", null))
        assertEquals("The end.", Joining.fit("The end.", "Hello. ", null))
        assertEquals(" the end.", Joining.fit("The end.", "This is", null))
        assertEquals("the end.", Joining.fit("The end.", "This is ", null))
        assertEquals("The end.", Joining.fit("The end.", "This is\n", null))
        assertEquals("Sam said so ", Joining.fit("Sam said so", "and ", "then"))
        assertEquals("I agree", Joining.fit("I agree", "and ", ""))
        assertEquals("yes", Joining.fit("yes", "(", ")"))
        assertEquals(", ok", Joining.fit(", ok", "well", null))
    }
}

class CorrectionsTest {
    private fun s(a: String, b: String) = Suggestion(a, b)

    @Test fun `spelling fixes are found`() {
        assertEquals(listOf(s("air table", "Airtable")), Corrections.find("I use air table daily.", "I use Airtable daily."))
        assertEquals(listOf(s("podpress", "PodPress")), Corrections.find("my podpress goggles", "my PodPress goggles"))
        assertEquals(listOf(s("Catherine", "Kathryn")), Corrections.find("Ask Catherine now", "Hi. Ask Kathryn now please"))
    }

    @Test fun `changes of mind and ordinary edits are not`() {
        assertEquals(emptyList(), Corrections.find("Buy the red car today", "Buy the blue car today"))
        assertEquals(emptyList(), Corrections.find("See you there at 5", "See you there at 6"))
        assertEquals(emptyList(), Corrections.find("The plan is good", "the plan is good"))
        assertEquals(emptyList(), Corrections.find("I will go now", ""))
        assertEquals(emptyList(), Corrections.find("I will go now", "Something else entirely here"))
        assertEquals(emptyList(), Corrections.find("I will go", "I will go tomorrow with Sam"))
    }
}

class SettingsTest {
    @Test fun `accepting a suggestion teaches the dictionary once`() {
        val fix = Suggestion("air table", "Airtable")
        val s = Settings().suggest(listOf(fix)).accept(fix)
        assertEquals(listOf(Term("Airtable", listOf("air table"))), s.dictionary)
        assertEquals(s, s.suggest(listOf(fix)))
        val dismissed = Settings().suggest(listOf(fix)).dismiss(fix)
        assertEquals(dismissed, dismissed.suggest(listOf(fix)))
    }

    @Test fun `a backup brings back everything but the snooze`() {
        val mine = Settings(dictionary = listOf(Term("A")), snoozedUntil = 5)
        val file = json.encodeToString(Settings.serializer(), mine.forBackup())
        val back = Settings(snoozedUntil = 9).restoredFrom(json.decodeFromString(Settings.serializer(), file))
        assertEquals(mine.copy(snoozedUntil = 9), back)
    }

    @Test fun `history keeps the newest entries`() {
        var list = emptyList<HistoryEntry>()
        for (i in 1L..600) list = list.with(HistoryEntry(i, "a", "t$i"))
        assertEquals(HISTORY_LIMIT, list.size)
        assertEquals(600, list.first().id)
        assertEquals("new", list.with(HistoryEntry(600, "a", "new")).first().text)
    }
}
