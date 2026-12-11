package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.content.res.ColorStateList
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.WindowManager
import android.widget.ImageView
import android.widget.TextView

class ReelPopup(
    service: AccessibilityService,
) {
    private val context = service
    private val windowManager = service.getSystemService(WindowManager::class.java)
    private val view = LayoutInflater.from(service).inflate(R.layout.reel_popup, null)
    private val tag = view.findViewById<View>(R.id.falc_tag)
    private val pixelLight = view.findViewById<ImageView>(R.id.pixel_light)
    private val banner = view.findViewById<View>(R.id.verdict_banner)
    private val bannerBackground = banner.background.mutate() as GradientDrawable
    private val title = view.findViewById<TextView>(R.id.verdict_title)
    private val reason = view.findViewById<TextView>(R.id.verdict_reason)
    private val lights =
        mapOf(
            Verdict.RED to view.findViewById<View>(R.id.light_red),
            Verdict.AMBER to view.findViewById<View>(R.id.light_amber),
            Verdict.GREEN to view.findViewById<View>(R.id.light_green),
        )
    private val layoutParams =
        WindowManager
            .LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
                PixelFormat.TRANSLUCENT,
            ).apply {
                val density = service.resources.displayMetrics.density
                gravity = Gravity.TOP or Gravity.START
                x = (SIDE_OFFSET_DP * density).toInt()
                y = (TOP_OFFSET_DP * density).toInt()
            }
    private val mainThread = Handler(Looper.getMainLooper())
    private val hideAfterSilence = Runnable { render(Display.Hidden) }
    private var isOnScreen = false
    private var shownDisplay: Display = Display.Hidden

    fun render(display: Display) {
        mainThread.removeCallbacks(hideAfterSilence)
        if (display != shownDisplay) {
            Log.d(TAG, "Display: $display")
            shownDisplay = display
            when (display) {
                Display.Hidden -> setOnScreen(false)
                Display.Listening -> showListening()
                is Display.Checked -> showVerdict(display)
            }
        }
        if (display != Display.Hidden) {
            mainThread.postDelayed(hideAfterSilence, SILENCE_TIMEOUT_MILLISECONDS)
        }
    }

    private fun showListening() {
        pixelLight.imageTintList = ColorStateList.valueOf(context.getColor(R.color.white))
        tag.contentDescription = context.getString(R.string.popup_listening)
        banner.visibility = View.GONE
        setOnScreen(true)
    }

    private fun showVerdict(display: Display.Checked) {
        val (titleId, colorId) =
            when (display.verdict) {
                Verdict.GREEN -> R.string.popup_verdict_green to R.color.verdict_green_video
                Verdict.AMBER -> R.string.popup_verdict_amber to R.color.verdict_amber_video
                Verdict.RED -> R.string.popup_verdict_red to R.color.verdict_red_video
            }
        val color = context.getColor(colorId)
        pixelLight.imageTintList = ColorStateList.valueOf(color)
        tag.contentDescription = context.getString(titleId)
        bannerBackground.setStroke((BORDER_WIDTH_DP * context.resources.displayMetrics.density).toInt(), color)
        for ((verdict, light) in lights) {
            val lightColor = if (verdict == display.verdict) color else context.getColor(R.color.traffic_light_off)
            light.backgroundTintList = ColorStateList.valueOf(lightColor)
        }
        title.text = context.getString(titleId)
        title.setTextColor(color)
        reason.text = display.reason
        banner.visibility = View.VISIBLE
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
        const val SIDE_OFFSET_DP = 16
        const val TOP_OFFSET_DP = 96
        const val SILENCE_TIMEOUT_MILLISECONDS = 5_000L
        const val BORDER_WIDTH_DP = 2
    }
}
