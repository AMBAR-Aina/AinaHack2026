package com.ainahack.app

import org.json.JSONObject

// Declared from least to most severe, so ordinal ranks severity.
enum class Verdict { GREEN, AMBER, RED }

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
