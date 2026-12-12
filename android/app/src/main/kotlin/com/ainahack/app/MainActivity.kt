package com.ainahack.app

import android.Manifest
import android.accessibilityservice.AccessibilityServiceInfo
import android.animation.ArgbEvaluator
import android.animation.ObjectAnimator
import android.animation.PropertyValuesHolder
import android.animation.ValueAnimator
import android.app.Activity
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.WindowInsets
import android.view.accessibility.AccessibilityManager
import android.view.animation.AccelerateInterpolator
import android.view.animation.DecelerateInterpolator
import android.view.animation.OvershootInterpolator
import android.widget.ImageButton
import android.widget.TextView
import java.io.IOException

class MainActivity : Activity() {
    private enum class Tab(
        val buttonId: Int,
        val panelId: Int,
    ) {
        LIVE(R.id.tab_live, R.id.live_panel),
        STUDIO(R.id.tab_studio, R.id.studio_panel),
        HISTORY(R.id.tab_history, R.id.history_panel),
    }

    private lateinit var studio: StudioPanel
    private lateinit var history: HistoryPanel
    private lateinit var rings: List<Pair<View, ObjectAnimator>>
    private var isSigningIn = false
    private var isShowingCapture = false
    private lateinit var summary: SessionSummary
    private lateinit var toggleDisc: PressableDisc
    private val handler = Handler(Looper.getMainLooper())
    private val tickTimer =
        object : Runnable {
            override fun run() {
                val elapsedMillis = SystemClock.elapsedRealtime() - DisplayBridge.state.session.startedAtMillis
                findViewById<TextView>(R.id.live_timer).text = formatDuration(elapsedMillis)
                handler.postDelayed(this, TIMER_TICK_MILLISECONDS)
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        hideNavigationWhileTyping()
        setUpSignIn()
        studio =
            StudioPanel(
                this,
                findViewById(R.id.studio_panel),
                requestMicrophone = {
                    requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), STUDIO_PERMISSIONS_REQUEST_CODE)
                },
                showSessionState = ::showSessionState,
            )
        history = HistoryPanel(this, findViewById(R.id.history_panel), ::showSessionState)
        summary = SessionSummary(this, findViewById(R.id.session_summary))
        toggleDisc = PressableDisc(resources.displayMetrics.density, getColor(R.color.disc_shadow), getColor(R.color.white))
        toggleDisc.fillColor = getColor(R.color.paper)
        findViewById<View>(R.id.live_toggle).background = toggleDisc
        rings = listOf(ring(R.id.live_ring_first, 0), ring(R.id.live_ring_second, RING_DURATION_MILLISECONDS / 2))
        findViewById<View>(R.id.live_toggle).setOnClickListener { toggleLive() }
        findViewById<View>(R.id.live_auto).setOnClickListener { toggleAutoMode() }
        showLiveMode(LiveMode.load(this))
        for (tab in Tab.entries) findViewById<View>(tab.buttonId).setOnClickListener { showTab(tab) }
        showTab(if (intent.getBooleanExtra(EXTRA_SHOW_HISTORY, false)) Tab.HISTORY else Tab.LIVE)
        showSessionState()
    }

    override fun onResume() {
        super.onResume()
        DisplayBridge.showInApp = ::showLiveState
        showLiveState(DisplayBridge.state)
        showSessionState()
        if (DisplayBridge.isWaitingForOverlay && isOverlayEnabled()) {
            DisplayBridge.isWaitingForOverlay = false
            requestPermissions(livePermissions(), LIVE_PERMISSIONS_REQUEST_CODE)
        }
    }

    override fun onPause() {
        DisplayBridge.showInApp = {}
        handler.removeCallbacks(tickTimer)
        super.onPause()
    }

    override fun onDestroy() {
        studio.stopRecording()
        for ((_, animator) in rings) animator.cancel()
        super.onDestroy()
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<String>,
        grantResults: IntArray,
    ) {
        val isMicrophoneGranted = grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED
        when {
            requestCode == LIVE_PERMISSIONS_REQUEST_CODE && isMicrophoneGranted ->
                startActivityForResult(
                    getSystemService(MediaProjectionManager::class.java).createScreenCaptureIntent(),
                    SCREEN_CAPTURE_REQUEST_CODE,
                )
            requestCode == LIVE_PERMISSIONS_REQUEST_CODE ->
                DisplayBridge.publish(DisplayBridge.state.copy(errorMessage = getString(R.string.microphone_denied)))
            requestCode == STUDIO_PERMISSIONS_REQUEST_CODE && isMicrophoneGranted -> studio.startRecording()
            requestCode == STUDIO_PERMISSIONS_REQUEST_CODE -> studio.showMicrophoneDenied()
        }
    }

    override fun onActivityResult(
        requestCode: Int,
        resultCode: Int,
        data: Intent?,
    ) {
        if (requestCode == SCREEN_CAPTURE_REQUEST_CODE && resultCode == RESULT_OK && data != null) {
            startForegroundService(LiveCaptureService.startIntent(this, resultCode, data))
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        finishGoogleRedirect(intent)
        if (intent.getBooleanExtra(EXTRA_SHOW_HISTORY, false) && SessionStore.load(this) != null) showTab(Tab.HISTORY)
    }

    private fun setUpSignIn() {
        findViewById<View>(R.id.sign_in_button).setOnClickListener {
            startActivity(Intent(Intent.ACTION_VIEW, Api.googleSignInUri(SessionStore.newGoogleCodeVerifier(this))))
        }
        renderSignInButton()
        finishGoogleRedirect(intent)
    }

    private fun renderSignInButton() {
        findViewById<View>(R.id.sign_in_button).showEnabled(!isSigningIn, isBusy = isSigningIn)
        findViewById<View>(R.id.sign_in_logo).visibility = visibleIf(!isSigningIn)
        findViewById<View>(R.id.sign_in_progress).visibility = visibleIf(isSigningIn)
    }

    private fun finishGoogleRedirect(intent: Intent) {
        val redirect = intent.data
        val codeVerifier = if (redirect != null) SessionStore.takeGoogleCodeVerifier(this) else null
        if (redirect != null && codeVerifier != null) {
            when (val result = Api.parseGoogleRedirect(redirect)) {
                is GoogleRedirect.Approved -> signIn(result.authCode, codeVerifier)
                GoogleRedirect.Rejected -> findViewById<TextView>(R.id.sign_in_message).showMessage(getString(R.string.sign_in_failed))
            }
        }
    }

    private fun signIn(
        authCode: String,
        codeVerifier: String,
    ) {
        val message = findViewById<TextView>(R.id.sign_in_message)
        isSigningIn = true
        message.showMessage("")
        renderSignInButton()
        Thread {
            try {
                val session = Api.exchangeGoogleCode(authCode, codeVerifier)
                runOnUiThread {
                    SessionStore.save(this, session)
                    showSessionState()
                    finishSignIn()
                }
            } catch (error: IOException) {
                Log.w(TAG, "Google sign-in exchange failed", error)
                runOnUiThread {
                    message.showMessage(getString(R.string.sign_in_failed))
                    finishSignIn()
                }
            }
        }.start()
    }

    private fun finishSignIn() {
        isSigningIn = false
        renderSignInButton()
    }

    private fun showSessionState() {
        val isSignedIn = SessionStore.load(this) != null
        findViewById<View>(R.id.sign_in).visibility = visibleIf(!isSignedIn)
        findViewById<View>(R.id.signed_in).visibility = visibleIf(isSignedIn)
        if (!isSignedIn && DisplayBridge.state.isCapturing) stopService(Intent(this, LiveCaptureService::class.java))
        showLiveWave()
    }

    private fun showLiveWave() {
        findViewById<View>(R.id.live_wave).visibility =
            visibleIf(
                findViewById<View>(R.id.signed_in).visibility == View.VISIBLE &&
                    findViewById<View>(R.id.live_panel).visibility == View.VISIBLE,
            )
    }

    private fun showTab(selected: Tab) {
        for (tab in Tab.entries) {
            findViewById<View>(tab.panelId).visibility = visibleIf(tab == selected)
            val button = findViewById<ImageButton>(tab.buttonId)
            val tintId =
                when {
                    tab == Tab.LIVE -> R.color.white
                    tab == selected -> R.color.ampolla
                    else -> R.color.tab_inactive
                }
            button.imageTintList = ColorStateList.valueOf(getColor(tintId))
            button.isSelected = tab == selected
        }
        showLiveWave()
        if (selected == Tab.HISTORY) history.load()
    }

    @Deprecated("Studio closes an open script before the app goes back")
    override fun onBackPressed() {
        if (findViewById<View>(R.id.studio_panel).isShown && studio.isEditing) studio.closeScript() else super.onBackPressed()
    }

    private fun hideNavigationWhileTyping() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val navigation = findViewById<View>(R.id.navigation)
            window.decorView.setOnApplyWindowInsetsListener { decor, insets ->
                navigation.visibility = visibleIf(!insets.isVisible(WindowInsets.Type.ime()))
                decor.onApplyWindowInsets(insets)
            }
        }
    }

    private fun toggleLive() {
        when {
            DisplayBridge.state.isCapturing -> stopService(Intent(this, LiveCaptureService::class.java))
            !isOverlayEnabled() -> showOverlaySetup()
            else -> requestPermissions(livePermissions(), LIVE_PERMISSIONS_REQUEST_CODE)
        }
    }

    private fun toggleAutoMode() {
        val mode = if (LiveMode.load(this) == LiveMode.AUTO) LiveMode.TAP else LiveMode.AUTO
        LiveMode.save(this, mode)
        showLiveMode(mode)
        DisplayBridge.changeMode(mode)
    }

    private fun showLiveMode(mode: LiveMode) {
        val button = findViewById<ImageButton>(R.id.live_auto)
        val isAuto = mode == LiveMode.AUTO
        button.isSelected = isAuto
        button.setBackgroundResource(if (isAuto) R.drawable.oval else R.drawable.oval_outline)
        button.backgroundTintList = if (isAuto) ColorStateList.valueOf(getColor(R.color.ampolla)) else null
        button.imageTintList = ColorStateList.valueOf(getColor(if (isAuto) R.color.white else R.color.grey))
    }

    private fun showOverlaySetup() {
        val dialog = showDialog(this, View.inflate(this, R.layout.overlay_setup_dialog, null))
        dialog.findViewById<View>(R.id.overlay_setup_open).setOnClickListener {
            dialog.dismiss()
            DisplayBridge.isWaitingForOverlay = true
            startActivity(overlaySettingsIntent())
        }
        dialog.findViewById<View>(R.id.overlay_setup_later).setOnClickListener { dialog.dismiss() }
    }

    private fun overlaySettingsIntent(): Intent {
        val service = ComponentName(this, VerdictOverlayService::class.java).flattenToString()
        return Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
            .putExtra(SETTINGS_HIGHLIGHT_KEY, service)
            .putExtra(SETTINGS_HIGHLIGHT_ARGUMENTS, Bundle().apply { putString(SETTINGS_HIGHLIGHT_KEY, service) })
    }

    private fun isOverlayEnabled(): Boolean =
        getSystemService(AccessibilityManager::class.java)
            .getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK)
            .any { it.resolveInfo.serviceInfo.packageName == packageName }

    private fun livePermissions(): Array<String> =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            arrayOf(Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS)
        } else {
            arrayOf(Manifest.permission.RECORD_AUDIO)
        }

    private fun ring(
        viewId: Int,
        delayMilliseconds: Long,
    ): Pair<View, ObjectAnimator> {
        val view = findViewById<View>(viewId)
        return view to
            ObjectAnimator
                .ofPropertyValuesHolder(
                    view,
                    PropertyValuesHolder.ofFloat(View.SCALE_X, 1f, RING_SCALE),
                    PropertyValuesHolder.ofFloat(View.SCALE_Y, 1f, RING_SCALE),
                    PropertyValuesHolder.ofFloat(View.ALPHA, RING_ALPHA, 0f),
                ).apply {
                    duration = RING_DURATION_MILLISECONDS
                    startDelay = delayMilliseconds
                    repeatCount = ValueAnimator.INFINITE
                }
    }

    private fun showLiveState(state: LiveState) {
        if (state.isCapturing != isShowingCapture) {
            isShowingCapture = state.isCapturing
            animateToggle(state.isCapturing)
            if (!state.isCapturing) summary.show(state.session)
        }
        findViewById<View>(R.id.live_timer).visibility = visibleIf(state.isCapturing)
        handler.removeCallbacks(tickTimer)
        if (state.isCapturing) tickTimer.run()
        findViewById<TextView>(R.id.live_message).showMessage(state.errorMessage)
    }

    private fun animateToggle(isCapturing: Boolean) {
        val toggle = findViewById<ImageButton>(R.id.live_toggle)
        toggle.contentDescription = getString(if (isCapturing) R.string.live_stop else R.string.live_start)
        toggle.performHapticFeedback(HapticFeedbackConstants.CONTEXT_CLICK)
        val idleColor = getColor(R.color.paper)
        val liveColor = getColor(R.color.ampolla)
        ValueAnimator
            .ofFloat(toggleDisc.depth, if (isCapturing) 1f else 0f)
            .apply {
                duration = TOGGLE_COLOR_MILLISECONDS
                addUpdateListener {
                    val depth = it.animatedValue as Float
                    toggleDisc.depth = depth
                    toggleDisc.fillColor = ArgbEvaluator().evaluate(depth, idleColor, liveColor) as Int
                }
            }.start()
        toggle
            .animate()
            .scaleX(TOGGLE_PRESS_SCALE)
            .scaleY(TOGGLE_PRESS_SCALE)
            .setDuration(TOGGLE_PRESS_MILLISECONDS)
            .setInterpolator(AccelerateInterpolator())
            .withEndAction {
                toggle.setImageResource(if (isCapturing) R.drawable.falc_symbol_on_dark else R.drawable.falc_symbol)
                toggle.rotation = if (isCapturing) TOGGLE_SWING_DEGREES else 0f
                toggle
                    .animate()
                    .scaleX(1f)
                    .scaleY(1f)
                    .rotation(0f)
                    .setDuration(TOGGLE_RELEASE_MILLISECONDS)
                    .setInterpolator(OvershootInterpolator(TOGGLE_OVERSHOOT))
            }
        val backdropAlpha = if (isCapturing) 1f else BACKDROP_REST_ALPHA
        findViewById<View>(R.id.live_corner).animate().alpha(backdropAlpha).setDuration(BACKDROP_MILLISECONDS)
        findViewById<View>(R.id.live_wave)
            .animate()
            .alpha(backdropAlpha)
            .translationY(if (isCapturing) 0f else WAVE_REST_DROP_DP * resources.displayMetrics.density)
            .setDuration(BACKDROP_MILLISECONDS)
            .setInterpolator(DecelerateInterpolator())
        for ((view, animator) in rings) {
            if (isCapturing) {
                view.animate().cancel()
                animator.start()
            } else {
                animator.cancel()
                view
                    .animate()
                    .alpha(0f)
                    .scaleX(RING_SCALE)
                    .scaleY(RING_SCALE)
                    .setDuration(TOGGLE_RELEASE_MILLISECONDS)
            }
        }
    }

    companion object {
        private const val TAG = "MainActivity"
        private const val LIVE_PERMISSIONS_REQUEST_CODE = 1
        private const val SCREEN_CAPTURE_REQUEST_CODE = 2
        private const val STUDIO_PERMISSIONS_REQUEST_CODE = 3
        private const val RING_DURATION_MILLISECONDS = 2_400L
        private const val RING_SCALE = 1.7f
        private const val RING_ALPHA = 0.45f
        private const val TIMER_TICK_MILLISECONDS = 1_000L
        private const val BACKDROP_REST_ALPHA = 0.35f
        private const val BACKDROP_MILLISECONDS = 700L
        private const val WAVE_REST_DROP_DP = 20
        private const val TOGGLE_COLOR_MILLISECONDS = 320L
        private const val TOGGLE_PRESS_MILLISECONDS = 120L
        private const val TOGGLE_RELEASE_MILLISECONDS = 420L
        private const val TOGGLE_PRESS_SCALE = 0.88f
        private const val TOGGLE_SWING_DEGREES = -28f
        private const val TOGGLE_OVERSHOOT = 2.5f
        private const val SETTINGS_HIGHLIGHT_KEY = ":settings:fragment_args_key"
        private const val SETTINGS_HIGHLIGHT_ARGUMENTS = ":settings:show_fragment_args"
        private const val EXTRA_SHOW_HISTORY = "show_history"

        fun historyIntent(context: Context): Intent =
            Intent(context, MainActivity::class.java)
                .putExtra(EXTRA_SHOW_HISTORY, true)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP)
    }
}
