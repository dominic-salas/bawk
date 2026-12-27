package app.bawk.voice.service

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.AccessibilityServiceInfo
import android.accessibilityservice.InputMethod
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.os.Build
import android.view.KeyEvent
import android.view.accessibility.AccessibilityEvent
import android.view.inputmethod.EditorInfo
import android.widget.Toast
import androidx.annotation.RequiresApi
import app.bawk.voice.R
import app.bawk.voice.core.AppRules
import app.bawk.voice.core.Corrections
import app.bawk.voice.core.Settings
import app.bawk.voice.core.Suggestion
import app.bawk.voice.core.TalkKey
import app.bawk.voice.core.TypedHistory
import app.bawk.voice.report
import app.bawk.voice.store
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

/** Shows the bubble when a text field is active, and types what was said into it. */
class BawkService : AccessibilityService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate + CoroutineExceptionHandler { _, error ->
        // A mistake in one dictation must not take the bubble down.
        report("Unexpected error", error)
        if (::dictation.isInitialized) dictation.failed()
    })
    private lateinit var fields: Fields
    private lateinit var learner: Learner
    private lateinit var dictation: Dictation
    private lateinit var bubble: Bubble
    private var refreshPending = false
    private var later: Job? = null
    private var catching: ((TalkKey) -> Unit)? = null
    private var pressed = 0
    private var pressedAt = 0L

    override fun onServiceConnected() {
        fields = Fields(this)
        learner = Learner { found -> learned(found) }
        bubble = Bubble(
            service = this,
            store = store,
            textBox = { fields.place() },
            actions = object : BubbleActions {
                override fun start(held: Boolean) = dictation.start(held)
                override fun finish() = dictation.finish()
                override fun cancel() = dictation.cancel()
                override fun retry(id: Long) = dictation.retry(id)
                override fun undo() = dictation.undo()
                override fun lengthen() = dictation.lengthen()
                override fun dismiss() = dictation.dismissNotice()
                override fun snooze() = store.change { it.copy(snoozedUntil = System.currentTimeMillis() + SNOOZE_MS) }
            },
        )
        dictation = Dictation(
            context = this, scope = scope, store = store, fields = fields,
            inserter = Inserter(fields), learner = learner,
            onState = ::onDictationState, onLevel = { level -> scope.launch { bubble.level(level) } },
            onWords = { words -> bubble.words(words) },
        )
        current.value = this
        scope.launch { store.settings.collect {
                listenToKeys(it)
                update()
            } }
    }

    fun retry(id: Long) = dictation.retry(id)

    /** Starts, or finishes what is being said. For the tile in quick settings. */
    fun toggle() {
        performGlobalAction(GLOBAL_ACTION_DISMISS_NOTIFICATION_SHADE)
        if (dictation.isRecording) return dictation.finish()
        scope.launch {
            // The text field gets its cursor back once the panel has closed.
            delay(PANEL_MS)
            dictation.start(held = false, anywhere = true)
        }
    }

    /** Hands the next key to [onKey] once, to choose the talk key. Null stops waiting. */
    fun catchKey(onKey: ((TalkKey) -> Unit)?) {
        catching = onKey
        listenToKeys(store.settings.value)
    }

    /** Keys only pass through here while there is a reason for it. */
    private fun listenToKeys(settings: Settings) {
        val wanted = settings.talkKey != null || catching != null
        val info = serviceInfo ?: return
        val filter = AccessibilityServiceInfo.FLAG_REQUEST_FILTER_KEY_EVENTS
        val flags = if (wanted) info.flags or filter else info.flags and filter.inv()
        if (flags != info.flags) serviceInfo = info.apply { this.flags = flags }
    }

    override fun onKeyEvent(event: KeyEvent): Boolean {
        if (!::dictation.isInitialized) return false
        val code = event.keyCode
        catching?.let { use ->
            if (KeyEvent.isModifierKey(code) || code in SYSTEM_KEYS) return false
            if (event.action == KeyEvent.ACTION_DOWN) {
                catching = null
                pressed = code
                pressedAt = 0
                use(TalkKey(code, modifiers(event), KeyEvent.keyCodeToString(code).removePrefix("KEYCODE_").replace('_', ' ')))
            }
            return true
        }
        if (event.action == KeyEvent.ACTION_UP) {
            if (code != pressed) return false
            pressed = 0
            dictation.keyDown = false
            // Held like a walkie-talkie: letting go is the end. A short press leaves it listening.
            if (pressedAt > 0 && event.eventTime - pressedAt > HELD_MS) dictation.finish()
            return true
        }
        if (code == pressed) return true
        val key = store.settings.value.talkKey ?: return false
        if (code != key.code || modifiers(event) != key.modifiers) return false
        // A volume key keeps its own job unless there is something to type into.
        if (code in VOLUME_KEYS && !dictation.isRecording && fields.current()?.secret != false) return false
        pressed = code
        if (dictation.isRecording) {
            pressedAt = 0
            dictation.finish()
        } else {
            pressedAt = event.eventTime
            dictation.keyDown = true
            dictation.start(held = false, anywhere = true)
        }
        return true
    }

    private fun modifiers(event: KeyEvent) =
        event.metaState and (KeyEvent.META_CTRL_ON or KeyEvent.META_ALT_ON or KeyEvent.META_SHIFT_ON or KeyEvent.META_META_ON)

    private fun learned(found: List<Suggestion>) {
        val before = store.settings.value.withoutShorts
        store.change { it.suggest(found) }
        (store.settings.value.withoutShorts - before).firstOrNull()?.let {
            Toast.makeText(this, "Learned: “$it” stays in full", Toast.LENGTH_LONG).show()
        }
        found.firstOrNull(Corrections::isAbbreviation)?.let {
            Toast.makeText(this, "Learned for chats: “${it.heard}” is ${it.fixed}", Toast.LENGTH_LONG).show()
        }
    }

    @RequiresApi(Build.VERSION_CODES.TIRAMISU)
    override fun onCreateInputMethod(): InputMethod = object : InputMethod(this) {
        override fun onStartInput(attribute: EditorInfo, restarting: Boolean) {
            super.onStartInput(attribute, restarting)
            update()
        }

        override fun onFinishInput() {
            super.onFinishInput()
            update()
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent) {
        if (!::dictation.isInitialized) return
        if (event.eventType == AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED) {
            val app = event.packageName?.toString().orEmpty()
            if (event.isPassword || !(learner.watches(app) || dictation.follows(app))) return
            // The box that changed can be another one than the box with the cursor, so both are checked.
            if (fields.current()?.takes(app) != true || !fields.mayRead(event.source, app)) return
            val text = TypedHistory.afterChange(event.text.joinToString(""), event.beforeText?.length, event.removedCount, event.addedCount)
            learner.onTextChanged(app, text)
            dictation.fieldChanged(app, text)
        } else {
            update()
        }
    }

    /** Many events arrive together, so the screen is read once after they settle. */
    private fun update(again: Int = LATER_CHECKS) {
        if (!::dictation.isInitialized || refreshPending) return
        later?.cancel()
        refreshPending = true
        scope.launch {
            delay(SETTLE_MS)
            refreshPending = false
            val settings = store.settings.value
            val field = fields.current()
            if (field?.secret == true && dictation.isRecording) dictation.cancel()
            val keyboardTop = fields.keyboardTop()
            if (field == null) {
                learner.settle()
                if (dictation.state is DictationState.Done) dictation.dismissNotice()
            }
            val wanted = settings.bubbleOn &&
                System.currentTimeMillis() >= settings.snoozedUntil &&
                field != null && !field.secret && keyboardTop != null &&
                AppRules.isEnabled(field.packageName, settings.apps)
            bubble.place(settings, keyboardTop)
            bubble.show(wanted || dictation.state != DictationState.Idle)
            // A slow phone can show the keyboard or the cursor later than it says so.
            if (!wanted && again > 0) later = scope.launch {
                delay(LATER_MS)
                update(again - 1)
            }
        }
    }

    private fun onDictationState(state: DictationState) {
        if (state is DictationState.Recording) holdMicrophone() else stopForeground(STOP_FOREGROUND_REMOVE)
        bubble.render(state)
        if (state == DictationState.Idle) update()
    }

    /** Keeps recording alive if the person leaves the app, and shows that it is running. */
    private fun holdMicrophone() {
        val channel = NotificationChannel(CHANNEL, getString(R.string.channel_recording), NotificationManager.IMPORTANCE_LOW)
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        val notification = Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_recording)
            .setContentTitle(getString(R.string.recording))
            .setColor(LIVE)
            .setOngoing(true)
            .build()
        try {
            startForeground(NOTIFICATION, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        } catch (error: RuntimeException) {
            // The system also lets a bound accessibility service record without this.
            report("Recording without the foreground notice", error)
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        update()
    }

    override fun onInterrupt() = Unit

    override fun onDestroy() {
        current.value = null
        if (::dictation.isInitialized) {
            dictation.close()
            bubble.remove()
        }
        scope.cancel()
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL = "recording"
        private const val NOTIFICATION = 1
        private const val PANEL_MS = 500L
        private const val HELD_MS = 450L
        private val VOLUME_KEYS = setOf(KeyEvent.KEYCODE_VOLUME_UP, KeyEvent.KEYCODE_VOLUME_DOWN)
        private val SYSTEM_KEYS = setOf(KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_HOME, KeyEvent.KEYCODE_POWER, KeyEvent.KEYCODE_APP_SWITCH, KeyEvent.KEYCODE_WAKEUP)
        private const val SETTLE_MS = 80L
        private const val LATER_MS = 700L
        private const val LATER_CHECKS = 2
        private const val SNOOZE_MS = 60 * 60_000L
        private val current = MutableStateFlow<BawkService?>(null)

        /** The running service, or null while it is off in Android settings. */
        val running: StateFlow<BawkService?> = current
    }
}
