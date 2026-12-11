package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.util.Log
import android.view.Gravity
import android.view.LayoutInflater
import android.view.WindowManager
import android.widget.TextView

// Kit / Verdict Banner from DESIGN.md: a verdict title in the verdict colour, then the reason.
// Pre: called on the main thread.
class ReelPopup(
    service: AccessibilityService,
) {
    private val context = service
    private val windowManager = service.getSystemService(WindowManager::class.java)
    private val view = LayoutInflater.from(service).inflate(R.layout.reel_popup, null) as TextView
    private val background = view.background.mutate() as GradientDrawable
    private val layoutParams =
        WindowManager
            .LayoutParams(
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
                Display.Listening -> showText(context.getString(R.string.popup_listening), context.getColor(R.color.grey))
                is Display.Checked -> showVerdict(display)
            }
        }
        if (display != Display.Hidden) {
            mainThread.postDelayed(hideAfterSilence, SILENCE_TIMEOUT_MILLISECONDS)
        }
    }

    private fun showVerdict(display: Display.Checked) {
        val (titleId, colorId) =
            when (display.verdict) {
                Verdict.GREEN -> R.string.popup_verdict_green to R.color.verdict_green_video
                Verdict.AMBER -> R.string.popup_verdict_amber to R.color.verdict_amber_video
                Verdict.RED -> R.string.popup_verdict_red to R.color.verdict_red_video
            }
        val color = context.getColor(colorId)
        val text = SpannableStringBuilder(context.getString(titleId))
        text.setSpan(ForegroundColorSpan(color), 0, text.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        text.setSpan(StyleSpan(Typeface.BOLD), 0, text.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        text.append("\n").append(display.reason)
        showText(text, color)
    }

    private fun showText(
        text: CharSequence,
        borderColor: Int,
    ) {
        view.text = text
        background.setStroke((BORDER_WIDTH_DP * context.resources.displayMetrics.density).toInt(), borderColor)
        setOnScreen(true)
    }

    private fun setOnScreen(isVisible: Boolean) {
        if (isVisible != isOnScreen) {
            if (isVisible) windowManager.addView(view, layoutParams) else windowManager.removeView(view)
            isOnScreen = isVisible
        }
    }

    private companion object {
        const val TAG = "ReelPopup"
        const val TOP_OFFSET_DP = 96
        const val SILENCE_TIMEOUT_MILLISECONDS = 5_000L
        const val BORDER_WIDTH_DP = 2
    }
}
