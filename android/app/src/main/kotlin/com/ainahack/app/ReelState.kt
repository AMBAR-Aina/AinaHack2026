package com.ainahack.app

// Shared by InstagramWatcherService and AudioCaptureService, which run in the same app process.
object ReelState {
    @Volatile
    var isReelOnScreen = false

    // Set by InstagramWatcherService once it can draw; outcomes before that have no popup to show on.
    @Volatile
    var showFactCheckOutcome: (FactCheckOutcome) -> Unit = {}
}
