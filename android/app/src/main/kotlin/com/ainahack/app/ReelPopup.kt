package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.WindowManager
import android.widget.ImageView
import android.widget.TextView

class ReelPopup(
    private val service: AccessibilityService,
) {
    private val windowManager = service.getSystemService(WindowManager::class.java)
    private val density = service.resources.displayMetrics.density
    private val view = LayoutInflater.from(service).inflate(R.layout.reel_popup, null)
    private val light = view.findViewById<View>(R.id.popup_light)
    private val card = view.findViewById<View>(R.id.popup_card)
    private val cardBackground =
        GradientDrawable().apply {
            setColor(service.getColor(R.color.overlay_card))
            cornerRadius = CARD_CORNER_DP * density
        }
    private val badge = view.findViewById<ImageView>(R.id.popup_badge)
    private val fact = view.findViewById<TextView>(R.id.popup_fact)
    private val source = view.findViewById<TextView>(R.id.popup_source)
    private val handler = Handler(Looper.getMainLooper())
    private val collapseCard = Runnable { showCard(false) }
    private val layoutParams =
        WindowManager
            .LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
                PixelFormat.TRANSLUCENT,
            ).apply {
                gravity = Gravity.TOP or Gravity.START
                x = (SIDE_OFFSET_DP * density).toInt()
                y = (TOP_OFFSET_DP * density).toInt()
            }
    private var isOnScreen = false
    private var shownDisplay: Display = Display.Hidden

    init {
        card.background = cardBackground
        light.setOnClickListener { if (shownDisplay is Display.Checked) showCard(true) }
        card.setOnClickListener { showCard(false) }
        light.showIndicator(shownDisplay)
    }

    fun render(state: LiveState) {
        if (state.display != shownDisplay) {
            shownDisplay = state.display
            light.showIndicator(state.display)
            layoutParams.flags =
                if (state.display is Display.Checked) {
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                } else {
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                }
            val display = state.display
            if (display is Display.Checked) {
                showVerdictCard(display)
            } else {
                showCard(false)
            }
        }
        setOnScreen(state.isCapturing)
    }

    fun release() {
        handler.removeCallbacks(collapseCard)
        setOnScreen(false)
    }

    private fun showVerdictCard(display: Display.Checked) {
        val color = service.getColor(display.verdict.videoColorId)
        cardBackground.setStroke((CARD_RING_DP * density).toInt(), color)
        badge.showVerdict(display.verdict, display.verdict.videoColorId)
        fact.text = display.reason
        source.showSource(display.sources)
        val isInterrupting = display.verdict != Verdict.GREEN
        showCard(isInterrupting)
        if (isInterrupting) handler.postDelayed(collapseCard, CARD_VISIBLE_MILLISECONDS)
    }

    private fun showCard(isOpen: Boolean) {
        handler.removeCallbacks(collapseCard)
        card.visibility = visibleIf(isOpen)
        light.visibility = visibleIf(!isOpen)
        layoutParams.width =
            if (isOpen) {
                service.resources.displayMetrics.widthPixels - 2 * layoutParams.x
            } else {
                WindowManager.LayoutParams.WRAP_CONTENT
            }
        if (isOnScreen) windowManager.updateViewLayout(view, layoutParams)
    }

    private fun setOnScreen(isVisible: Boolean) {
        if (isVisible != isOnScreen) {
            if (isVisible) windowManager.addView(view, layoutParams) else windowManager.removeView(view)
            isOnScreen = isVisible
        }
    }

    private companion object {
        const val SIDE_OFFSET_DP = 12
        const val TOP_OFFSET_DP = 98
        const val CARD_RING_DP = 2
        const val CARD_VISIBLE_MILLISECONDS = 3_500L
        const val CARD_CORNER_DP = 28
    }
}
