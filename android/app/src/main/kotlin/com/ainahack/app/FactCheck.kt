package com.ainahack.app

// Declared from least to most severe, so ordinal ranks severity.
enum class Verdict { GREEN, AMBER, RED }

data class Claim(val text: String, val verdict: Verdict, val reason: String)

data class FactCheck(val claims: List<Claim>)

sealed interface FactCheckOutcome {
    data class Checked(val factCheck: FactCheck) : FactCheckOutcome

    data class Failed(val message: String) : FactCheckOutcome
}
