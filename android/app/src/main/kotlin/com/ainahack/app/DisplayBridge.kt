package com.ainahack.app

// LiveCaptureService receives displays; VerdictOverlayService owns the popup. Both run in the app process.
object DisplayBridge {
    // Set while the overlay service is connected; without it there is no window to draw on.
    @Volatile
    var show: (Display) -> Unit = {}
}
