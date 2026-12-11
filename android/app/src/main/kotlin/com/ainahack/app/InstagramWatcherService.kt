package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.os.Handler
import android.os.Looper
import android.text.TextUtils
import android.view.accessibility.AccessibilityEvent

class InstagramWatcherService : AccessibilityService() {
    private lateinit var reelPopup: ReelPopup

    override fun onServiceConnected() {
        reelPopup = ReelPopup(this)
        val mainThread = Handler(Looper.getMainLooper())
        ReelState.showFactCheckOutcome = { outcome -> mainThread.post { reelPopup.show(outcome) } }
    }

    // Window changes from every app are needed to notice the user leaving Instagram;
    // content changes only matter inside Instagram, where scrolling swaps reels.
    override fun onAccessibilityEvent(event: AccessibilityEvent) {
        if (event.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED ||
            TextUtils.equals(event.packageName, INSTAGRAM_PACKAGE)
        ) {
            ReelState.isReelOnScreen = isReelOnScreen()
            reelPopup.setVisible(ReelState.isReelOnScreen)
        }
    }

    override fun onInterrupt() {}

    private fun isReelOnScreen(): Boolean {
        val activeWindowRoot = rootInActiveWindow
        return activeWindowRoot != null &&
            TextUtils.equals(activeWindowRoot.packageName, INSTAGRAM_PACKAGE) &&
            activeWindowRoot.findAccessibilityNodeInfosByViewId(REELS_VIEWER_VIEW_ID).isNotEmpty()
    }

    private companion object {
        const val INSTAGRAM_PACKAGE = "com.instagram.android"

        // Instagram calls reels "clips". Not a public API: re-check with `adb shell uiautomator dump` after Instagram updates.
        const val REELS_VIEWER_VIEW_ID = "com.instagram.android:id/clips_viewer_view_pager"
    }
}
