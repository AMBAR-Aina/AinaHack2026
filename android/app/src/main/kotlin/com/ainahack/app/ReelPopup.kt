package com.ainahack.app

import android.accessibilityservice.AccessibilityService
import android.animation.ObjectAnimator
import android.animation.PropertyValuesHolder
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.LayoutInflater
import android.view.View
import android.view.WindowManager
import android.view.animation.OvershootInterpolator
import android.widget.ImageView
import android.widget.TextView

class ReelPopup(
    private val service: AccessibilityService,
) {
    private val windowManager = service.getSystemService(WindowManager::class.java)
    private val density = service.resources.displayMetrics.density
    private val view = LayoutInflater.from(service).inflate(R.layout.reel_popup, null)
    private val tag = view.findViewById<View>(R.id.popup_tag)
    private val idleLight = view.findViewById<View>(R.id.tag_idle)
    private val listeningRing = view.findViewById<View>(R.id.tag_listening)
    private val verdictLights =
        mapOf(
            Verdict.RED to view.findViewById<ImageView>(R.id.tag_light_red),
            Verdict.AMBER to view.findViewById<ImageView>(R.id.tag_light_amber),
            Verdict.GREEN to view.findViewById<ImageView>(R.id.tag_light_green),
        )
    private val verdictLabel = view.findViewById<TextView>(R.id.tag_verdict)
    private val card = view.findViewById<View>(R.id.popup_card)
    private val title = view.findViewById<TextView>(R.id.card_title)
    private val claim = view.findViewById<TextView>(R.id.card_claim)
    private val reason = view.findViewById<TextView>(R.id.card_reason)
    private val sourceRow = view.findViewById<View>(R.id.card_source)
    private val sourceQuote = view.findViewById<TextView>(R.id.card_source_quote)
    private val sourceTitle = view.findViewById<TextView>(R.id.card_source_title)
    private val sourceHost = view.findViewById<TextView>(R.id.card_source_host)
    private val handler = Handler(Looper.getMainLooper())
    private val hideStatus =
        Runnable {
            isStatusShown = false
            showTag()
            if (isOnScreen) windowManager.updateViewLayout(view, layoutParams)
        }
    private val layoutParams =
        WindowManager
            .LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                PixelFormat.TRANSLUCENT,
            ).apply {
                gravity = Gravity.TOP or Gravity.START
                x = ((SIDE_OFFSET_DP - SHAKE_ROOM_DP) * density).toInt()
                y = (TOP_OFFSET_DP * density).toInt()
            }
    private var isOnScreen = false
    private var shownDisplay: Display = Display.Hidden
    private var latestDisplay: Display = Display.Hidden
    private var dismissedDisplay: Display.Checked? = null
    private var isStatusShown = false

    init {
        val shakeRoomPixels = (SHAKE_ROOM_DP * density).toInt()
        view.setPadding(shakeRoomPixels, 0, shakeRoomPixels, 0)
        tag.setOnClickListener { tagTapped() }
        view.findViewById<View>(R.id.card_close).setOnClickListener { dismiss() }
        view.findViewById<View>(R.id.card_open).setOnClickListener { openApp() }
        view.findViewById<View>(R.id.card_share).setOnClickListener { share() }
        showTag()
    }

    fun render(state: LiveState) {
        latestDisplay = state.display
        val display = state.display
        val isCardOpen = card.visibility == View.VISIBLE
        if (display != shownDisplay && display != dismissedDisplay && (display is Display.Checked || !isCardOpen)) {
            showDisplay(display)
        }
        setOnScreen(state.isCapturing)
    }

    fun release() {
        handler.removeCallbacks(hideStatus)
        setOnScreen(false)
    }

    private fun showDisplay(display: Display) {
        dismissedDisplay = null
        shownDisplay = display
        if (display is Display.Checked) {
            showVerdictCard(display)
        } else {
            showCard(false)
        }
    }

    private fun closeCard() {
        showCard(false)
        if (latestDisplay != shownDisplay && latestDisplay !is Display.Checked) showDisplay(latestDisplay)
    }

    private fun dismiss() {
        dismissedDisplay = shownDisplay as? Display.Checked
        shownDisplay = if (latestDisplay is Display.Checked) Display.Listening else latestDisplay
        showCard(false)
    }

    private fun tagTapped() {
        tag.performHapticFeedback(HapticFeedbackConstants.CONTEXT_CLICK)
        tag.scaleX = PRESSED_SCALE
        tag.scaleY = PRESSED_SCALE
        tag
            .animate()
            .scaleX(1f)
            .scaleY(1f)
            .setDuration(BOUNCE_MILLISECONDS)
            .setInterpolator(OvershootInterpolator())
        if (card.visibility == View.VISIBLE) {
            closeCard()
        } else if (shownDisplay is Display.Checked) {
            showCard(true)
        } else {
            handler.removeCallbacks(hideStatus)
            isStatusShown = !isStatusShown
            showCard(false)
            if (isStatusShown) handler.postDelayed(hideStatus, STATUS_VISIBLE_MILLISECONDS)
        }
    }

    private fun showVerdictCard(display: Display.Checked) {
        val color = service.getColor(display.verdict.videoColorId)
        verdictLabel.setText(display.verdict.labelId)
        verdictLabel.setTextColor(color)
        title.setText(display.verdict.titleId)
        title.setTextColor(service.getColor(display.verdict.lightColorId))
        claim.text = display.claim
        reason.text = display.reason
        val source = display.sources.firstOrNull { it.quote.isNotEmpty() } ?: display.sources.firstOrNull()
        sourceRow.visibility = visibleIf(source != null)
        if (source != null) {
            sourceQuote.text = service.getString(R.string.source_quote, source.quote)
            sourceQuote.visibility = visibleIf(source.quote.isNotEmpty())
            sourceTitle.text = source.title
            sourceHost.text = source.host
            sourceRow.setOnClickListener { open(Intent(Intent.ACTION_VIEW, source.link)) }
        }
        val isInterrupting = display.verdict != Verdict.GREEN
        showCard(isInterrupting)
        if (isInterrupting) {
            card.alpha = 0f
            card.translationY = -CARD_DROP_DP * density
            card
                .animate()
                .alpha(1f)
                .translationY(0f)
                .setDuration(CARD_IN_MILLISECONDS)
                .setInterpolator(OvershootInterpolator())
        }
        if (display.verdict == Verdict.RED) soundAlarm()
    }

    private fun soundAlarm() {
        tag.performHapticFeedback(
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) HapticFeedbackConstants.REJECT else HapticFeedbackConstants.LONG_PRESS,
        )
        ObjectAnimator
            .ofPropertyValuesHolder(
                verdictLights.getValue(Verdict.RED),
                PropertyValuesHolder.ofFloat(View.SCALE_X, 1f, ALARM_SCALE, 1f),
                PropertyValuesHolder.ofFloat(View.SCALE_Y, 1f, ALARM_SCALE, 1f),
            ).apply {
                duration = ALARM_PULSE_MILLISECONDS
                repeatCount = ALARM_REPEATS
            }.start()
        val shakePixels = SHAKE_DP * density
        ObjectAnimator
            .ofFloat(
                card,
                View.TRANSLATION_X,
                0f,
                shakePixels,
                -shakePixels,
                shakePixels * 0.6f,
                -shakePixels * 0.6f,
                shakePixels * 0.3f,
                0f,
            ).apply {
                duration = SHAKE_MILLISECONDS
                startDelay = CARD_IN_MILLISECONDS
            }.start()
    }

    private fun showCard(isOpen: Boolean) {
        card.visibility = visibleIf(isOpen)
        showTag()
        layoutParams.width =
            if (isOpen) {
                service.resources.displayMetrics.widthPixels - 2 * layoutParams.x
            } else {
                WindowManager.LayoutParams.WRAP_CONTENT
            }
        if (isOnScreen) windowManager.updateViewLayout(view, layoutParams)
    }

    private fun showTag() {
        val display = shownDisplay
        val isOpen = card.visibility == View.VISIBLE
        idleLight.visibility = visibleIf(display == Display.Hidden)
        listeningRing.visibility = visibleIf(display == Display.Listening)
        if (display !is Display.Checked) {
            verdictLabel.setText(if (display == Display.Listening) R.string.indicator_listening else R.string.indicator_idle)
            verdictLabel.setTextColor(service.getColor(R.color.white))
        }
        verdictLabel.visibility = visibleIf(if (display is Display.Checked) isOpen else isStatusShown)
        for ((verdict, light) in verdictLights) {
            val isLit = display is Display.Checked && display.verdict == verdict
            light.visibility = visibleIf(isLit || (display is Display.Checked && isOpen))
            light.imageTintList =
                ColorStateList.valueOf(service.getColor(if (isLit) verdict.videoColorId else R.color.pixel_off))
        }
    }

    private fun openApp() = open(Intent(service, MainActivity::class.java))

    private fun share() {
        val display = shownDisplay
        if (display is Display.Checked) {
            val text =
                listOfNotNull(
                    "${service.getString(display.verdict.titleId)} · ${service.getString(display.verdict.labelId)}",
                    display.claim,
                    display.reason,
                    display.sources.firstOrNull()?.url,
                ).joinToString("\n\n")
            val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
            open(Intent.createChooser(send, null))
        }
    }

    private fun open(intent: Intent) {
        closeCard()
        service.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    private fun setOnScreen(isVisible: Boolean) {
        if (isVisible != isOnScreen) {
            if (isVisible) windowManager.addView(view, layoutParams) else windowManager.removeView(view)
            isOnScreen = isVisible
        }
    }

    private companion object {
        const val SIDE_OFFSET_DP = 12
        const val SHAKE_ROOM_DP = 8
        const val SHAKE_DP = 7f
        const val SHAKE_MILLISECONDS = 420L
        const val TOP_OFFSET_DP = 98
        const val STATUS_VISIBLE_MILLISECONDS = 2_000L
        const val BOUNCE_MILLISECONDS = 320L
        const val PRESSED_SCALE = 0.9f
        const val CARD_DROP_DP = 16
        const val CARD_IN_MILLISECONDS = 380L
        const val ALARM_SCALE = 1.6f
        const val ALARM_PULSE_MILLISECONDS = 260L
        const val ALARM_REPEATS = 2
    }
}
