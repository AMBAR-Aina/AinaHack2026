package com.ainahack.app

import android.Manifest
import android.app.Activity
import android.app.Dialog
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.AnimationDrawable
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.InsetDrawable
import android.transition.TransitionManager
import android.util.Log
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.view.animation.OvershootInterpolator
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.io.IOException
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

sealed interface StudioPhase {
    data object Idle : StudioPhase

    data class Recording(
        val recorder: DraftRecorder,
        val pendingChecks: Int,
    ) : StudioPhase

    data class Checking(
        val pendingChecks: Int,
    ) : StudioPhase
}

fun StudioPhase.adding(change: Int): StudioPhase =
    when (this) {
        StudioPhase.Idle -> error("A check changed while Studio was idle")
        is StudioPhase.Recording -> copy(pendingChecks = pendingChecks + change)
        is StudioPhase.Checking -> if (pendingChecks + change == 0) StudioPhase.Idle else StudioPhase.Checking(pendingChecks + change)
    }

class StudioPanel(
    private val activity: Activity,
    root: View,
    private val requestMicrophone: () -> Unit,
    private val showSessionState: () -> Unit,
) {
    private val scroll = root.findViewById<ScrollView>(R.id.studio_scroll)
    private val content = root.findViewById<View>(R.id.studio_content)
    private val transcript = root.findViewById<TranscriptView>(R.id.studio_transcript)
    private val bar = root.findViewById<ViewGroup>(R.id.studio_bar)
    private val draft = root.findViewById<EditText>(R.id.studio_draft)
    private val wave = root.findViewById<DotWaveform>(R.id.studio_wave)
    private val record = root.findViewById<ImageButton>(R.id.studio_record)
    private val clear = root.findViewById<View>(R.id.studio_clear)
    private val check = root.findViewById<View>(R.id.studio_check)
    private val checkArrow = root.findViewById<View>(R.id.studio_check_arrow)
    private val checkPulse = root.findViewById<ImageView>(R.id.studio_check_pulse)
    private val pulse = checkPulse.drawable as AnimationDrawable
    private val message = root.findViewById<TextView>(R.id.studio_message)
    private val tally = root.findViewById<View>(R.id.studio_tally)
    private val requests =
        ThreadPoolExecutor(
            PARALLEL_REQUESTS,
            PARALLEL_REQUESTS,
            IDLE_THREAD_SECONDS,
            TimeUnit.SECONDS,
            LinkedBlockingQueue(),
        ).apply { allowCoreThreadTimeOut(true) }
    private val phrases = sortedMapOf<Int, Phrase>()
    private val claims = mutableListOf<Claim>()
    private var phase: StudioPhase = StudioPhase.Idle
    private var wasRecording = false
    private var heardPhraseCount = 0
    private var partialCount = 0
    private var shownPartialNumber = 0

    init {
        draft.onTextChanged(::render)
        record.setOnClickListener { recordTapped() }
        clear.setOnClickListener { clearAll() }
        check.setOnClickListener { checkDraft() }
        transcript.onClaimsTapped = ::showClaims
        render()
    }

    fun startRecording() {
        message.showMessage("")
        wave.clear()
        val firstIndex = nextPhraseIndex()
        heardPhraseCount = firstIndex
        val recorder =
            DraftRecorder(
                onLevel = { rms -> activity.runOnUiThread { wave.addLevel(rms) } },
                onPartialPhrase = { index, wav -> activity.runOnUiThread { addPartialPhrase(firstIndex + index, wav) } },
                onPhrase = { index, wav -> activity.runOnUiThread { addPhrase(firstIndex + index, wav) } },
                onFinished = { activity.runOnUiThread(::recordingFinished) },
            )
        recorder.start()
        phase = StudioPhase.Recording(recorder, pendingChecks = 0)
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
            is StudioPhase.Checking -> error("Record tapped while checking")
        }
    }

    private fun checkDraft() {
        hideKeyboard()
        val text = draft.text.toString().trim()
        val index = nextPhraseIndex()
        message.showMessage("")
        showPhrase(index, Phrase(text, PhraseState.Checking))
        draft.setText("")
        phase = StudioPhase.Checking(pendingChecks = 1)
        render()
        requests.execute { checkText(index, text) }
    }

    private fun addPartialPhrase(
        index: Int,
        wav: ByteArray,
    ) {
        val partialNumber = ++partialCount
        transcribe(wav) { text ->
            if (partialNumber > shownPartialNumber && index >= heardPhraseCount && text.isNotEmpty()) {
                shownPartialNumber = partialNumber
                showPhrase(index, Phrase(text, PhraseState.Hearing))
            }
            finishCheck()
        }
    }

    private fun addPhrase(
        index: Int,
        wav: ByteArray,
    ) {
        heardPhraseCount = index + 1
        phrases[index]?.let { showPhrase(index, it.copy(state = PhraseState.Checking)) }
        transcribe(wav) { text ->
            if (text.isNotEmpty()) {
                showPhrase(index, Phrase(text, PhraseState.Checking))
                requests.execute { checkText(index, text) }
            } else {
                phrases.remove(index)
                transcript.show(phrases.values.toList())
                finishCheck()
            }
        }
    }

    private fun transcribe(
        wav: ByteArray,
        showText: (String) -> Unit,
    ) {
        phase = phase.adding(1)
        render()
        requests.execute {
            try {
                val text = Api.transcribe(wav).trim()
                activity.runOnUiThread { showText(text) }
            } catch (error: IOException) {
                Log.e(TAG, "Transcription of a ${wav.size} byte phrase failed", error)
                activity.runOnUiThread { showFailure(error) }
            }
        }
    }

    private fun checkText(
        index: Int,
        text: String,
    ) {
        try {
            val newClaims = Api.checkText(text, SessionStore.freshAccessToken(activity))
            activity.runOnUiThread {
                val state =
                    if (newClaims.isEmpty()) PhraseState.Clear else PhraseState.Flagged(newClaims)
                showPhrase(index, Phrase(text, state))
                claims.addAll(newClaims)
                finishCheck()
            }
        } catch (error: IOException) {
            Log.e(TAG, "Fact check of \"$text\" failed", error)
            activity.runOnUiThread { showFailure(error) }
        }
    }

    private fun showFailure(error: IOException) {
        message.showMessage(describe(error))
        finishCheck()
        showSessionState()
    }

    private fun nextPhraseIndex(): Int = if (phrases.isEmpty()) 0 else phrases.lastKey() + 1

    private fun showPhrase(
        index: Int,
        phrase: Phrase,
    ) {
        phrases[index] = phrase
        transcript.show(phrases.values.toList())
        scrollToEnd()
    }

    private fun showClaims(phraseClaims: List<Claim>) {
        val dialog = Dialog(activity)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val cards = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
        for (claim in phraseClaims) cards.addView(claimCard(cards, claim))
        dialog.setContentView(cards)
        val sideMarginPixels = (DIALOG_SIDE_MARGIN_DP * activity.resources.displayMetrics.density).toInt()
        dialog.window?.setBackgroundDrawable(InsetDrawable(ColorDrawable(Color.TRANSPARENT), sideMarginPixels, 0, sideMarginPixels, 0))
        dialog.window?.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        dialog.show()
    }

    private fun recordingFinished() {
        val current = phase
        if (current is StudioPhase.Recording) {
            phase = if (current.pendingChecks == 0) StudioPhase.Idle else StudioPhase.Checking(current.pendingChecks)
        }
        render()
    }

    private fun finishCheck() {
        phase = phase.adding(-1)
        render()
    }

    private fun clearAll() {
        draft.setText("")
        clearResults()
        render()
    }

    private fun clearResults() {
        phrases.clear()
        claims.clear()
        message.showMessage("")
        transcript.show(emptyList())
    }

    private fun scrollToEnd() = scroll.post { scroll.smoothScrollTo(0, content.height) }

    private fun hideKeyboard() {
        draft.clearFocus()
        activity.getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(draft.windowToken, 0)
    }

    private fun render() {
        val isIdle = phase == StudioPhase.Idle
        val isRecording = phase is StudioPhase.Recording
        val isChecking = phase is StudioPhase.Checking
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
        draft.visibility = visibleIf(!isRecording)
        draft.isEnabled = isIdle
        wave.visibility = visibleIf(isRecording)
        record.isEnabled = !isChecking
        record.setImageResource(if (isRecording) R.drawable.ic_stop else R.drawable.ic_mic)
        record.imageTintList = ColorStateList.valueOf(activity.getColor(if (isRecording) R.color.white else R.color.ampolla))
        record.setBackgroundResource(if (isRecording) R.drawable.oval else R.drawable.oval_outline)
        record.backgroundTintList = if (isRecording) ColorStateList.valueOf(activity.getColor(R.color.verdict_red)) else null
        record.contentDescription = activity.getString(if (isRecording) R.string.studio_stop else R.string.studio_record)
        clear.visibility = visibleIf(isIdle && (draft.text.isNotEmpty() || phrases.isNotEmpty()))
        check.visibility = visibleIf(!isRecording)
        check.showEnabled(isIdle && draft.text.isNotBlank(), isBusy = isChecking)
        checkArrow.visibility = visibleIf(!isChecking)
        checkPulse.visibility = visibleIf(isChecking)
        if (isChecking) pulse.start() else pulse.stop()
        tally.showTally(claims.map { it.verdict }, TALLY_NUMBER_SP)
    }

    private companion object {
        const val TAG = "Studio"
        const val PARALLEL_REQUESTS = 4
        const val IDLE_THREAD_SECONDS = 30L
        const val RISE_MILLISECONDS = 420L
        const val DIALOG_SIDE_MARGIN_DP = 20
        const val PRESSED_SCALE = 0.8f
        const val TALLY_NUMBER_SP = 20f
    }
}
