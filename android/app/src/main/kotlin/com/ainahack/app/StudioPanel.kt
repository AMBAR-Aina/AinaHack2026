package com.ainahack.app

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.drawable.AnimationDrawable
import android.transition.TransitionManager
import android.util.Log
import android.view.HapticFeedbackConstants
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.animation.OvershootInterpolator
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import java.io.IOException
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

sealed interface StudioPhase {
    data object Idle : StudioPhase

    data class Recording(
        val recorder: DraftRecorder,
    ) : StudioPhase
}

sealed interface StudioScreen {
    data object Library : StudioScreen

    data class Editor(
        val scriptId: String,
    ) : StudioScreen
}

class StudioPanel(
    private val activity: Activity,
    root: View,
    private val requestMicrophone: () -> Unit,
    private val showSessionState: () -> Unit,
) {
    private val libraryView = root.findViewById<View>(R.id.studio_library)
    private val scriptCards = root.findViewById<LinearLayout>(R.id.studio_scripts)
    private val editor = root.findViewById<View>(R.id.studio_editor)
    private val title = root.findViewById<EditText>(R.id.studio_title)
    private val script = root.findViewById<ScriptEditor>(R.id.studio_script)
    private val bar = root.findViewById<ViewGroup>(R.id.studio_bar)
    private val wave = root.findViewById<DotWaveform>(R.id.studio_wave)
    private val hearing = root.findViewById<TextView>(R.id.studio_hearing)
    private val record = root.findViewById<ImageButton>(R.id.studio_record)
    private val check = root.findViewById<View>(R.id.studio_check)
    private val clear = root.findViewById<View>(R.id.studio_clear)
    private val checking = root.findViewById<ImageView>(R.id.studio_checking)
    private val pulse = checking.drawable as AnimationDrawable
    private val message = root.findViewById<TextView>(R.id.studio_message)
    private val tally = root.findViewById<View>(R.id.studio_tally)
    private val claimCards = root.findViewById<LinearLayout>(R.id.studio_claims)
    private val library = ScriptLibrary(activity)
    private val requests =
        ThreadPoolExecutor(
            PARALLEL_REQUESTS,
            PARALLEL_REQUESTS,
            IDLE_THREAD_SECONDS,
            TimeUnit.SECONDS,
            LinkedBlockingQueue(),
        ).apply { allowCoreThreadTimeOut(true) }
    private val checks = mutableMapOf<String, SentenceCheck>()
    private val heardPhrases = sortedMapOf<Int, String>()
    private var phase: StudioPhase = StudioPhase.Idle
    private var wasRecording = false
    private var pendingTranscriptions = 0
    private var nextPhraseToWrite = 0
    private var heardPhraseCount = 0
    private var partialCount = 0
    private var shownPartialNumber = 0
    private var cursorSentence = ""
    private var screen: StudioScreen = StudioScreen.Library

    val isEditing: Boolean get() = screen is StudioScreen.Editor

    init {
        title.onTextChanged(::scriptChanged)
        script.onTextChanged(::scriptChanged)
        script.onCursorSentence = { sentence ->
            cursorSentence = sentence
            showCursorClaims()
        }
        record.setOnClickListener { recordTapped() }
        check.setOnClickListener {
            hideKeyboard()
            check.performHapticFeedback(HapticFeedbackConstants.CONTEXT_CLICK)
            checkSentences()
        }
        clear.setOnClickListener { confirmDelete() }
        root.findViewById<View>(R.id.studio_new).setOnClickListener { createScript() }
        root.findViewById<View>(R.id.studio_back).setOnClickListener { closeScript() }
        showLibrary()
    }

    fun closeScript() {
        val current = screen
        if (current is StudioScreen.Editor) {
            stopRecording()
            hideKeyboard()
            if (library.script(current.scriptId).isBlank) library.delete(current.scriptId)
            showLibrary()
        }
    }

    private fun showLibrary() {
        screen = StudioScreen.Library
        editor.visibility = View.GONE
        libraryView.visibility = View.VISIBLE
        scriptCards.removeAllViews()
        for (shown in library.scripts.sortedByDescending { it.updatedAtMillis }) {
            val card = LayoutInflater.from(activity).inflate(R.layout.script_card, scriptCards, false)
            card.findViewById<TextView>(R.id.script_title).text = shown.title.ifBlank { activity.getString(R.string.studio_untitled) }
            card.findViewById<TextView>(R.id.script_preview).showMessage(shown.text.trim())
            card.setOnClickListener { openScript(shown.id) }
            scriptCards.addView(card)
        }
    }

    private fun createScript() {
        openScript(library.create().id)
        title.requestFocus()
        activity.getSystemService(InputMethodManager::class.java).showSoftInput(title, 0)
    }

    private fun openScript(scriptId: String) {
        screen = StudioScreen.Editor(scriptId)
        val opened = library.script(scriptId)
        title.setText(opened.title)
        script.setText(opened.text)
        script.setSelection(script.text.length)
        message.showMessage("")
        libraryView.visibility = View.GONE
        editor.visibility = View.VISIBLE
        render()
    }

    fun startRecording() {
        message.showMessage("")
        wave.clear()
        heardPhrases.clear()
        nextPhraseToWrite = 0
        heardPhraseCount = 0
        val recorder =
            DraftRecorder(
                onLevel = { rms -> activity.runOnUiThread { wave.addLevel(rms) } },
                onPartialPhrase = { index, wav -> activity.runOnUiThread { addPartialPhrase(index, wav) } },
                onPhrase = { index, wav -> activity.runOnUiThread { addPhrase(index, wav) } },
                onFinished = { activity.runOnUiThread(::recordingFinished) },
            )
        recorder.start()
        phase = StudioPhase.Recording(recorder)
        render()
    }

    fun showMicrophoneDenied() = message.showMessage(activity.getString(R.string.microphone_denied))

    fun stopRecording() {
        val current = phase
        if (current is StudioPhase.Recording) current.recorder.finish()
    }

    private fun recordTapped() {
        hideKeyboard()
        record.performHapticFeedback(HapticFeedbackConstants.CONTEXT_CLICK)
        when (val current = phase) {
            StudioPhase.Idle ->
                if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                    startRecording()
                } else {
                    requestMicrophone()
                }
            is StudioPhase.Recording -> current.recorder.finish()
        }
    }

    private fun scriptChanged() {
        val current = screen
        if (current is StudioScreen.Editor) {
            val stored = library.script(current.scriptId)
            val edited = stored.copy(title = title.text.toString(), text = script.text.toString())
            if (edited != stored) library.update(edited)
        }
        render()
    }

    private fun checkSentences() {
        for (sentence in script
            .sentences()
            .map { it.text }
            .filter { it !in checks }
            .distinct()) {
            checks[sentence] = SentenceCheck.Checking
            requests.execute { checkSentence(sentence) }
        }
        render()
    }

    private fun checkSentence(sentence: String) {
        try {
            val claims = Api.checkText(sentence, SessionStore.freshAccessToken(activity))
            activity.runOnUiThread {
                checks[sentence] = SentenceCheck.Checked(claims)
                render()
            }
        } catch (error: IOException) {
            Log.e(TAG, "Fact check of \"$sentence\" failed", error)
            activity.runOnUiThread {
                checks.remove(sentence)
                showFailure(error)
            }
        }
    }

    private fun addPartialPhrase(
        index: Int,
        wav: ByteArray,
    ) {
        val partialNumber = ++partialCount
        transcribe(wav) { text ->
            if (partialNumber > shownPartialNumber && index >= heardPhraseCount && text.isNotEmpty()) {
                shownPartialNumber = partialNumber
                hearing.text = text
            }
        }
    }

    private fun addPhrase(
        index: Int,
        wav: ByteArray,
    ) {
        heardPhraseCount = index + 1
        transcribe(wav) { text ->
            heardPhrases[index] = text
            writeHeardPhrases()
        }
    }

    private fun writeHeardPhrases() {
        while (nextPhraseToWrite in heardPhrases) {
            val text = heardPhrases.getValue(nextPhraseToWrite)
            heardPhrases.remove(nextPhraseToWrite)
            nextPhraseToWrite++
            if (text.isNotEmpty()) script.append(text)
        }
        if (nextPhraseToWrite >= heardPhraseCount) hearing.text = ""
        checkSentences()
    }

    private fun transcribe(
        wav: ByteArray,
        showText: (String) -> Unit,
    ) {
        pendingTranscriptions++
        render()
        requests.execute {
            try {
                val text = Api.transcribe(wav).trim()
                activity.runOnUiThread {
                    pendingTranscriptions--
                    showText(text)
                    render()
                }
            } catch (error: IOException) {
                Log.e(TAG, "Transcription of a ${wav.size} byte phrase failed", error)
                activity.runOnUiThread {
                    pendingTranscriptions--
                    showFailure(error)
                }
            }
        }
    }

    private fun showFailure(error: IOException) {
        message.showMessage(describe(error))
        render()
        showSessionState()
    }

    private fun showCursorClaims() {
        val check = checks[cursorSentence]
        val claims = if (check is SentenceCheck.Checked) check.claims else emptyList()
        claimCards.removeAllViews()
        for (claim in claims) claimCards.addView(claimCard(claimCards, claim))
        claimCards.visibility = visibleIf(claims.isNotEmpty())
    }

    private fun confirmDelete() {
        val dialog = showDialog(activity, View.inflate(activity, R.layout.clear_script_dialog, null))
        dialog.findViewById<View>(R.id.clear_script_confirm).setOnClickListener {
            dialog.dismiss()
            val current = screen
            if (current is StudioScreen.Editor) {
                stopRecording()
                hideKeyboard()
                library.delete(current.scriptId)
                showLibrary()
            }
        }
        dialog.findViewById<View>(R.id.clear_script_cancel).setOnClickListener { dialog.dismiss() }
    }

    private fun recordingFinished() {
        phase = StudioPhase.Idle
        hearing.text = ""
        render()
    }

    private fun hideKeyboard() {
        script.clearFocus()
        activity.getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(script.windowToken, 0)
    }

    private fun render() {
        val isRecording = phase is StudioPhase.Recording
        if (isRecording != wasRecording) {
            wasRecording = isRecording
            TransitionManager.beginDelayedTransition(bar)
            record.scaleX = PRESSED_SCALE
            record.scaleY = PRESSED_SCALE
            record
                .animate()
                .scaleX(1f)
                .scaleY(1f)
                .setDuration(RISE_MILLISECONDS)
                .setInterpolator(OvershootInterpolator())
        }
        val sentences = script.sentences()
        val shownChecks = sentences.mapNotNull { checks[it.text] }
        val isChecking = pendingTranscriptions > 0 || SentenceCheck.Checking in shownChecks
        script.highlight(checks)
        showCursorClaims()
        wave.visibility = visibleIf(isRecording)
        hearing.visibility = visibleIf(isRecording && hearing.text.isNotEmpty())
        record.isEnabled = isRecording || pendingTranscriptions == 0
        record.setImageResource(if (isRecording) R.drawable.ic_stop else R.drawable.ic_mic)
        record.imageTintList = ColorStateList.valueOf(activity.getColor(if (isRecording) R.color.white else R.color.ampolla))
        record.setBackgroundResource(if (isRecording) R.drawable.oval else R.drawable.oval_outline)
        record.backgroundTintList = if (isRecording) ColorStateList.valueOf(activity.getColor(R.color.verdict_red)) else null
        record.contentDescription = activity.getString(if (isRecording) R.string.studio_stop else R.string.studio_record)
        clear.visibility = visibleIf(!isRecording)
        check.showEnabled(sentences.any { it.text !in checks }, isBusy = false)
        checking.visibility = visibleIf(isChecking)
        if (isChecking) pulse.start() else pulse.stop()
        val verdicts = shownChecks.filterIsInstance<SentenceCheck.Checked>().flatMap { check -> check.claims.map { it.verdict } }
        tally.showTally(verdicts, TALLY_NUMBER_SP)
    }

    private companion object {
        const val TAG = "Studio"
        const val PARALLEL_REQUESTS = 4
        const val IDLE_THREAD_SECONDS = 30L
        const val RISE_MILLISECONDS = 420L
        const val PRESSED_SCALE = 0.8f
        const val TALLY_NUMBER_SP = 20f
    }
}
