package com.ainahack.app

import java.time.OffsetDateTime

enum class Verdict(
    val severity: Int,
    val labelId: Int,
    val titleId: Int,
    val lightColorId: Int,
    val videoColorId: Int,
    val glyphId: Int,
) {
    GREEN(
        0,
        R.string.verdict_green,
        R.string.verdict_title_green,
        R.color.verdict_green,
        R.color.verdict_green_video,
        R.drawable.glyph_green,
    ),
    AMBER(
        1,
        R.string.verdict_amber,
        R.string.verdict_title_amber,
        R.color.verdict_amber,
        R.color.verdict_amber_video,
        R.drawable.glyph_amber,
    ),
    RED(2, R.string.verdict_red, R.string.verdict_title_red, R.color.verdict_red, R.color.verdict_red_video, R.drawable.glyph_red),
    ;

    companion object {
        fun parse(value: String): Verdict = valueOf(value.uppercase())
    }
}

data class Source(
    val title: String,
    val url: String,
    val host: String,
)

data class Claim(
    val text: String,
    val verdict: Verdict,
    val reason: String,
    val sources: List<Source>,
)

data class StoredFactCheck(
    val inputText: String,
    val createdAt: OffsetDateTime,
    val claims: List<Claim>,
)

fun List<Claim>.mostSevere(): Claim? = maxByOrNull { it.verdict.severity }
