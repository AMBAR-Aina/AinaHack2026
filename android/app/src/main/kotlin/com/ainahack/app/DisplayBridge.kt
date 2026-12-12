package com.ainahack.app

data class LiveSession(
    val startedAtMillis: Long,
    val stoppedAtMillis: Long,
    val claims: List<Claim>,
) {
    fun adding(display: Display): LiveSession =
        if (display is Display.Checked && claims.none { it.text == display.claim }) {
            copy(claims = claims + Claim(display.claim, display.verdict, display.reason, display.sources))
        } else {
            this
        }
}

data class LiveState(
    val isCapturing: Boolean,
    val display: Display,
    val errorMessage: String,
    val session: LiveSession,
)

object DisplayBridge {
    var state =
        LiveState(
            isCapturing = false,
            display = Display.Hidden,
            errorMessage = "",
            session = LiveSession(startedAtMillis = 0, stoppedAtMillis = 0, claims = emptyList()),
        )
        private set

    var showOnOverlay: (LiveState) -> Unit = {}

    var showInApp: (LiveState) -> Unit = {}

    var requestCheck: () -> Unit = {}

    var changeMode: (LiveMode) -> Unit = {}

    var isWaitingForOverlay = false

    fun publish(newState: LiveState) {
        state = newState
        showOnOverlay(newState)
        showInApp(newState)
    }
}
