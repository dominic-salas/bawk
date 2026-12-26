package app.bawk.voice.core.style

import app.bawk.voice.core.rules.anyCase
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** The speech model writes American English. */
@Serializable
enum class Spelling(val label: String) {
    @SerialName("american") AMERICAN("American"),
    @SerialName("canadian") CANADIAN("Canadian"),
    @SerialName("british") BRITISH("British"),
}

internal object Spellings {
    private fun words(vararg pairs: Pair<String, String>) =
        pairs.map { (from, to) -> anyCase("""(?<![\w'@/.⟦])$from(?![\w'@/]|\.\w)""") to to }

    private val shared = words(
        """(colo|favo|flavo|neighbo|behavio|hono|labo|humo|rumo|harbo)r(s|ed|ing|ite|ites|hood|hoods|al|ful|able)?""" to "$1ur$2",
        """(cent|theat|lit|fib)er(s)?""" to "$1re$2",
        """centered""" to "centred",
        """(travel|cancel|label|model|signal|fuel)(ed|ing|er|ers)""" to "$1l$2",
        """gray(s|er)?""" to "grey$1",
        """(defen|offen)se(s)?""" to "$1ce$2",
        """catalog(s)?""" to "catalogue$1",
    )
    // Only verbs that every British style guide accepts with an s.
    private val british = words(
        """(organ|real|recogn|apolog|final|priorit|summar|personal|custom|optim|critic|emphas|minim|maxim)iz(e|es|ed|ing|er|ers|ation|ations)""" to "$1is$2",
        """(analy|paraly)z(e|es|ed|ing)""" to "$1s$2",
        """tire(s)?(?= (?:pressure|tread|change|shop))""" to "tyre$1",
    )

    fun write(text: String, spelling: Spelling): String {
        val rules = when (spelling) {
            Spelling.AMERICAN -> return text
            Spelling.CANADIAN -> shared
            Spelling.BRITISH -> shared + british
        }
        return rules.fold(text) { all, (from, to) ->
            from.replace(all) { m ->
                val new = to.replace("$1", m.groupValues.getOrElse(1) { "" }).replace("$2", m.groupValues.getOrElse(2) { "" })
                if (m.value.first().isUpperCase()) new.replaceFirstChar(Char::uppercase) else new
            }
        }
    }
}
