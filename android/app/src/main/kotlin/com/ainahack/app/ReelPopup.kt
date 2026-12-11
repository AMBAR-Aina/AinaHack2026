package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.graphics.PixelFormat
import android.util.Log
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.WindowManager

// TYPE_ACCESSIBILITY_OVERLAY needs the accessibility service's window token, hence no extra permission.
class ReelPopup(service: AccessibilityService) {
    private val windowManager = service.getSystemService(WindowManager::class.java)
    private val view: View = LayoutInflater.from(service).inflate(R.layout.reel_popup, null)
    private val layoutParams = WindowManager.LayoutParams(
        WindowManager.LayoutParams.WRAP_CONTENT,
        WindowManager.LayoutParams.WRAP_CONTENT,
        WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
        PixelFormat.TRANSLUCENT,
    ).apply {
        gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
        y = (TOP_OFFSET_DP * service.resources.displayMetrics.density).toInt()
    }
    private var isOnScreen = false

    fun setVisible(isVisible: Boolean) {
        if (isVisible != isOnScreen) {
            if (isVisible) windowManager.addView(view, layoutParams) else windowManager.removeView(view)
            isOnScreen = isVisible
            Log.d(TAG, "Reel popup visible: $isVisible")
        }
    }

    private companion object {
        const val TAG = "ReelPopup"
        const val TOP_OFFSET_DP = 96
    }
}
