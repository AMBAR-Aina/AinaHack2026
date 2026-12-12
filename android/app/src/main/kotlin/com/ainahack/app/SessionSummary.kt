package com.ainahack.app

import android.animation.ValueAnimator
import android.app.Activity
import android.view.View
import android.view.animation.DecelerateInterpolator
import android.widget.LinearLayout
import android.widget.TextView

fun formatDuration(milliseconds: Long): String {
    val totalSeconds = milliseconds / MILLISECONDS_PER_SECOND
    val hours = totalSeconds / SECONDS_PER_HOUR
    val minutes = totalSeconds % SECONDS_PER_HOUR / SECONDS_PER_MINUTE
    val seconds = totalSeconds % SECONDS_PER_MINUTE
    return if (hours > 0) "%d:%02d:%02d".format(hours, minutes, seconds) else "%d:%02d".format(minutes, seconds)
}

class SessionSummary(
    private val activity: Activity,
    private val root: View,
) {
    private val fakesCount = root.findViewById<TextView>(R.id.summary_fakes_count)
    private val fakesLabel = root.findViewById<TextView>(R.id.summary_fakes_label)
    private val duration = root.findViewById<TextView>(R.id.summary_duration)
    private val checked = root.findViewById<TextView>(R.id.summary_checked)
    private val falseShare = root.findViewById<TextView>(R.id.summary_false_share)
    private val tally = root.findViewById<View>(R.id.summary_tally)
    private val empty = root.findViewById<View>(R.id.summary_empty)
    private val claims = root.findViewById<LinearLayout>(R.id.summary_claims)

    init {
        root.findViewById<View>(R.id.summary_close).setOnClickListener { hide() }
        root.findViewById<View>(R.id.summary_back).setOnClickListener { hide() }
    }

    fun show(session: LiveSession) {
        val fakes = session.claims.count { it.verdict == Verdict.RED }
        val falsePercent = if (session.claims.isEmpty()) 0 else fakes * PERCENT / session.claims.size
        fakesCount.setTextColor(activity.getColor(if (fakes > 0) R.color.verdict_red else R.color.verdict_green))
        fakesLabel.text = activity.resources.getQuantityString(R.plurals.summary_fakes, fakes)
        duration.text = formatDuration(session.stoppedAtMillis - session.startedAtMillis)
        checked.text = session.claims.size.toString()
        falseShare.text = activity.getString(R.string.summary_percent, falsePercent)
        tally.showTally(session.claims.map { it.verdict }, TALLY_NUMBER_SP)
        empty.visibility = visibleIf(session.claims.isEmpty())
        claims.removeAllViews()
        for (claim in session.claims.asReversed()) claims.addView(claimCard(claims, claim))
        root.scrollTo(0, 0)
        root.visibility = View.VISIBLE
        root.alpha = 0f
        root.translationY = ENTER_OFFSET_DP * activity.resources.displayMetrics.density
        root
            .animate()
            .alpha(1f)
            .translationY(0f)
            .setDuration(ENTER_MILLISECONDS)
            .setInterpolator(DecelerateInterpolator())
        ValueAnimator
            .ofInt(0, fakes)
            .apply {
                duration = COUNT_UP_MILLISECONDS
                startDelay = ENTER_MILLISECONDS / 2
                interpolator = DecelerateInterpolator()
                addUpdateListener { fakesCount.text = it.animatedValue.toString() }
            }.start()
    }

    private fun hide() {
        root
            .animate()
            .alpha(0f)
            .translationY(ENTER_OFFSET_DP * activity.resources.displayMetrics.density)
            .setDuration(EXIT_MILLISECONDS)
            .withEndAction { root.visibility = View.GONE }
    }

    private companion object {
        const val PERCENT = 100
        const val TALLY_NUMBER_SP = 24f
        const val ENTER_OFFSET_DP = 40
        const val ENTER_MILLISECONDS = 420L
        const val EXIT_MILLISECONDS = 260L
        const val COUNT_UP_MILLISECONDS = 900L
    }
}

private const val MILLISECONDS_PER_SECOND = 1_000
private const val SECONDS_PER_MINUTE = 60
private const val SECONDS_PER_HOUR = 3_600
