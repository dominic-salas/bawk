package app.bawk.voice.core.style

import app.bawk.voice.core.ChatHabits
import app.bawk.voice.core.Short
import app.bawk.voice.core.Suggestion
import app.bawk.voice.core.rules.anyCase
import app.bawk.voice.core.rules.group

/** Common short forms for chats. One is only used where the words around it keep their meaning. */
object ShortForms {
    private const val ENDS = """(?= *(?:[.,?!]|$|\n))"""

    // Some phrases are only a greeting or a reply when they open one: "good morning", but not "a really good morning".
    private const val OPENS =
        """(?<=^|[.!?,\n]|[.!?,] |\b(?:yo|hey|hi|hello|bro|man|dude|and|but|so|ok|okay|oh|ah|yeah|yea|yes|nah|no|well|just|then|also|lol|haha|wait|please|now|cus|because) )"""
    // "Try to be honest" is not "tbh".
    private const val MUST =
        """(?<!\b(?:has|have|had|got|gotta|needs?|wants?|wanted|try|tries|tried|trying|going|ought|supposed|used|tryna|gonna|wanna|how|nice|hard|easy|better|best|important|promised?|promises|pays?|learn|learned|chose|choose|decided|expect|expected|hope|hoping|afraid|scared|able|about|enough|him|her|them|me|you|u|people|like|likes|asked|told|agreed) )"""
    // "He let me know" and "Alex let me know" tell what happened. "Let me know" asks for it.
    private const val ASKS =
        """(?<!\b(?:I|he|she|they|we|it|who|didn't|did not|never|nobody|someone|everyone|finally|mom|dad|that|this|which|has|had|have) )(?<!\b(?:he|she|they|it|who|mom|dad) (?:just|then|also|now|even|finally|never) )(?<!(?-i:\b(?!(?:Please|Just|And|So|But|Okay|Ok|Also|Then|Yeah|Yes|No|Oh|Well|Hey|Yo|Now|Or|Can|Could|If|When)\b)[A-Z][a-z]{1,15}) )"""
    // "Good luck", but not "that was just good luck" or "no good luck".
    private const val GREETS = """${OPENS}(?<!\b(?:no|just|so|also|then|and) )"""

    /** [said] is what the app shows. [pattern] is only needed where the words around it matter. */
    private class Form(val said: String, val write: String, pattern: String = Regex.escape(said), val extra: Boolean = false, start: String = """(?<![\w'])""") {
        val matcher = anyCase("""$start(?:$pattern)(?![\w'])""")
    }

