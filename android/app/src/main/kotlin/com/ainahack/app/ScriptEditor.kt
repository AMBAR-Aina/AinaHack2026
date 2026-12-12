package com.ainahack.app

import android.content.Context
import android.text.Spanned
import android.text.style.BackgroundColorSpan
import android.util.AttributeSet
import android.widget.EditText

sealed interface SentenceCheck {
    data object Checking : SentenceCheck

    data class Checked(
        val claims: List<Claim>,
    ) : SentenceCheck
}

data class Sentence(
    val text: String,
    val start: Int,
    val end: Int,
    val isComplete: Boolean,
)

// The creator's script: checked sentences with a claim are highlighted in their worst verdict colour,
// sentences being checked are shaded grey, and moving the cursor reports the sentence it sits in.
class ScriptEditor(
    context: Context,
    attributes: AttributeSet,
) : EditText(context, attributes) {
    // EditText reports selection changes from its own constructor, before this is set.
    var onCursorSentence: ((String) -> Unit)? = null

    private class CheckSpan(
        color: Int,
    ) : BackgroundColorSpan(color)

    fun sentences(): List<Sentence> =
        SENTENCE
            .findAll(text)
            .mapNotNull { match ->
                val leading = match.value.length - match.value.trimStart().length
                val body = match.value.trim()
                if (body.isEmpty()) {
                    null
                } else {
                    val start = match.range.first + leading
                    val end = start + body.length
                    val isComplete = body.last() in TERMINATORS || (end < text.length && text[end] == '\n')
                    Sentence(body, start, end, isComplete)
                }
            }.toList()

    fun highlight(checks: Map<String, SentenceCheck>) {
        val script = text
        for (span in script.getSpans(0, script.length, CheckSpan::class.java)) script.removeSpan(span)
        for (sentence in sentences()) {
            val color =
                when (val check = checks[sentence.text]) {
                    SentenceCheck.Checking -> context.getColor(R.color.grey) and RGB_MASK or CHECKING_ALPHA
                    is SentenceCheck.Checked ->
                        check.claims.maxByOrNull { it.verdict.severity }?.let {
                            context.getColor(it.verdict.lightColorId) and RGB_MASK or HIGHLIGHT_ALPHA
                        }
                    null -> null
                }
            if (color != null) script.setSpan(CheckSpan(color), sentence.start, sentence.end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
    }

    fun append(phrase: String) {
        val separator = if (text.isEmpty() || text.last().isWhitespace()) "" else " "
        text.append(separator + phrase)
    }

    override fun onSelectionChanged(
        selectionStart: Int,
        selectionEnd: Int,
    ) {
        super.onSelectionChanged(selectionStart, selectionEnd)
        if (selectionStart == selectionEnd) {
            onCursorSentence?.invoke(sentences().firstOrNull { selectionStart in it.start..it.end }?.text ?: "")
        }
    }

    private companion object {
        val SENTENCE = Regex("[^.!?…\\n]+[.!?…]*")
        const val TERMINATORS = ".!?…"
        const val RGB_MASK = 0x00FFFFFF
        const val HIGHLIGHT_ALPHA = 0x40 shl 24
        const val CHECKING_ALPHA = 0x26 shl 24
    }
}
