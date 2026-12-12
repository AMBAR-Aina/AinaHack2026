package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.graphics.PixelFormat
import android.view.View
import android.view.WindowManager

class ScreenAlert(
    service: AccessibilityService,
) {
    private val windowManager = service.getSystemService(WindowManager::class.java)
    private val border = View(service).apply { setBackgroundResource(R.drawable.screen_alert_border) }
    private val layoutParams =
        WindowManager
            .LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                    WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                    WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
                    WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT,
            ).apply { layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES }
    private var isOnScreen = false

    fun render(state: LiveState) {
        val display = state.display
        setOnScreen(state.isCapturing && display is Display.Checked && display.verdict == Verdict.RED)
    }

    fun release() = setOnScreen(false)

    private fun setOnScreen(isVisible: Boolean) {
        if (isVisible != isOnScreen) {
            if (isVisible) {
                border.alpha = 0f
                windowManager.addView(border, layoutParams)
                border.animate().alpha(1f).setDuration(FADE_IN_MILLISECONDS)
            } else {
                windowManager.removeView(border)
            }
            isOnScreen = isVisible
        }
    }

    private companion object {
        const val FADE_IN_MILLISECONDS = 300L
    }
}
