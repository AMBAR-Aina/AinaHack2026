package com.ainahack.app

data class LiveState(
    val isCapturing: Boolean,
    val display: Display,
    val errorMessage: String,
)

object DisplayBridge {
    var state = LiveState(isCapturing = false, display = Display.Hidden, errorMessage = "")
        private set

    var showOnOverlay: (LiveState) -> Unit = {}

    var showInApp: (LiveState) -> Unit = {}

    var isWaitingForOverlay = false

    fun publish(newState: LiveState) {
        state = newState
        showOnOverlay(newState)
        showInApp(newState)
    }
}
