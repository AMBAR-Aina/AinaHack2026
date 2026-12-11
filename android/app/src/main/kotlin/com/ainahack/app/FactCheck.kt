package com.ainahack.app

data class Source(
    val title: String,
    val url: String,
)

data class Claim(
    val text: String,
    val verdict: Verdict,
    val reason: String,
    val suggestedRewrite: String,
    val sources: List<Source>,
)

data class FactCheck(
    val claims: List<Claim>,
)

sealed interface FactCheckOutcome {
    data class Checked(
        val factCheck: FactCheck,
    ) : FactCheckOutcome

    data class Failed(
        val message: String,
    ) : FactCheckOutcome
}
