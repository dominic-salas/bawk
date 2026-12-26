package app.bawk.voice

import android.util.Log

/** Notes a problem in the phone's own log, without the error's message: that can hold what somebody said. */
fun report(what: String, error: Throwable) {
    val where = error.stackTrace.firstOrNull { it.className.startsWith("app.bawk") }
    Log.w("Bawk", "$what: ${error.javaClass.simpleName} at $where")
}
