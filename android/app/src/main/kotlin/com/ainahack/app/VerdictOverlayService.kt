package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.view.accessibility.AccessibilityEvent

class VerdictOverlayService : AccessibilityService() {
    private lateinit var popup: ReelPopup

    override fun onServiceConnected() {
        popup = ReelPopup(this)
        DisplayBridge.showOnOverlay = popup::render
        popup.render(DisplayBridge.state)
        if (DisplayBridge.isWaitingForOverlay) {
            startActivity(
                Intent(this, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT),
            )
        }
    }

    override fun onUnbind(intent: Intent): Boolean {
        DisplayBridge.showOnOverlay = {}
        popup.release()
        return super.onUnbind(intent)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent) {}

    override fun onInterrupt() {}
}
