package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.view.accessibility.AccessibilityEvent

// Only hosts the popup: a TYPE_ACCESSIBILITY_OVERLAY window needs an accessibility service's token.
// The server decides what to show, so this service reads no screen content.
class VerdictOverlayService : AccessibilityService() {
    override fun onServiceConnected() {
        val popup = ReelPopup(this)
        DisplayBridge.showOnOverlay = popup::render
        popup.render(DisplayBridge.state.display)
    }

    override fun onUnbind(intent: Intent): Boolean {
        DisplayBridge.showOnOverlay = {}
        return super.onUnbind(intent)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent) {}

    override fun onInterrupt() {}
}