    // Longer phrases come before phrases inside them.
    private val forms = listOf(
        Form("what do you mean", "wdym"),
        Form("what do you think", "wdyt", """what do you think$ENDS"""),
        Form("what the fuck", "wtf"),
        Form("what the hell", "wth"),
        Form("what are you doing", "wyd", """what(?:'re| are) you doing(?= *(?:[.,?!]|$|\n|rn\b|right now|later|tonight|tn\b))"""),
        Form("where are you", "wya", """where(?:'re| are) you(?: at)?(?= *(?:[.,?!]|$|\n|rn\b|right now))"""),
        Form("what about you", "wbu", """what about you(?=$ENDS| guys\b)"""),
        Form("how about you", "hbu", """how about you(?=$ENDS| guys\b)"""),
        Form("as far as I know", "afaik"),
        Form("if I remember correctly", "iirc", """if I (?:remember|recall) correctly"""),
        Form("I don't even know", "idek", """I don'?t even know$ENDS"""),
        Form(
            "I don't know", "idk",
            """I don'?t know(?! *(?:him|her|them|you|me|anyone|anybody|this|that|these|those|my|your|his|their|any|much|many|enough)\b)""",
        ),
        Form("I don't care", "idc", """I don'?t care(?! for\b)"""),
        Form("I know right", "ikr", """${OPENS}I know,? right$ENDS"""),
        Form("not gonna lie", "ngl", """(?<!\b(?:he's|she's|they're|we're|you're|is|are|was|were) )not (?:gonna|going to) lie(?! (?:to|about|down|on|in|there|here)\b)"""),
        Form("to be honest", "tbh", """${MUST}to be honest(?! (?:with|about)\b)"""),
        Form("to be fair", "tbf", """${MUST}to be fair(?! (?:to|with)\b)"""),
        Form("in my humble opinion", "imho"),
        Form("in my opinion", "imo", """(?<!\b(?:believes?|trusts?|interested|confident) )in my opinion"""),
        Form("for your information", "fyi", """(?<!\b(?:is|are|was|were|it's|that's|just|only|this's) )for your information"""),
        Form("as soon as possible", "asap"),
        Form("at the moment", "atm", """at the moment(?! (?:of|when|that|I|he|she|we|they|it|you|the|my|your|someone|everything)\b)"""),
        Form("by the way", "btw", """(?:${OPENS}by the way|(?<!\b(?:tell|judging|judge|know|see|surprised|confused|annoyed|impressed) )by the way$ENDS)"""),
        Form("on my way", "omw", """(?:$OPENS|(?<=\b(?:I'm|am|was|be|still|already|almost|finally|literally|currently|now|rn) ))on my way"""),
        Form("on the way", "otw", """(?<=\b(?:I'm|he's|she's|they're|we're|you're|it's|am|is|are|was|were|be|still|already|just|almost|currently|finally|food|order) )on the way(?! (?:to|out|in|back|up|down|home)\b)"""),
        Form("in real life", "irl"),
        Form("away from keyboard", "afk", """away from (?:the )?keyboard"""),
        Form("be right back", "brb", """(?:I'll |I will )?(?<!\b(?:it'll|he|she|they|it|should|would|could|to|that'll) )be right back(?=$ENDS| (?:in \d|in an?\b|guys\b|bro\b|I\b|I'm\b|gonna\b|gotta\b|lol\b|okay\b))"""),
        Form("talk to you later", "ttyl", """(?:I'll |I will )?(?<!\b(?:to|wanna|gotta|must|should|can't) )talk to you later(?! (?:today|this|about|on|in)\b)"""),
        Form("got to go", "gtg", """(?<!\b(?:he|she|they|who|only|finally|never|always) )(?:got to|gotta) go$ENDS"""),
        Form("hit me up", "hmu", """(?:$OPENS|(?<=\b(?:to|or|can|you|u|always|if|gotta|should) ))hit me up(?! (?:the|front|there|my)\b)"""),
        Form("let me know", "lmk", """${ASKS}let me know(?! (?:him|them)\b)"""),
        Form("never mind", "nvm", """(?<!\b(?:I|you|we|they|he|she|would|I'd) )never ?mind"""),
        Form("no problem", "np", """${GREETS}no problem(?=(?: at all)? *(?:[.,!]|$|\n))"""),
        Form("right now", "rn", """(?<!\b(?:a|the|hard|your|my) )right now"""),
        Form("thank you so much", "tysm", """(?<!\b(?:to|wanna|I|we|they|would|can't|should|must|a|the) )thank you so much"""),
        Form("thank you", "ty", """(?<!\b(?:to|wanna|I|we|they|would|can't|should|must|a|the|big|my) )thank you(?= for\b| *(?:[.,!]|$|\n))"""),
        Form("good luck have fun", "glhf", """good luck,? have fun"""),
        Form("good luck", "gl", """${GREETS}good luck(?! charm)"""),
        Form("good game", "gg", """${GREETS}good game(?= *(?:[.,!]|$|\n))"""),
        Form("good night", "gn", """${GREETS}good ?night(?! (?:of|for|sleep|out)\b)"""),
        Form("just kidding", "jk", """just kidding(?! (?:\w+sel(?:f|ves)|around)\b)"""),
        Form("shaking my head", "smh"),
        Form("oh my god", "omg"),
        Form("of course", "ofc", """(?<!\b(?:matter|change|course|kind|type|sort|start|list) )of course(?! (?:work|feedback|credits?|material|content|load|registration|selection|outlines?|codes?|fees?)\b)"""),
        Form("for real", "fr", """for real(?=$ENDS| (?:though|tho|bro|man|dude|this|that|I|I'm|it|it's|he|she|they|we|you|lol)\b)"""),
        Form("trying to", "tryna"),
        Form("let me", "lemme", """$OPENS$ASKS(?<!\band )let me"""),
        Form("going to do something", "gonna", """going to(?= (?:be|have|do|get|go|make|take|see|play|need|try|say|tell|ask|buy|eat|sleep|die|kill|start|stop|finish|work(?= (?:on|out)\b)|use|give|call|look|watch|let|put|come|leave|keep|find|want|happen|send|bring|win|lose|cost|pay|check|run|build|show|talk|wait|drive|order|pick|help|change|add|fix|end|fail|cry|love|hate|like|fuck|not|just|actually|probably)\b)"""),
        Form("want to", "wanna", """(?<!\b(?:who|one|someone|somebody|people|guy|guys|person|girl|team|what) (?:do |does |did )?(?:I|you|u|we|they) )want to(?= \w)"""),
        Form("good morning", "gm", """${GREETS}good morning(?! (?:routine|person|show|america|vibes?|texts?)\b)"""),
        Form("too long didn't read", "tldr", """${OPENS}too long,? didn'?t read(?! (?:it|that|the)\b)"""),
        Form("also known as", "aka"),
        Form("point of view", "pov"),
        Form("do it yourself", "diy", """do[ -]it[ -]yourself(?= \w+s?\b)(?! (?:if|and|or|then|because|cus|with|when)\b)"""),
        Form("estimated time of arrival", "eta"),
        Form("to be determined", "tbd", """(?:$OPENS|(?<=\b(?:is|are|was|it's|that's|still) ))to be determined(?! (?:by|to)\b)"""),
        Form("to be announced", "tba", """(?:$OPENS|(?<=\b(?:is|are|was|it's|that's|still) ))to be announced(?! (?:by|first)\b)"""),
        Form("words per minute", "wpm"),
        Form("miles per hour", "mph", """miles (?:per|an) hour"""),
        Form("frames per second", "fps"),
        Form("beats per minute", "bpm"),
        Form("revolutions per minute", "rpm"),
        Form("megabits per second", "mbps"),
        Form("direct messages", "DMs"),
        Form("direct message", "DM"),
        Form("girlfriend", "gf"),
        Form("boyfriend", "bf"),
        Form("birthday", "bday"),
        Form("information", "info"),
        Form("tomorrow", "tmrw"),
        Form("tonight", "tn"),
        Form("definitely", "def"),
        Form("obviously", "obv"),
        Form("something", "smth"),
        Form("because", "bc", """because|cuz|'cause|(?<!\b(?:a|the|root|good|main|real|no|this|that|one|common|which|can|could|will|would|might|may|to|don't|doesn't|only|any|same|also|probable|likely|usually|always) )cause(?= (?:I|I'm|it|it's|he|she|we|they|you|there|that's)\b)"""),
        Form("though", "tho", """(?<!\bas )though"""),
        Form("kind of", "kinda", """(?<!\b(?:what|which|some|any|a|this|that|the|each|every|right|wrong|same|certain|different|new|other|only|best|worst|one|specific|special|my|your|ur|his|her|our|their) )kind of"""),
        Form("okay", "ok"),
        // The shortest ones have a switch of their own.
        Form("are you", "r u", extra = true),
        Form("you're, your", "ur", """you're|your""", extra = true),
        Form("you", "u", extra = true),
        Form("people", "ppl", extra = true),
        Form("probably", "prob", extra = true),
        Form("please", "plz", """(?<!\b(?:to|can't|cannot|couldn't|won't|never|always|not|as you|whatever you|however you) )please""", extra = true),
        Form("before", "b4", extra = true),
    )

