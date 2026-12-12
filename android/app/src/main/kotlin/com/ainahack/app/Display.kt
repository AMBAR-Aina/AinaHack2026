package com.ainahack.app

import org.json.JSONObject

sealed interface Display {
    data object Hidden : Display

    data object Listening : Display

    data class Checked(
        val verdict: Verdict,
        val claim: String,
        val reason: String,
        val sources: List<Source>,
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
                        verdict = Verdict.parse(message.getString("verdict")),
                        claim = message.getString("claim"),
                        reason = message.getString("reason"),
                        sources = parseWebSources(message.getJSONArray("sources")),
                    )
                else -> throw IllegalArgumentException("Unknown display state: $state")
            }
        }
    }
}
