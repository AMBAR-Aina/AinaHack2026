package com.ainahack.app

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.media.projection.MediaProjectionManager
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.TextView

class MainActivity : Activity() {
    private lateinit var studio: StudioPanel

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        findViewById<Button>(R.id.sign_in).setOnClickListener { signIn() }
        findViewById<Button>(R.id.sign_out).setOnClickListener {
            SessionStore.clear(this)
            showSessionState()
        }
        findViewById<Button>(R.id.open_accessibility_settings).setOnClickListener {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        findViewById<Button>(R.id.start_live_capture).setOnClickListener {
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), LIVE_RECORD_AUDIO_REQUEST_CODE)
        }
        studio =
            StudioPanel(this, findViewById(R.id.studio_panel)) {
                requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), STUDIO_RECORD_AUDIO_REQUEST_CODE)
            }
        val studioTab = findViewById<TextView>(R.id.studio_tab)
        val liveTab = findViewById<TextView>(R.id.live_tab)
        studioTab.setOnClickListener { showTab(isStudio = true) }
        liveTab.setOnClickListener { showTab(isStudio = false) }
        showTab(isStudio = true)
        showSessionState()
    }

    override fun onDestroy() {
        studio.release()
        super.onDestroy()
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<String>,
        grantResults: IntArray,
    ) {
        if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) {
            when (requestCode) {
                LIVE_RECORD_AUDIO_REQUEST_CODE -> {
                    val captureIntent = getSystemService(MediaProjectionManager::class.java).createScreenCaptureIntent()
                    startActivityForResult(captureIntent, SCREEN_CAPTURE_REQUEST_CODE)
                }
                STUDIO_RECORD_AUDIO_REQUEST_CODE -> studio.startRecording()
            }
        }
    }

    override fun onActivityResult(
        requestCode: Int,
        resultCode: Int,
        data: Intent?,
    ) {
        if (resultCode == RESULT_OK && data != null) {
            startForegroundService(LiveCaptureService.startIntent(this, resultCode, data))
        }
    }

    private fun signIn() {
        val email = findViewById<EditText>(R.id.email).text.toString().trim()
        val password = findViewById<EditText>(R.id.password).text.toString()
        val signInButton = findViewById<Button>(R.id.sign_in)
        val errorText = findViewById<TextView>(R.id.sign_in_error)
        signInButton.isEnabled = false
        errorText.text = ""
        Thread {
            val result = runCatching { AuthClient.signIn(email, password) }
            runOnUiThread {
                signInButton.isEnabled = true
                result.onSuccess { session ->
                    SessionStore.save(this, session)
                    showSessionState()
                }
                result.onFailure { error -> errorText.text = error.message }
            }
        }.start()
    }

    private fun showSessionState() {
        val session = SessionStore.load(this)
        findViewById<View>(R.id.sign_in_form).visibility = if (session == null) View.VISIBLE else View.GONE
        findViewById<View>(R.id.signed_in_content).visibility = if (session == null) View.GONE else View.VISIBLE
        if (session != null) {
            findViewById<TextView>(R.id.signed_in_as).text = getString(R.string.signed_in_as, session.email)
        }
    }

    private fun showTab(isStudio: Boolean) {
        findViewById<View>(R.id.studio_tab).isSelected = isStudio
        findViewById<View>(R.id.live_tab).isSelected = !isStudio
        findViewById<View>(R.id.studio_panel).visibility = if (isStudio) View.VISIBLE else View.GONE
        findViewById<View>(R.id.live_panel).visibility = if (isStudio) View.GONE else View.VISIBLE
    }

    private companion object {
        const val LIVE_RECORD_AUDIO_REQUEST_CODE = 1
        const val SCREEN_CAPTURE_REQUEST_CODE = 2
        const val STUDIO_RECORD_AUDIO_REQUEST_CODE = 3
    }
}