    // Units are only shortened after a number.
    private val measures = listOf(
        Form("kilometres per hour", " km/h", """(\d) ?(?:(?:kilomet(?:er|re)s?|km) (?:per|an) hour|km/h|kph|kmph)""", start = ""),
        Form("kilometres", " km", """(\d) ?(?:kilomet(?:er|re)s?|km)(?!/)""", start = ""),
        Form("centimetres", " cm", """(\d) ?(?:centimet(?:er|re)s?|cm)""", start = ""),
        Form("millimetres", " mm", """(\d) ?(?:millimet(?:er|re)s?|mm)""", start = ""),
        Form("kilograms", " kg", """(\d) ?(?:kilograms?|kilos?|kg)""", start = ""),
        Form("grams", " g", """(\d) ?(?:grams?|g)""", start = ""),
        Form("millilitres", " ml", """(\d) ?(?:millilit(?:er|re)s?|ml)""", start = ""),
        Form("gigabytes", " GB", """(\d) ?(?:gigabytes?|gigs?(?! (?:this|next|last|booked|lined)\b)|gb)""", start = ""),
        Form("terabytes", " TB", """(\d) ?(?:terabytes?|tb)""", start = ""),
        Form("pounds", " lbs", """(?<!\b(?:costs?|paid|pay|spent|spend|worth|for) \d{0,6})(\d) ?(?:pounds|lbs)""", start = ""),
        Form("feet", " ft", """(\d) ?feet""", start = ""),
        Form("minutes", " mins", """(\d) ?minutes""", start = ""),
        Form("seconds", " sec", """(\d) ?(?:seconds|second(?! (?:place|year|half|hand|floor)\b))""", start = ""),
        Form("minute, as in 5 minute break", " min", """(\d)[ -]minute""", start = ""),
    )
    // Speeds said without a number in front.
    private val bareSpeed = anyCase("""(?<![\w'])(?:kilomet(?:er|re)s? (?:per|an) hour|km/h)(?![\w'])""")
    private val hundred = anyCase("""(?<![\w'])a hundred(?= (?:wpm|mph|fps|bpm|rpm|mbps|percent|bucks|(?:kilo|centi|milli)?met(?:er|re)s|kilomet|kilograms|kilos|grams|pounds|feet|minutes)(?![\w']))""")
    private const val SPEED = "kilometres per hour"

