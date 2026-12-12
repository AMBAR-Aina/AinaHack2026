package com.ainahack.app

import android.app.Activity
import android.content.res.ColorStateList
import android.view.LayoutInflater
import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import java.io.IOException
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

data class HistoryEntry(
    val dateLabel: String,
    val summary: String,
    val claim: Claim,
)

fun historyEntries(
    checks: List<StoredFactCheck>,
    zone: ZoneId,
): List<HistoryEntry> =
    checks.mapNotNull { check ->
        check.claims.mostSevere()?.let { claim ->
            HistoryEntry(DATE_FORMAT.format(check.createdAt.atZoneSameInstant(zone)), truncated(check.inputText), claim)
        }
    }

private fun truncated(text: String): String {
    val flattened = text.lines().joinToString(" ")
    return if (flattened.length > SUMMARY_MAX_CHARACTERS) "${flattened.take(SUMMARY_MAX_CHARACTERS)}…" else flattened
}

private const val SUMMARY_MAX_CHARACTERS = 100
private val DATE_FORMAT = DateTimeFormatter.ofPattern("d LLL", Locale.forLanguageTag("ca"))

class HistoryPanel(
    private val activity: Activity,
    root: View,
    private val showSessionState: () -> Unit,
) {
    private val tally = root.findViewById<View>(R.id.history_tally)
    private val message = root.findViewById<TextView>(R.id.history_message)
    private val empty = root.findViewById<View>(R.id.history_empty)
    private val entries = root.findViewById<LinearLayout>(R.id.history_entries)
    private val inflater = LayoutInflater.from(activity)

    init {
        root.findViewById<View>(R.id.history_sign_out).setOnClickListener {
            SessionStore.signOut(activity)
            showSessionState()
        }
    }

    fun load() {
        Thread {
            try {
                val checks = Api.history(SessionStore.freshAccessToken(activity))
                activity.runOnUiThread { show(historyEntries(checks, ZoneId.systemDefault())) }
            } catch (error: IOException) {
                activity.runOnUiThread {
                    message.showMessage(describe(error))
                    showSessionState()
                }
            }
        }.start()
    }

    private fun show(loaded: List<HistoryEntry>) {
        message.showMessage("")
        tally.showTally(loaded.map { it.claim.verdict }, TALLY_NUMBER_SP)
        empty.visibility = visibleIf(loaded.isEmpty())
        entries.removeAllViews()
        for (entry in loaded) entries.addView(card(entry))
    }

    private fun card(entry: HistoryEntry): View {
        val card = inflater.inflate(R.layout.history_card, entries, false)
        val verdict = entry.claim.verdict
        card.findViewById<TextView>(R.id.history_date).text = entry.dateLabel
        card.findViewById<ImageView>(R.id.history_badge).showVerdict(verdict, verdict.lightColorId)
        card.findViewById<TextView>(R.id.history_said).text = entry.summary
        card.findViewById<ImageView>(R.id.history_arrow).imageTintList = ColorStateList.valueOf(activity.getColor(verdict.lightColorId))
        card.findViewById<TextView>(R.id.history_reason).text = entry.claim.reason
        card.findViewById<TextView>(R.id.history_source).showSource(entry.claim.sources)
        return card
    }

    private companion object {
        const val TALLY_NUMBER_SP = 32f
    }
}
