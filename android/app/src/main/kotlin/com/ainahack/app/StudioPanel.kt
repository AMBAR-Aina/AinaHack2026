package com.ainahack.app

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.util.Log
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.ImageButton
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
    private val draft = root.findViewById<EditText>(R.id.studio_draft)
    private val wave = root.findViewById<View>(R.id.studio_wave)
    private val record = root.findViewById<ImageButton>(R.id.studio_record)
    private val clear = root.findViewById<View>(R.id.studio_clear)
    private val check = root.findViewById<View>(R.id.studio_check)
    private val checkArrow = root.findViewById<View>(R.id.studio_check_arrow)
    private val checkProgress = root.findViewById<View>(R.id.studio_check_progress)
    private val message = root.findViewById<TextView>(R.id.studio_message)
    private val tally = root.findViewById<View>(R.id.studio_tally)
    private val claimCards = root.findViewById<LinearLayout>(R.id.studio_claims)
    private val requests =
        ThreadPoolExecutor(
            PARALLEL_REQUESTS,
            PARALLEL_REQUESTS,
            IDLE_THREAD_SECONDS,
            TimeUnit.SECONDS,
            LinkedBlockingQueue(),
        ).apply { allowCoreThreadTimeOut(true) }
    private val claims = mutableListOf<Claim>()
    private var phase: StudioPhase = StudioPhase.Idle

    init {
        draft.onTextChanged(::render)
        record.setOnClickListener { recordTapped() }
        clear.setOnClickListener { clearAll() }
        check.setOnClickListener { checkDraft() }
        render()
    }

    fun startRecording() {
        clearAll()
        val recorder =
            DraftRecorder(
                onPhrase = { wav -> activity.runOnUiThread { addPhrase(wav) } },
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
        val text = draft.text.toString()
        clearResults()
        phase = StudioPhase.Checking(pendingChecks = 1)
        render()
        requests.execute { checkText(text) }
    }

    private fun addPhrase(wav: ByteArray) {
        phase = phase.adding(1)
        render()
        requests.execute {
            try {
                val text = Api.transcribe(wav).trim()
                activity.runOnUiThread { addTranscription(text) }
            } catch (error: IOException) {
                Log.e(TAG, "Transcription of a ${wav.size} byte phrase failed", error)
                activity.runOnUiThread { showFailure(error) }
            }
        }
    }

    private fun addTranscription(text: String) {
        if (text.isNotEmpty()) {
            draft.append(if (draft.text.isEmpty()) text else " $text")
            requests.execute { checkText(text) }
        } else {
            finishCheck()
        }
    }

    private fun checkText(text: String) {
        try {
            val newClaims = Api.checkText(text, SessionStore.freshAccessToken(activity))
            activity.runOnUiThread {
                addClaims(newClaims)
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

    private fun addClaims(newClaims: List<Claim>) {
        claims.addAll(newClaims)
        for (claim in newClaims) {
            val card = claimCard(claimCards, claim)
            card.alpha = 0f
            claimCards.addView(card)
            card.animate().alpha(1f).setDuration(FADE_IN_MILLISECONDS)
        }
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
        claims.clear()
        claimCards.removeAllViews()
        message.showMessage("")
    }

    private fun hideKeyboard() {
        draft.clearFocus()
        activity.getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(draft.windowToken, 0)
    }

    private fun render() {
        val isIdle = phase == StudioPhase.Idle
        val isRecording = phase is StudioPhase.Recording
        val isChecking = phase is StudioPhase.Checking
        val hasDraft = draft.text.isNotBlank()
        draft.visibility = visibleIf(!isRecording)
        draft.isEnabled = isIdle
        wave.visibility = visibleIf(isRecording)
        record.isEnabled = !isChecking
        record.setImageResource(if (isRecording) R.drawable.ic_stop else R.drawable.ic_mic)
        record.imageTintList = ColorStateList.valueOf(activity.getColor(if (isRecording) R.color.white else R.color.ampolla))
        record.setBackgroundResource(if (isRecording) R.drawable.oval else R.drawable.oval_outline)
        record.backgroundTintList = if (isRecording) ColorStateList.valueOf(activity.getColor(R.color.verdict_red)) else null
        record.contentDescription = activity.getString(if (isRecording) R.string.studio_stop else R.string.studio_record)
        clear.visibility = visibleIf(isIdle && (draft.text.isNotEmpty() || claims.isNotEmpty()))
        check.showEnabled(isIdle && hasDraft, isBusy = isChecking)
        checkArrow.visibility = visibleIf(!isChecking)
        checkProgress.visibility = visibleIf(isChecking)
        tally.showTally(claims.map { it.verdict }, TALLY_NUMBER_SP)
    }

    private companion object {
        const val TAG = "Studio"
        const val PARALLEL_REQUESTS = 4
        const val IDLE_THREAD_SECONDS = 30L
        const val FADE_IN_MILLISECONDS = 300L
        const val TALLY_NUMBER_SP = 20f
    }
}
