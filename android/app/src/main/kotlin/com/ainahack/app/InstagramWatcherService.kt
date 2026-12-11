package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.util.Log
import android.view.accessibility.AccessibilityEvent

// Receives only Instagram events: res/xml/instagram_watcher_service.xml filters by package.
class InstagramWatcherService : AccessibilityService() {
    override fun onAccessibilityEvent(event: AccessibilityEvent) {
        Log.d(TAG, "Instagram event: ${AccessibilityEvent.eventTypeToString(event.eventType)}")
    }

    override fun onInterrupt() {}

    private companion object {
        const val TAG = "InstagramWatcher"
    }
}
