package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.view.Gravity
import android.view.LayoutInflater
import android.view.WindowManager
import android.widget.TextView

// Pre: called on the main thread.
class ReelPopup(service: AccessibilityService) {
    private val windowManager = service.getSystemService(WindowManager::class.java)
    private val view = LayoutInflater.from(service).inflate(R.layout.reel_popup, null) as TextView
    private val background = view.background.mutate() as GradientDrawable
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
    private val mainThread = Handler(Looper.getMainLooper())
    private val hideAfterSilence = Runnable { render(Display.Hidden) }
    private var isOnScreen = false
    private var shownDisplay: Display = Display.Hidden

    // The protocol says to show `hidden` when no display message arrives for 5 s.
    fun render(display: Display) {
        mainThread.removeCallbacks(hideAfterSilence)
        if (display != shownDisplay) {
            Log.d(TAG, "Display: $display")
            shownDisplay = display
            when (display) {
                Display.Hidden -> setOnScreen(false)
                Display.Listening -> showText(view.context.getString(R.string.popup_listening), NEUTRAL_COLOR)
                is Display.Checked -> showText("${display.claim}\n${display.reason}", verdictColor(display.verdict))
            }
        }
        if (display != Display.Hidden) {
            mainThread.postDelayed(hideAfterSilence, SILENCE_TIMEOUT_MILLISECONDS)
        }
    }

    private fun showText(text: String, color: Int) {
        view.text = text
        background.setColor(color)
        setOnScreen(true)
    }

    private fun setOnScreen(isVisible: Boolean) {
        if (isVisible != isOnScreen) {
            if (isVisible) windowManager.addView(view, layoutParams) else windowManager.removeView(view)
            isOnScreen = isVisible
        }
    }

    private fun verdictColor(verdict: Verdict): Int = when (verdict) {
        Verdict.GREEN -> GREEN_COLOR
        Verdict.AMBER -> AMBER_COLOR
        Verdict.RED -> RED_COLOR
    }

    private companion object {
        const val TAG = "ReelPopup"
        const val TOP_OFFSET_DP = 96
        const val SILENCE_TIMEOUT_MILLISECONDS = 5_000L
        const val NEUTRAL_COLOR = 0xCC000000.toInt()
        const val GREEN_COLOR = 0xEE1B873F.toInt()
        const val AMBER_COLOR = 0xEEB26A00.toInt()
        const val RED_COLOR = 0xEEC62828.toInt()
    }
}
