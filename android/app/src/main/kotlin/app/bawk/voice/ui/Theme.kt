package app.bawk.voice.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.LocalTextSelectionColors
import androidx.compose.foundation.text.selection.TextSelectionColors
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import app.bawk.voice.R

/** Neutral greys. Red is kept for listening, which only the bubble shows. */
data class Palette(
    val ground: Color, val panel: Color, val raised: Color, val line: Color, val strongLine: Color, val inputLine: Color,
    val heading: Color, val body: Color, val muted: Color, val ok: Color, val error: Color,
)

private val Light = Palette(
    ground = Color(0xFFF4F4F2), panel = Color(0xFFEAEAE8), raised = Color(0xFFDFDFDC), line = Color(0xFFD6D6D3),
    strongLine = Color(0xFFB5B5B1), inputLine = Color(0xFF80807C), heading = Color(0xFF161616), body = Color(0xFF303030),
    muted = Color(0xFF575755), ok = Color(0xFF2B6F2A), error = Color(0xFFA93226),
)
private val Dark = Palette(
    ground = Color(0xFF121212), panel = Color(0xFF1B1B1B), raised = Color(0xFF242424), line = Color(0xFF2E2E2E),
    strongLine = Color(0xFF454545), inputLine = Color(0xFF777777), heading = Color(0xFFF2F2F0), body = Color(0xFFD0D0CD),
    muted = Color(0xFFA3A3A0), ok = Color(0xFF8FC48A), error = Color(0xFFEF8773),
)

object Shapes {
    val control = RoundedCornerShape(3.dp)
    val panel = RoundedCornerShape(4.dp)
}

@OptIn(ExperimentalTextApi::class)
private fun face(resource: Int, weight: Int) =
    Font(resource, FontWeight(weight), variationSettings = FontVariation.Settings(FontVariation.weight(weight)))

private val Sans = FontFamily(face(R.font.sofia_sans, 400), face(R.font.sofia_sans, 600))
private val Condensed = FontFamily(face(R.font.sofia_sans_condensed, 800))
private val Dots = FontFamily(face(R.font.doto, 900))
private val Mono = FontFamily(face(R.font.martian_mono, 400))

object Type {
    private val head = TextStyle(fontFamily = Condensed, fontWeight = FontWeight.ExtraBold, letterSpacing = (-0.005).em)
    /** Only for the app's own name. */
    val brand = TextStyle(fontFamily = Dots, fontWeight = FontWeight.Black, fontSize = 40.sp, lineHeight = 44.sp)
    val title = head.copy(fontSize = 40.sp, lineHeight = 44.sp)
    val heading = head.copy(fontSize = 22.sp, lineHeight = 26.sp)
    val body = TextStyle(fontFamily = Sans, fontSize = 17.sp, lineHeight = 24.sp)
    val strong = body.copy(fontWeight = FontWeight.SemiBold)
    val small = TextStyle(fontFamily = Sans, fontSize = 15.sp, lineHeight = 20.sp)
    val data = TextStyle(fontFamily = Mono, fontSize = 12.sp, lineHeight = 18.sp, fontFeatureSettings = "tnum")
}

private val LocalPalette = staticCompositionLocalOf { Light }
val palette: Palette @Composable get() = LocalPalette.current

@Composable
fun BawkTheme(dark: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    val colors = if (dark) Dark else Light
    CompositionLocalProvider(
        LocalPalette provides colors,
        LocalTextSelectionColors provides TextSelectionColors(colors.heading, colors.heading.copy(alpha = 0.25f)),
        content = content,
    )
}