    /** The built-in list, for the app to show. */
    val builtIn: List<Short> = (forms + measures).map { Short(it.said, it.write.trim()) }

    // What a short form stands for, where the list says it in other words or has more than one.
    private val meaning = mapOf("gonna" to "going to", "ur" to "your", "tho" to "though")
    private val staysShort = setOf("ok")
    private val longForms by lazy {
        forms.map { it.write to (meaning[it.write] ?: it.said) }.filter { (short, _) -> short.lowercase() !in staysShort }
            .distinctBy { it.first }.map { (short, long) -> anyCase("""(?<![\w'])${Regex.escape(short)}(?![\w'])""") to long }
    }

    private val youAre = anyCase("""(?<![\w'])ur(?= (?:(?!thing|king|ring|string|morning|evening|building|meeting)\w+ing|not|a|the|so|there|right|sure|welcome|free)\b)""")

    /** Text with its short forms written out, for making something already typed formal. */
    fun inFull(text: String): String = longForms.fold(youAre.replace(text, "you're")) { out, (short, long) -> short.replace(out) { long } }

    /** True when a fix put the full words back in place of this short form. */
    fun undoes(fix: Suggestion, short: Short): Boolean =
        short.write.equals(fix.heard, ignoreCase = true) && short.said.split(", ").any { it.equals(fix.fixed, ignoreCase = true) }

    internal fun apply(text: String, habits: ChatHabits): String {
        var out = text
        for (own in habits.shorts.sortedByDescending { it.said.length }) out = matcher(own.said).replace(out) { own.write }
        for (form in forms) if ((!form.extra || habits.veryShort) && form.said !in habits.without) {
            out = form.matcher.replace(out) { form.write }
        }
        return out
    }

    internal fun units(text: String, habits: ChatHabits): String {
        var out = hundred.replace(text) { "100" }
        for (unit in measures) if (unit.said !in habits.without) out = unit.matcher.replace(out) { it.group(1) + unit.write }
        return if (SPEED in habits.without) out else bareSpeed.replace(out) { "km/h" }
    }

    private val ownMatchers = java.util.concurrent.ConcurrentHashMap<String, Regex>()

    private fun matcher(said: String): Regex = ownMatchers.getOrPut(said) {
        anyCase("""(?<![\w'])""" + said.trim().split(Regex("""\s+""")).joinToString("""[\s-]+""") { Regex.escape(it) } + """(?![\w'])""")
    }

    private val request = Regex("""^(?:abbreviate|shorten) (.{3,60}) (?:as|to) ([\w. -]{1,20}?)[.!]?$""", RegexOption.IGNORE_CASE)

    /** The short form asked for by saying "abbreviate for your information as F Y I", or null. */
    fun requested(raw: String): Short? {
        val (said, asked) = request.find(raw.trim())?.destructured ?: return null
        val parts = asked.split(' ', '.', '-').filter { it.isNotEmpty() }
        // Several letters are being spelled out. Several words are an ordinary sentence.
        if (parts.size > 1 && parts.any { it.length > 1 }) return null
        val write = parts.joinToString("").lowercase()
        if (write.length !in 1..8 || write.length >= said.length) return null
        return Short(said.trim(' ', ',', '"').lowercase(), write)
    }
}
