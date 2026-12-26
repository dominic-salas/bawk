package app.bawk.voice

import android.app.Application
import android.content.Context
import app.bawk.voice.data.Store
import app.bawk.voice.speech.ModelRecognizer
import app.bawk.voice.speech.PhoneWriter
import app.bawk.voice.speech.SpeechModel
import app.bawk.voice.speech.Writer

class BawkApp : Application() {
    val store: Store by lazy { Store(filesDir) }
    val speechModel: SpeechModel by lazy { SpeechModel(noBackupFilesDir) }
    private val recognizer by lazy { ModelRecognizer(this, speechModel) }
    val writer: Writer by lazy { PhoneWriter(recognizer) }

    fun deleteSpeechModel() {
        recognizer.release()
        speechModel.delete()
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level >= TRIM_MEMORY_BACKGROUND) recognizer.release()
    }
}

private val Context.app: BawkApp get() = applicationContext as BawkApp
val Context.store: Store get() = app.store
val Context.speechModel: SpeechModel get() = app.speechModel
val Context.writer: Writer get() = app.writer
fun Context.deleteSpeechModel() = app.deleteSpeechModel()
