package com.ainahack.app

import android.Manifest
import android.animation.ObjectAnimator
import android.animation.PropertyValuesHolder
import android.animation.ValueAnimator
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.view.LayoutInflater
import android.view.View
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import java.util.concurrent.Executors

// Studio tab: the creator reads a draft aloud. Each phrase is transcribed and shown as soon as they
// pause, then fact-checked with the same speech-to-text and fact check as reel audio.
class StudioPanel(
    private val activity: Activity,
    root: View,
    private val requestMicrophone: () -> Unit,
) {
    private val inflater = LayoutInflater.from(activity)
    private val recordButton = root.findViewById<ImageButton>(R.id.studio_record_button)
    private val pulse = root.findViewById<View>(R.id.studio_record_pulse)
    private val timer = root.findViewById<TextView>(R.id.studio_timer)
    private val status = root.findViewById<TextView>(R.id.studio_status)
    private val progress = root.findViewById<ProgressBar>(R.id.studio_progress)
    private val transcriptCard = root.findViewById<View>(R.id.studio_transcript_card)
    private val transcript = root.findViewById<LinearLayout>(R.id.studio_transcript)
    private val claimsHeading = root.findViewById<View>(R.id.studio_claims_heading)
    private val claims = root.findViewById<LinearLayout>(R.id.studio_claims)
    private val noClaims = root.findViewById<View>(R.id.studio_no_claims)
    private val handler = Handler(Looper.getMainLooper())
    private val requestExecutor = Executors.newFixedThreadPool(PARALLEL_REQUESTS)
    private val pulseAnimator =
        ObjectAnimator
            .ofPropertyValuesHolder(
                pulse,
                PropertyValuesHolder.ofFloat(View.SCALE_X, 1f, PULSE_SCALE),
                PropertyValuesHolder.ofFloat(View.SCALE_Y, 1f, PULSE_SCALE),
                PropertyValuesHolder.ofFloat(View.ALPHA, PULSE_ALPHA, 0f),
            ).apply {
                duration = PULSE_DURATION_MILLISECONDS
                repeatCount = ValueAnimator.INFINITE
            }
    private var recorder: DraftRecorder? = null
    private var pendingPhraseCount = 0
    private val showRecordedTime =
        object : Runnable {
            override fun run() {
                recorder?.let {
                    timer.text = formatSeconds(it.recordedSeconds)
                    handler.postDelayed(this, TIMER_INTERVAL_MILLISECONDS)
                }
            }
        }

    init {
        recordButton.setOnClickListener {
            val activeRecorder = recorder
            if (activeRecorder != null) {
                activeRecorder.finish()
            } else if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                startRecording()
            } else {
                requestMicrophone()
            }
        }
        showIdle()
    }

    // Pre: the app holds RECORD_AUDIO.
    fun startRecording() {
        val draftRecorder =
            DraftRecorder(
                onPhrase = { wav -> activity.runOnUiThread { addPhrase(wav) } },
                onFinished = { activity.runOnUiThread(::showFinishing) },
            )
        recorder = draftRecorder
        draftRecorder.start()
        transcript.removeAllViews()
        claims.removeAllViews()
        transcriptCard.visibility = View.GONE
        claimsHeading.visibility = View.GONE
        noClaims.visibility = View.GONE
        recordButton.setBackgroundResource(R.drawable.record_button_recording)
        recordButton.setImageResource(R.drawable.ic_stop)
        recordButton.contentDescription = activity.getString(R.string.studio_stop)
        status.setText(R.string.studio_recording)
        pulseAnimator.start()
        handler.post(showRecordedTime)
    }

    fun release() {
        recorder?.finish()
        requestExecutor.shutdown()
    }

    private fun addPhrase(wav: ByteArray) {
        val phrase = inflater.inflate(R.layout.transcript_phrase, transcript, false) as TextView
        showPhraseState(phrase, activity.getString(R.string.studio_transcribing), R.color.grey, R.color.paper_2)
        transcript.addView(phrase)
        transcriptCard.visibility = View.VISIBLE
        pendingPhraseCount++
        requestExecutor.execute { transcribe(wav, phrase) }
    }

    // Runs on a request thread. Failures are caught to show on the phrase: the other phrases go on.
    private fun transcribe(
        wav: ByteArray,
        phrase: TextView,
    ) {
        val text =
            try {
                StudioClient.transcribe(wav).trim()
            } catch (error: Exception) {
                Log.e(TAG, "Transcription of a ${wav.size} byte phrase failed", error)
                null
            }
        when {
            text == null ->
                activity.runOnUiThread {
                    showPhraseState(
                        phrase,
                        activity.getString(R.string.studio_transcription_failed),
                        R.color.grey,
                        R.color.verdict_red_background,
                    )
                    finishPhrase()
                }
            text.isEmpty() ->
                activity.runOnUiThread {
                    transcript.removeView(phrase)
                    if (transcript.childCount == 0) transcriptCard.visibility = View.GONE
                    finishPhrase()
                }
            else -> {
                activity.runOnUiThread { showPhraseState(phrase, text, R.color.ink, R.color.paper_2) }
                checkPhrase(text, phrase)
            }
        }
    }

    // Runs on a request thread.
    private fun checkPhrase(
        text: String,
        phrase: TextView,
    ) {
        val outcome =
            try {
                FactCheckOutcome.Checked(StudioClient.checkText(text, SessionStore.freshAccessToken(activity)))
            } catch (error: Exception) {
                Log.e(TAG, "Fact check of \"$text\" failed", error)
                FactCheckOutcome.Failed(error.toString())
            }
        activity.runOnUiThread {
            when (outcome) {
                is FactCheckOutcome.Checked -> showPhraseCheck(phrase, text, outcome.factCheck)
                is FactCheckOutcome.Failed -> showPhraseState(phrase, text, R.color.grey, R.color.paper)
            }
            finishPhrase()
        }
    }

    private fun showPhraseCheck(
        phrase: TextView,
        text: String,
        factCheck: FactCheck,
    ) {
        val mostSevereClaim = factCheck.claims.maxByOrNull { it.verdict.ordinal }
        if (mostSevereClaim == null) {
            showPhraseState(phrase, text, R.color.ink, R.color.paper)
        } else {
            showPhraseState(phrase, text, R.color.ink, verdictStyle(mostSevereClaim.verdict).backgroundColorId)
        }
        factCheck.claims.forEach { claims.addView(claimCard(it)) }
        if (factCheck.claims.isNotEmpty()) claimsHeading.visibility = View.VISIBLE
    }

    private fun showPhraseState(
        phrase: TextView,
        text: String,
        textColorId: Int,
        backgroundColorId: Int,
    ) {
        phrase.text = text
        phrase.setTextColor(activity.getColor(textColorId))
        (phrase.background.mutate() as GradientDrawable).setColor(activity.getColor(backgroundColorId))
    }

    private fun finishPhrase() {
        pendingPhraseCount--
        if (recorder == null && pendingPhraseCount == 0) showDone()
    }

    private fun showFinishing() {
        recorder = null
        pulseAnimator.end()
        pulse.alpha = 0f
        if (pendingPhraseCount == 0) {
            showDone()
        } else {
            recordButton.isEnabled = false
            recordButton.alpha = DISABLED_ALPHA
            progress.visibility = View.VISIBLE
            status.setText(R.string.studio_finishing)
        }
    }

    private fun showDone() {
        showIdle()
        if (claims.childCount == 0 && transcript.childCount > 0) noClaims.visibility = View.VISIBLE
    }

    private fun showIdle() {
        recordButton.isEnabled = true
        recordButton.alpha = 1f
        recordButton.setBackgroundResource(R.drawable.record_button_idle)
        recordButton.setImageResource(R.drawable.ic_mic)
        recordButton.contentDescription = activity.getString(R.string.studio_record)
        progress.visibility = View.GONE
        timer.text = formatSeconds(0f)
        status.setText(R.string.studio_idle)
    }

    private fun claimCard(claim: Claim): View {
        val card = inflater.inflate(R.layout.claim_card, claims, false)
        val verdictTag = card.findViewById<TextView>(R.id.claim_verdict)
        val style = verdictStyle(claim.verdict)
        val foregroundColor = activity.getColor(style.foregroundColorId)
        verdictTag.setText(style.labelId)
        verdictTag.compoundDrawableTintList = ColorStateList.valueOf(foregroundColor)
        (verdictTag.background.mutate() as GradientDrawable).setColor(activity.getColor(style.backgroundColorId))
        card.findViewById<TextView>(R.id.claim_text).text = claim.text
        card.findViewById<TextView>(R.id.claim_reason).text = claim.reason
        if (claim.suggestedRewrite.isNotEmpty()) {
            card.findViewById<View>(R.id.claim_rewrite).visibility = View.VISIBLE
            card.findViewById<TextView>(R.id.claim_rewrite_text).text = claim.suggestedRewrite
        }
        if (claim.sources.isNotEmpty()) {
            val sources = card.findViewById<LinearLayout>(R.id.claim_sources)
            sources.visibility = View.VISIBLE
            claim.sources.forEach { source ->
                val link = inflater.inflate(R.layout.claim_source, sources, false) as TextView
                link.text = source.title
                link.setOnClickListener { activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(source.url))) }
                sources.addView(link)
            }
        }
        return card
    }

    private fun formatSeconds(seconds: Float): String {
        val wholeSeconds = seconds.toInt()
        return "%d:%02d".format(wholeSeconds / 60, wholeSeconds % 60)
    }

    private class VerdictStyle(
        val labelId: Int,
        val foregroundColorId: Int,
        val backgroundColorId: Int,
    )

    private fun verdictStyle(verdict: Verdict): VerdictStyle =
        when (verdict) {
            Verdict.GREEN -> VerdictStyle(R.string.verdict_green, R.color.verdict_green, R.color.verdict_green_background)
            Verdict.AMBER -> VerdictStyle(R.string.verdict_amber, R.color.verdict_amber, R.color.verdict_amber_background)
            Verdict.RED -> VerdictStyle(R.string.verdict_red, R.color.verdict_red, R.color.verdict_red_background)
        }

    private companion object {
        const val TAG = "Studio"
        const val PARALLEL_REQUESTS = 4
        const val TIMER_INTERVAL_MILLISECONDS = 200L
        const val PULSE_DURATION_MILLISECONDS = 1_100L
        const val PULSE_SCALE = 1.45f
        const val PULSE_ALPHA = 0.55f
        const val DISABLED_ALPHA = 0.52f
    }
}
