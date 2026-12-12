package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.view.accessibility.AccessibilityEvent

class VerdictOverlayService : AccessibilityService() {
    private lateinit var popup: ReelPopup
    private lateinit var alert: ScreenAlert

    override fun onServiceConnected() {
        alert = ScreenAlert(this)
        popup = ReelPopup(this)
        DisplayBridge.showOnOverlay = ::render
        render(DisplayBridge.state)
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
        alert.release()
        return super.onUnbind(intent)
    }

    private fun render(state: LiveState) {
        alert.render(state)
        popup.render(state)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent) {}

    override fun onInterrupt() {}
}
