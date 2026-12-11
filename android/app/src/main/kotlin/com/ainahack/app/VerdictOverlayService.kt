package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.view.accessibility.AccessibilityEvent

// Only hosts the popup: a TYPE_ACCESSIBILITY_OVERLAY window needs an accessibility service's token.
// The server decides what to show, so this service reads no screen content.
class VerdictOverlayService : AccessibilityService() {
    override fun onServiceConnected() {
        val popup = ReelPopup(this)
        val mainThread = Handler(Looper.getMainLooper())
        DisplayBridge.show = { display -> mainThread.post { popup.render(display) } }
    }

    override fun onUnbind(intent: Intent): Boolean {
        DisplayBridge.show = {}
        return super.onUnbind(intent)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent) {}

    override fun onInterrupt() {}
}
