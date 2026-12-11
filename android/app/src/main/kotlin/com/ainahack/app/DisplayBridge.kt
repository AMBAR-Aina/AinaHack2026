package com.ainahack.app

data class LiveState(
    val isCapturing: Boolean,
    val display: Display,
    val errorMessage: String,
)

// LiveCaptureService publishes; the popup and MainActivity render. All run in the app process.
// Pre: publish() and both listeners run on the main thread.
object DisplayBridge {
    var state = LiveState(isCapturing = false, display = Display.Hidden, errorMessage = "")
        private set

    // Set while the overlay service is connected; without it there is no window to draw on.
    var showOnOverlay: (Display) -> Unit = {}

    // Set while MainActivity is in the foreground.
    var showInApp: (LiveState) -> Unit = {}

    fun publish(newState: LiveState) {
        state = newState
        showOnOverlay(newState.display)
        showInApp(newState)
    }
}
