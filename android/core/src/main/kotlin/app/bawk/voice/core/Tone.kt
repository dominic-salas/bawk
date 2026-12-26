package app.bawk.voice.core

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
enum class Style(val label: String) {
    /** Very casual, with short forms. */
    @SerialName("texting") TEXTING("Texting"),
    @SerialName("formal") FORMAL("Formal"),
    @SerialName("casual") CASUAL("Casual"),
    @SerialName("very_casual") VERY_CASUAL("Very casual"),
    @SerialName("excited") EXCITED("Excited"),
}

@Serializable
enum class Category(val label: String, val styles: List<Style>, val defaultStyle: Style) {
    @SerialName("personal")
    PERSONAL("Personal", listOf(Style.TEXTING, Style.VERY_CASUAL, Style.CASUAL, Style.FORMAL), Style.CASUAL),

    @SerialName("work")
    WORK("Work", listOf(Style.FORMAL, Style.CASUAL, Style.EXCITED), Style.FORMAL),

    @SerialName("email")
    EMAIL("Email", listOf(Style.FORMAL, Style.CASUAL, Style.EXCITED), Style.FORMAL),

    @SerialName("other")
    OTHER("Other", listOf(Style.FORMAL, Style.CASUAL, Style.EXCITED), Style.FORMAL),
}

/** What the person chose for one app. A null field follows the default. */
@Serializable
data class AppRule(
    val category: Category? = null,
    val style: Style? = null,
    val enabled: Boolean? = null,
)

data class Tone(val category: Category, val style: Style)

/** Decides category, style and whether dictation is allowed, for any app. */
object AppRules {
    private val personal = setOf(
        "com.whatsapp", "com.whatsapp.w4b", "org.telegram.messenger", "org.thoughtcrime.securesms",
        "com.google.android.apps.messaging", "com.samsung.android.messaging", "com.facebook.orca",
        "com.facebook.mlite", "com.instagram.android", "com.snapchat.android", "com.discord",
        "com.viber.voip", "jp.naver.line.android", "com.tencent.mm", "com.kakao.talk",
        "com.beeper.android", "im.vector.app", "io.element.android.x", "com.bumble.app",
        "com.tinder", "co.hinge.app", "com.google.android.apps.tachyon", "com.reddit.frontpage",
        "com.twitter.android", "com.instagram.barcelona", "tv.twitch.android.app", "com.zhiliaoapp.musically",
    )
    private val work = setOf(
        "com.Slack", "com.microsoft.teams", "com.google.android.apps.dynamite", "com.linkedin.android",
        "us.zoom.videomeetings", "com.cisco.wx2.android", "com.mattermost.rn", "chat.rocket.android",
        "com.zulipmobile", "com.asana.app", "com.atlassian.android.jira.core",
    )
    private val email = setOf(
        "com.google.android.gm", "com.google.android.gm.lite", "com.microsoft.office.outlook",
        "com.samsung.android.email.provider", "com.yahoo.mobile.client.android.mail",
        "ch.protonmail.android", "com.readdle.spark", "com.superhuman.mail", "com.fsck.k9",
        "net.thunderbird.android", "eu.faircode.email", "me.bluemail.mail", "com.easilydo.mail",
        "com.fastmail.app", "de.tutao.tutanota",
    )

    // Questions to an assistant need no polish, only to be clear.
    private val assistants = setOf(
        "com.anthropic.claude", "com.openai.chatgpt", "com.google.android.apps.bard", "ai.perplexity.app.android",
    )

    // Money and password apps stay off unless the person turns one on.
    private val private = setOf(
        "com.td", "com.rbc.mobile.android", "com.bmo.mobile", "com.cibc.android.mobi",
        "com.scotiabank.banking", "com.simplii.mobile", "com.desjardins.mobile",
        "com.wealthsimple", "com.wealthsimple.trade", "com.questrade.questmobile",
        "com.chase.sig.android", "com.wf.wellsfargomobile", "com.infonow.bofa", "com.squareup.cash",
        "com.venmo", "com.revolut.revolut", "com.transferwise.android", "com.coinbase.android",
        "com.google.android.apps.walletnfcrel", "com.google.android.apps.nbu.paisa.user",
        "com.x8bit.bitwarden", "com.agilebits.onepassword", "com.onepassword.android",
        "com.lastpass.lpandroid", "com.dashlane", "proton.android.pass", "org.keepassdroid",
        "com.google.android.apps.authenticator2", "com.azure.authenticator", "com.authy.authy",
    )
    private val privateParts = listOf("bank", "paypal", "keepass", "tangerine", "authenticator", "creditunion")

    fun defaultCategory(packageName: String): Category = when (packageName) {
        in personal -> Category.PERSONAL
        in work -> Category.WORK
        in email -> Category.EMAIL
        else -> Category.OTHER
    }

    fun isPrivate(packageName: String): Boolean =
        packageName in private || packageName.lowercase().let { name -> privateParts.any { it in name } }

    fun isEnabled(packageName: String, rules: Map<String, AppRule>): Boolean =
        rules[packageName]?.enabled ?: !isPrivate(packageName)

    private fun assistantStyle(packageName: String, settings: Settings): Style? =
        Style.CASUAL.takeIf { packageName in assistants && Category.OTHER !in settings.styles }

    private val personalSites = listOf("discord.com", "messenger.com", "instagram.com", "reddit.com", "whatsapp.com", "x.com", "messages.google.com", "facebook.com", "telegram.org")
    private val workSites = listOf("slack.com", "teams.microsoft.com", "teams.live.com", "linkedin.com", "chat.google.com")
    private val emailSites = listOf("mail.google.com", "outlook.live.com", "outlook.office.com", "outlook.office365.com", "mail.yahoo.com", "mail.proton.me")

    /** The kind of website in a browser's address bar, or null for any other. */
    fun siteCategory(address: String): Category? {
        val host = address.trim().lowercase().substringAfter("://").substringBefore('/').substringBefore(':')
        fun among(sites: List<String>) = sites.any { host == it || host.endsWith(".$it") }
        return when {
            among(personalSites) -> Category.PERSONAL
            among(workSites) -> Category.WORK
            among(emailSites) -> Category.EMAIL
            else -> null
        }
    }

    /** A send button belongs to a message only in a chat. A browser can show another page than when the words were said. */
    fun maySend(said: Category, packageName: String, settings: Settings, site: String = ""): Boolean =
        listOf(said, toneFor(packageName, settings, site).category).all { it == Category.PERSONAL || it == Category.WORK }

    fun toneFor(packageName: String, settings: Settings, site: String = ""): Tone {
        val rule = settings.apps[packageName]
        val category = rule?.category ?: siteCategory(site) ?: defaultCategory(packageName)
        val style = rule?.style?.takeIf { it in category.styles } ?: assistantStyle(packageName, settings) ?: settings.styleOf(category)
        return Tone(category, style)
    }
}
