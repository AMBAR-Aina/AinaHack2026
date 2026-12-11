package com.ainahack.app

import org.json.JSONObject

// Declared from least to most severe, so ordinal ranks severity.
enum class Verdict(
    val labelId: Int,
    val bannerTitleId: Int,
    val videoColorId: Int,
) {
    GREEN(R.string.verdict_green, R.string.popup_verdict_green, R.color.verdict_green_video),
    AMBER(R.string.verdict_amber, R.string.popup_verdict_amber, R.color.verdict_amber_video),
    RED(R.string.verdict_red, R.string.popup_verdict_red, R.color.verdict_red_video),
}

// What the popup shows: exactly the server's last `display` message (docs/LIVE_PROTOCOL.md).
sealed interface Display {
    data object Hidden : Display

    data object Listening : Display

    data class Checked(
        val verdict: Verdict,
        val claim: String,
        val reason: String,
    ) : Display

    companion object {
        fun parse(json: String): Display {
            val message = JSONObject(json)
            require(message.getString("type") == "display") { "Unexpected live message: $json" }
            return when (val state = message.getString("state")) {
                "hidden" -> Hidden
                "listening" -> Listening
                "verdict" ->
                    Checked(
                        verdict = Verdict.valueOf(message.getString("verdict").uppercase()),
                        claim = message.getString("claim"),
                        reason = message.getString("reason"),
                    )
                else -> throw IllegalArgumentException("Unknown display state: $state")
            }
        }
    }
}
