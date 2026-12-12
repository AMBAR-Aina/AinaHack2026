package com.ainahack.app

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Color
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.TextPaint
import android.text.method.LinkMovementMethod
import android.text.style.BackgroundColorSpan
import android.text.style.ClickableSpan
import android.text.style.ForegroundColorSpan
import android.util.AttributeSet
import android.view.View
import android.view.animation.DecelerateInterpolator
import android.widget.TextView

sealed interface PhraseState {
    data object Hearing : PhraseState

    data object Checking : PhraseState

    data object Clear : PhraseState

    data class Flagged(
        val claims: List<Claim>,
    ) : PhraseState {
        val verdict: Verdict get() = claims.maxBy { it.verdict.severity }.verdict
    }
}

data class Phrase(
    val text: String,
    val state: PhraseState,
)

// The draft as it is heard and checked: words still being spoken are grey, new words fade in,
// phrases being checked breathe, and checked phrases with a claim are highlighted in its verdict colour;
// tapping a highlighted phrase opens its claims.
class TranscriptView(
    context: Context,
    attributes: AttributeSet,
) : TextView(context, attributes) {
    var onClaimsTapped: (List<Claim>) -> Unit = {}
    private var phrases = listOf<Phrase>()
    private var shownText = ""
    private var newTextStart = 0
    private var newTextAlpha = 1f
    private var checkingAlpha = 1f
    private val reveal =
        ValueAnimator.ofFloat(0f, 1f).apply {
            duration = REVEAL_MILLISECONDS
            interpolator = DecelerateInterpolator()
            addUpdateListener {
                newTextAlpha = it.animatedValue as Float
                render()
            }
        }
    private val breath =
        ValueAnimator.ofFloat(1f, CHECKING_MIN_ALPHA).apply {
            duration = BREATH_MILLISECONDS
            repeatMode = ValueAnimator.REVERSE
            repeatCount = ValueAnimator.INFINITE
            addUpdateListener {
                checkingAlpha = it.animatedValue as Float
                render()
            }
        }

    init {
        movementMethod = LinkMovementMethod.getInstance()
        highlightColor = Color.TRANSPARENT
    }

    fun show(newPhrases: List<Phrase>) {
        phrases = newPhrases
        val text = newPhrases.joinToString(" ") { it.text }
        if (text != shownText) {
            newTextStart = shownText.commonPrefixWith(text).length
            shownText = text
            reveal.start()
        }
        val isChecking = newPhrases.any { it.state == PhraseState.Checking }
        if (isChecking && !breath.isStarted) breath.start()
        if (!isChecking && breath.isStarted) {
            breath.cancel()
            checkingAlpha = 1f
        }
        visibility = visibleIf(text.isNotEmpty())
        render()
    }

    override fun onDetachedFromWindow() {
        reveal.cancel()
        breath.cancel()
        super.onDetachedFromWindow()
    }

    private fun render() {
        val styled = SpannableStringBuilder()
        for (phrase in phrases) {
            if (styled.isNotEmpty()) styled.append(" ")
            val start = styled.length
            styled.append(phrase.text)
            val end = styled.length
            when (val state = phrase.state) {
                PhraseState.Hearing -> styled.color(start, end, R.color.grey, 1f)
                PhraseState.Checking -> styled.color(start, end, R.color.ink, checkingAlpha)
                PhraseState.Clear -> styled.color(start, end, R.color.ink, 1f)
                is PhraseState.Flagged -> {
                    styled.color(start, end, R.color.ink, 1f)
                    val highlight = context.getColor(state.verdict.lightColorId) and RGB_MASK or HIGHLIGHT_ALPHA
                    styled.setSpan(BackgroundColorSpan(highlight), start, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                    styled.setSpan(ClaimsSpan(state.claims), start, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                }
            }
        }
        text = styled
    }

    private inner class ClaimsSpan(
        private val claims: List<Claim>,
    ) : ClickableSpan() {
        override fun onClick(widget: View) = onClaimsTapped(claims)

        override fun updateDrawState(paint: TextPaint) = Unit
    }

    private fun SpannableStringBuilder.color(
        start: Int,
        end: Int,
        colorId: Int,
        alpha: Float,
    ) {
        val newStart = newTextStart.coerceIn(start, end)
        if (newStart > start) setSpan(ForegroundColorSpan(withAlpha(colorId, alpha)), start, newStart, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        if (end > newStart) {
            setSpan(ForegroundColorSpan(withAlpha(colorId, alpha * newTextAlpha)), newStart, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
    }

    private fun withAlpha(
        colorId: Int,
        alpha: Float,
    ): Int = context.getColor(colorId) and RGB_MASK or ((alpha * OPAQUE).toInt() shl ALPHA_SHIFT)

    private companion object {
        const val REVEAL_MILLISECONDS = 420L
        const val BREATH_MILLISECONDS = 700L
        const val CHECKING_MIN_ALPHA = 0.45f
        const val RGB_MASK = 0x00FFFFFF
        const val HIGHLIGHT_ALPHA = 0x40 shl 24
        const val ALPHA_SHIFT = 24
        const val OPAQUE = 255
    }
}
