package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.util.Log
import android.view.Gravity
import android.view.LayoutInflater
import android.view.WindowManager
import android.widget.TextView

// TYPE_ACCESSIBILITY_OVERLAY needs the accessibility service's window token, hence no extra permission.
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
    private var isOnScreen = false

    fun setVisible(isVisible: Boolean) {
        if (isVisible != isOnScreen) {
            if (isVisible) {
                showText(view.context.getString(R.string.reel_popup_text), NEUTRAL_COLOR)
                windowManager.addView(view, layoutParams)
            } else {
                windowManager.removeView(view)
            }
            isOnScreen = isVisible
            Log.d(TAG, "Reel popup visible: $isVisible")
        }
    }

    fun show(outcome: FactCheckOutcome) {
        when (outcome) {
            is FactCheckOutcome.Checked -> showFactCheck(outcome.factCheck)
            is FactCheckOutcome.Failed -> showText(view.context.getString(R.string.fact_check_failed), NEUTRAL_COLOR)
        }
    }

    private fun showFactCheck(factCheck: FactCheck) {
        if (factCheck.claims.isEmpty()) {
            showText(view.context.getString(R.string.fact_check_no_claims), NEUTRAL_COLOR)
        } else {
            val mostSevereClaim = factCheck.claims.maxBy { it.verdict.ordinal }
            showText("${mostSevereClaim.text}\n${mostSevereClaim.reason}", verdictColor(mostSevereClaim.verdict))
        }
    }

    private fun showText(text: String, color: Int) {
        view.text = text
        background.setColor(color)
    }

    private fun verdictColor(verdict: Verdict): Int = when (verdict) {
        Verdict.GREEN -> GREEN_COLOR
        Verdict.AMBER -> AMBER_COLOR
        Verdict.RED -> RED_COLOR
    }

    private companion object {
        const val TAG = "ReelPopup"
        const val TOP_OFFSET_DP = 96
        const val NEUTRAL_COLOR = 0xCC000000.toInt()
        const val GREEN_COLOR = 0xEE1B873F.toInt()
        const val AMBER_COLOR = 0xEEB26A00.toInt()
        const val RED_COLOR = 0xEEC62828.toInt()
    }
}
