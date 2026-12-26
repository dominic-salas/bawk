package app.bawk.voice.core

/** Refuses fields that hold secrets. Values follow android.text.InputType. */
object FieldGuard {
    private const val CLASS_MASK = 0x0000000f
    private const val VARIATION_MASK = 0x00000ff0
    private const val CLASS_TEXT = 1
    private const val CLASS_NUMBER = 2
    private val passwordText = setOf(0x80, 0x90, 0xe0)
    private const val PASSWORD_NUMBER = 0x10

    private val secretWords = Regex(
        """\b(pass ?(word|code|phrase)|pin(code)?|otp(code)?|cvv|cvc|csc|2 ?fa|mot de passe)\b""" +
            """|\b(security|verification|one[- ]time|auth(entication)?|recovery|backup|sms) (code|key)\b""" +
            """|\b(card|account|social insurance|social security|routing|sin|ssn) (number|no)\b|\bssn\b""" +
            """|\b(\d|four|six|eight)[- ]digit\b|^\W*(enter |type )?(the |your )?(sms )?code[\W\d]*$""",
        RegexOption.IGNORE_CASE,
    )

    /** "PINInput", "loginPassword", "otp1" and "card-number" are more words than one. */
    private val joined = Regex("""(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])|[_-]+""")

    private val send = Regex("""send(?: (?:now|message|sms|mms|rcs|sms message|encrypted message|end-to-end encrypted message|rcs message))?""", RegexOption.IGNORE_CASE)

    /** True for the label of a chat's send button, and not for "Send a photo" or "Send feedback". */
    fun isSend(label: CharSequence?): Boolean = label != null && send.matches(label.trim())

    /** A box for digits only, which can't help with spelling names. */
    fun isNumber(inputType: Int): Boolean = inputType and CLASS_MASK == CLASS_NUMBER

    fun isSecret(inputType: Int, markedPassword: Boolean, vararg labels: CharSequence?): Boolean {
        if (markedPassword) return true
        val variation = inputType and VARIATION_MASK
        val secretType = when (inputType and CLASS_MASK) {
            CLASS_TEXT -> variation in passwordText
            CLASS_NUMBER -> variation == PASSWORD_NUMBER
            else -> false
        }
        return secretType || labels.any { label ->
            label != null && (secretWords.containsMatchIn(label) || secretWords.containsMatchIn(label.replace(joined, " ")))
        }
    }
}
