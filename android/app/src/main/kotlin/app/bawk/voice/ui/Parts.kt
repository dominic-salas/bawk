package app.bawk.voice.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

@Composable
fun Words(
    text: String, modifier: Modifier = Modifier, style: TextStyle = Type.body,
    color: Color = palette.body, maxLines: Int = Int.MAX_VALUE,
) = BasicText(text, modifier, style.copy(color = color), overflow = TextOverflow.Ellipsis, maxLines = maxLines)

@Composable
fun Heading(text: String, modifier: Modifier = Modifier) =
    Words(text, modifier.padding(top = 20.dp, bottom = 2.dp).semantics { heading() }, Type.heading, palette.heading)

@Composable
fun Note(text: String, modifier: Modifier = Modifier) = Words(text, modifier, Type.small, palette.muted)

@Composable
fun Card(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier.fillMaxWidth().clip(Shapes.panel).background(palette.panel).border(1.dp, palette.line, Shapes.panel).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        content = content,
    )
}

@Composable
fun Button(text: String, modifier: Modifier = Modifier, main: Boolean = true, enabled: Boolean = true, onClick: () -> Unit) {
    val shape = Shapes.control
    val ground = if (!main) Color.Transparent else if (enabled) palette.heading else palette.line
    Box(
        modifier.heightIn(min = 48.dp).clip(shape).background(ground)
            .border(1.dp, if (main) ground else palette.strongLine, shape)
            .clickable(enabled, role = Role.Button, onClick = onClick).padding(horizontal = 18.dp, vertical = 10.dp),
        contentAlignment = Alignment.Center,
    ) {
        Words(text, style = Type.strong, color = if (!enabled) palette.muted else if (main) palette.ground else palette.heading)
    }
}

/** A quiet action inside a row, such as Delete. */
@Composable
fun TextAction(text: String, modifier: Modifier = Modifier, onClick: () -> Unit) = Box(
    modifier.heightIn(min = 48.dp).clip(Shapes.control).clickable(role = Role.Button, onClick = onClick)
        .padding(horizontal = 8.dp),
    contentAlignment = Alignment.Center,
) { Words(text, style = Type.strong, color = palette.heading) }

@Composable
fun Choice(text: String, chosen: Boolean, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val shape = Shapes.control
    Box(
        modifier.heightIn(min = 44.dp).clip(shape)
            .background(if (chosen) palette.heading else Color.Transparent)
            .border(1.dp, if (chosen) palette.heading else palette.strongLine, shape)
            .selectable(chosen, role = Role.RadioButton, onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 8.dp),
        contentAlignment = Alignment.Center,
    ) { Words(text, style = Type.small, color = if (chosen) palette.ground else palette.body) }
}

@Composable
fun Switch(title: String, note: String?, on: Boolean, onChange: (Boolean) -> Unit) = Row(
    Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(on, role = Role.Switch, onValueChange = onChange),
    horizontalArrangement = Arrangement.spacedBy(16.dp), verticalAlignment = Alignment.CenterVertically,
) {
    Column(Modifier.weight(1f)) {
        Words(title)
        if (note != null) Note(note)
    }
    val (track, knob) = if (on) palette.heading to palette.ground else palette.raised to palette.muted
    val rim = if (on) palette.heading else palette.inputLine
    Box(
        Modifier.size(48.dp, 28.dp).clip(Shapes.control).background(track).border(1.dp, rim, Shapes.control).drawBehind {
            val side = size.height - 10.dp.toPx()
            val inset = 5.dp.toPx()
            drawRoundRect(knob, Offset(if (on) size.width - inset - side else inset, inset), Size(side, side), CornerRadius(2.dp.toPx()))
        },
    )
}

@Composable
fun Slider(title: String, value: Float, range: ClosedFloatingPointRange<Float>, onChange: (Float) -> Unit) {
    val part = ((value - range.start) / (range.endInclusive - range.start)).coerceIn(0f, 1f)
    val (ink, rim) = palette.heading to palette.strongLine
    fun at(x: Float, width: Int) = range.start + (x / width).coerceIn(0f, 1f) * (range.endInclusive - range.start)
    Column {
        Words(title)
        Box(
            Modifier.fillMaxWidth().heightIn(min = 48.dp)
                .semantics {
                    contentDescription = title
                    progressBarRangeInfo = ProgressBarRangeInfo(value, range)
                    setProgress { onChange(it.coerceIn(range)); true }
                }
                .pointerInput(range) { detectTapGestures { onChange(at(it.x, size.width)) } }
                .pointerInput(range) { detectHorizontalDragGestures { change, _ -> onChange(at(change.position.x, size.width)) } }
                .drawBehind {
                    val thumb = Size(10.dp.toPx(), 24.dp.toPx())
                    val x = part * (size.width - thumb.width)
                    val y = 24.dp.toPx()
                    drawLine(rim, Offset(0f, y), Offset(size.width, y), 2.dp.toPx())
                    drawLine(ink, Offset(0f, y), Offset(x, y), 2.dp.toPx())
                    drawRoundRect(ink, Offset(x, y - thumb.height / 2), thumb, CornerRadius(3.dp.toPx()))
                },
        )
    }
}

/** How far something is, as a bar and a number. */
@Composable
fun Progress(what: String, part: Float) = Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
    val percent = "${(part * 100).toInt()}%"
    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
        Words(what)
        Words(percent, style = Type.data)
    }
    val (ink, rim) = palette.heading to palette.strongLine
    Box(
        Modifier.fillMaxWidth().height(4.dp).clip(Shapes.control)
            .semantics {
                contentDescription = what
                progressBarRangeInfo = ProgressBarRangeInfo(part, 0f..1f)
            }
            .drawBehind {
                drawRect(rim)
                drawRect(ink, size = Size(size.width * part, size.height))
            },
    )
}

@Composable
fun Field(
    label: String, value: String, modifier: Modifier = Modifier, hint: String = "", secret: Boolean = false,
    lines: Int = 1, keyboard: KeyboardType = KeyboardType.Text, plain: Boolean = false, onChange: (String) -> Unit,
) = Column(modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
    if (label.isNotEmpty()) Note(label)
    val shape = Shapes.control
    BasicTextField(
        value, onChange,
        Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(shape).background(palette.ground).border(1.dp, palette.inputLine, shape)
            .semantics { contentDescription = label.ifEmpty { hint } },
        textStyle = Type.body.copy(color = palette.heading),
        cursorBrush = SolidColor(palette.heading),
        singleLine = lines == 1,
        minLines = lines,
        maxLines = if (lines == 1) 1 else 12,
        visualTransformation = if (secret) PasswordVisualTransformation() else VisualTransformation.None,
        keyboardOptions = KeyboardOptions(
            capitalization = if (plain || secret) KeyboardCapitalization.None else KeyboardCapitalization.Sentences,
            autoCorrectEnabled = !(plain || secret),
            keyboardType = if (secret) KeyboardType.Password else keyboard,
            imeAction = if (lines == 1) ImeAction.Done else ImeAction.Default,
        ),
        decorationBox = { inner ->
            Box(Modifier.padding(horizontal = 12.dp, vertical = 12.dp)) {
                if (value.isEmpty()) Words(hint, color = palette.muted)
                inner()
            }
        },
    )
}

/** A filled square for a finished step, an outline for one still to do. */
@Composable
fun Mark(done: Boolean) = Box(
    Modifier.size(12.dp).background(if (done) palette.heading else Color.Transparent).border(1.dp, if (done) palette.heading else palette.inputLine),
)
