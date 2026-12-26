package app.bawk.tryout

import android.app.Activity
import android.os.Bundle
import android.text.InputType
import android.widget.EditText
import android.widget.LinearLayout

/** Another app with a few text boxes for Bawk to type into, or to stay away from. */
class BoxesActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val sentences = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or InputType.TYPE_TEXT_FLAG_MULTI_LINE
        val list = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            fitsSystemWindows = true
            isFocusableInTouchMode = true
        }
        list.addView(box(NOTE, sentences))
        list.addView(box(PASSWORD, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD))
        list.addView(box(PIN, InputType.TYPE_CLASS_TEXT))
        setContentView(list)
    }

    private fun box(name: String, type: Int) = EditText(this).apply {
        hint = name
        contentDescription = name
        inputType = type
    }

    companion object {
        const val NOTE = "Note"
        const val PASSWORD = "Your password"
        const val PIN = "PIN code"
    }
}
