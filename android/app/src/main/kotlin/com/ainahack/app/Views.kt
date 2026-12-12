package com.ainahack.app

import android.app.Activity
import android.app.Dialog
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.InsetDrawable
import android.net.Uri
import android.text.Editable
import android.text.TextWatcher
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import java.io.IOException

fun ImageView.showVerdict(
    verdict: Verdict,
    colorId: Int,
) {
    setImageResource(verdict.glyphId)
    backgroundTintList = ColorStateList.valueOf(context.getColor(colorId))
    contentDescription = context.getString(verdict.labelId)
}

fun TextView.showSource(sources: List<Source>) {
    val source = sources.firstOrNull()
    visibility = visibleIf(source != null)
    if (source != null) {
        text = source.host
        contentDescription = source.title
        setOnClickListener {
            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(source.url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }
}

fun View.showTally(
    verdicts: List<Verdict>,
    numberSizeSp: Float,
) {
    visibility = visibleIf(verdicts.isNotEmpty())
    val badgeSizePixels = (numberSizeSp * BADGE_TO_NUMBER_RATIO * resources.displayMetrics.density).toInt()
    for ((verdict, ids) in TALLY_IDS) {
        val count = verdicts.count { it == verdict }
        val badge = findViewById<ImageView>(ids.badge)
        badge.showVerdict(verdict, verdict.lightColorId)
        badge.layoutParams.width = badgeSizePixels
        badge.layoutParams.height = badgeSizePixels
        val number = findViewById<TextView>(ids.count)
        number.text = count.toString()
        number.textSize = numberSizeSp
        val bar = findViewById<View>(ids.bar)
        bar.visibility = visibleIf(count > 0)
        bar.backgroundTintList = ColorStateList.valueOf(context.getColor(verdict.lightColorId))
        bar.layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, count.toFloat())
    }
    requestLayout()
}

fun claimCard(
    parent: ViewGroup,
    claim: Claim,
): View {
    val card = LayoutInflater.from(parent.context).inflate(R.layout.claim_card, parent, false)
    card.findViewById<ImageView>(R.id.claim_badge).showVerdict(claim.verdict, claim.verdict.lightColorId)
    card.findViewById<TextView>(R.id.claim_text).text = claim.text
    card.findViewById<TextView>(R.id.claim_reason).text = claim.reason
    card.findViewById<TextView>(R.id.claim_source).showSource(claim.sources)
    return card
}

fun showDialog(
    activity: Activity,
    content: View,
): Dialog {
    val dialog = Dialog(activity)
    dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
    dialog.setContentView(content)
    val sideMarginPixels = (DIALOG_SIDE_MARGIN_DP * activity.resources.displayMetrics.density).toInt()
    dialog.window?.setBackgroundDrawable(InsetDrawable(ColorDrawable(Color.TRANSPARENT), sideMarginPixels, 0, sideMarginPixels, 0))
    dialog.window?.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
    dialog.show()
    return dialog
}

fun visibleIf(isVisible: Boolean): Int = if (isVisible) View.VISIBLE else View.GONE

fun View.showEnabled(
    isEnabled: Boolean,
    isBusy: Boolean,
) {
    this.isEnabled = isEnabled
    alpha = if (isEnabled || isBusy) 1f else DISABLED_ALPHA
}

fun TextView.showMessage(message: String) {
    text = message
    visibility = visibleIf(message.isNotEmpty())
}

fun describe(error: IOException): String = error.message ?: error.toString()

fun EditText.onTextChanged(action: () -> Unit) =
    addTextChangedListener(
        object : TextWatcher {
            override fun beforeTextChanged(
                text: CharSequence,
                start: Int,
                count: Int,
                after: Int,
            ) {}

            override fun onTextChanged(
                text: CharSequence,
                start: Int,
                before: Int,
                count: Int,
            ) {}

            override fun afterTextChanged(text: Editable) = action()
        },
    )

private class TallyIds(
    val badge: Int,
    val count: Int,
    val bar: Int,
)

private val TALLY_IDS =
    listOf(
        Verdict.RED to TallyIds(R.id.tally_red_badge, R.id.tally_red_count, R.id.tally_red_bar),
        Verdict.AMBER to TallyIds(R.id.tally_amber_badge, R.id.tally_amber_count, R.id.tally_amber_bar),
        Verdict.GREEN to TallyIds(R.id.tally_green_badge, R.id.tally_green_count, R.id.tally_green_bar),
    )

private const val BADGE_TO_NUMBER_RATIO = 0.9f
private const val DISABLED_ALPHA = 0.4f
private const val DIALOG_SIDE_MARGIN_DP = 20
