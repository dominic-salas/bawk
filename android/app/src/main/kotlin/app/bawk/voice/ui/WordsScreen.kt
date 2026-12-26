package app.bawk.voice.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.bawk.voice.core.Short
import app.bawk.voice.core.Snippet
import app.bawk.voice.core.Term
import app.bawk.voice.core.style.ShortForms
import app.bawk.voice.data.Store

@Composable
fun WordsScreen(store: Store) {
    val settings by store.settings.collectAsState()
    var word by rememberSaveable { mutableStateOf("") }
    var sounds by rememberSaveable { mutableStateOf("") }
    var editing by rememberSaveable { mutableStateOf<String?>(null) }
    var showShorts by rememberSaveable { mutableStateOf(false) }
    var said by rememberSaveable { mutableStateOf("") }
    var write by rememberSaveable { mutableStateOf("") }
    var alone by rememberSaveable { mutableStateOf(false) }
    var cue by rememberSaveable { mutableStateOf("") }
    var text by rememberSaveable { mutableStateOf("") }

    Page("Words") {
        if (settings.suggestions.isNotEmpty()) {
            item { Heading("From your fixes") }
            items(settings.suggestions) { fix ->
                Card {
                    Words("“${fix.heard}” became “${fix.fixed}”")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button("Always write it this way") { store.change { it.accept(fix) } }
                        Button("No", main = false) { store.change { it.dismiss(fix) } }
                    }
                }
            }
        }
        item { Heading("Short forms in chats") }
        item {
            Card {
                Field("When I say", said, hint = "talk to you soon", plain = true) { said = it }
                Field("Write", write, hint = "ttys", plain = true) { write = it }
                Button("Add short form", enabled = said.isNotBlank() && write.isNotBlank()) {
                    store.change { it.withShort(Short(said, write)) }
                    said = ""
                    write = ""
                }
                Note("Only for the Texting style, which you can pick under Tone. ${ShortForms.builtIn.size - settings.withoutShorts.size} are built in. Yours win.")
                TextAction(if (showShorts) "Hide built in" else "Show built in") { showShorts = !showShorts }
                if (settings.withoutShorts.isNotEmpty()) TextAction("Bring back ${settings.withoutShorts.size} removed") {
                    store.change { it.copy(withoutShorts = emptySet()) }
                }
            }
        }
        items(settings.shorts, key = { "short:${it.said}" }) { short ->
            Entry(short.said, short.write, onOpen = {
                said = short.said
                write = short.write
            }) { store.change { it.copy(shorts = it.shorts - short) } }
        }
        if (showShorts) items(ShortForms.builtIn.filter { it.said !in settings.withoutShorts }, key = { "form:${it.said}" }) { short ->
            Entry(short.said, short.write, onOpen = null) { store.change { it.copy(withoutShorts = it.withoutShorts + short.said) } }
        }
        item { Heading("Dictionary") }
        item {
            Card {
                Field("Word or name", word, hint = "Kathryn", plain = true) { word = it }
                Field("Often written as (optional, commas between)", sounds, hint = "Catherine, Katherine", plain = true) { sounds = it }
                Button(if (editing == null) "Add word" else "Save word", enabled = word.isNotBlank()) {
                    store.change { all -> all.copy(dictionary = all.dictionary.filter { it.word != editing }).withTerm(Term(word, sounds.split(","))) }
                    editing = null
                    word = ""
                    sounds = ""
                }
            }
        }
        if (settings.dictionary.isEmpty()) item { Note("Names and terms you add here are always spelled your way.") }
        items(settings.dictionary, key = { "word:${it.word}" }) { term ->
            Entry(term.word, term.soundsLike.takeIf { it.isNotEmpty() }?.joinToString(prefix = "Also heard as "), onOpen = {
                word = term.word
                sounds = term.soundsLike.joinToString()
                editing = term.word
            }) { store.change { it.copy(dictionary = it.dictionary - term) } }
        }
        item { Heading("Snippets") }
        item {
            Card {
                Field("When I say", cue, hint = "my home address", plain = true) { cue = it }
                Field("Write", text, hint = "The full text to insert", lines = 3) { text = it }
                Button("Add snippet", enabled = cue.isNotBlank() && text.isNotEmpty()) {
                    store.change { it.withSnippet(Snippet(cue, text, alone)) }
                    cue = ""
                    text = ""
                    alone = false
                }
                Switch("Only when I say nothing else", "Commas separate several cues", alone) { alone = it }
                Note("The text is inserted exactly as written.")
            }
        }
        items(settings.snippets, key = { "snippet:${it.cue}" }) { snippet ->
            Entry(snippet.cue, snippet.text, onOpen = {
                cue = snippet.cue
                text = snippet.text
                alone = snippet.alone
            }) { store.change { it.copy(snippets = it.snippets - snippet) } }
        }
    }
}

@Composable
private fun Entry(title: String, note: String?, onOpen: (() -> Unit)?, onDelete: () -> Unit) = Card {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Words(title, style = Type.strong, color = palette.heading)
            if (note != null) Note(note)
        }
        if (onOpen != null) TextAction("Edit", onClick = onOpen)
        TextAction(if (onOpen == null) "Remove" else "Delete", onClick = onDelete)
    }
}
