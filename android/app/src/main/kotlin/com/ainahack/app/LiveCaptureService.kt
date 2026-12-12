package com.ainahack.app

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioPlaybackCaptureConfiguration
import android.media.AudioRecord
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock

class LiveCaptureService : Service() {
    private lateinit var mediaProjection: MediaProjection
    private lateinit var connection: LiveConnection
    private lateinit var audioStreamer: AudioStreamer
    private lateinit var screenshotSampler: ScreenshotSampler

    override fun onBind(intent: Intent): IBinder? = null

    @SuppressLint("MissingPermission")
    override fun onStartCommand(
        intent: Intent,
        flags: Int,
        startId: Int,
    ): Int {
        val channel = NotificationChannel(CHANNEL_ID, getString(R.string.live_capture_channel), NotificationManager.IMPORTANCE_LOW)
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        startForeground(NOTIFICATION_ID, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        DisplayBridge.publish(
            LiveState(
                isCapturing = true,
                display = Display.Hidden,
                errorMessage = "",
                session = LiveSession(startedAtMillis = SystemClock.elapsedRealtime(), stoppedAtMillis = 0, claims = emptyList()),
            ),
        )
        @Suppress("DEPRECATION")
        val projectionData: Intent = intent.getParcelableExtra(EXTRA_PROJECTION_DATA)!!
        mediaProjection =
            getSystemService(MediaProjectionManager::class.java)
                .getMediaProjection(intent.getIntExtra(EXTRA_RESULT_CODE, 0), projectionData)
        mediaProjection.registerCallback(
            object : MediaProjection.Callback() {
                override fun onStop() {
                    stopSelf()
                }
            },
            Handler(Looper.getMainLooper()),
        )
        connection =
            LiveConnection(
                initialMode = LiveMode.load(this),
                accessToken = { SessionStore.freshAccessToken(this) },
                onDisplay = { display ->
                    val state = DisplayBridge.state
                    DisplayBridge.publish(state.copy(display = display, session = state.session.adding(display)))
                },
                onError = { error ->
                    DisplayBridge.publish(DisplayBridge.state.copy(errorMessage = error.message ?: error.javaClass.simpleName))
                },
            )
        DisplayBridge.requestCheck = connection::requestCheck
        DisplayBridge.changeMode = connection::changeMode
        connection.connect()
        val captureConfiguration =
            AudioPlaybackCaptureConfiguration
                .Builder(mediaProjection)
                .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
                .build()
        val audioFormat =
            AudioFormat
                .Builder()
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setSampleRate(SAMPLE_RATE_HERTZ)
                .setChannelMask(AudioFormat.CHANNEL_IN_MONO)
                .build()
        val audioRecord =
            AudioRecord
                .Builder()
                .setAudioFormat(audioFormat)
                .setAudioPlaybackCaptureConfig(captureConfiguration)
                .build()
        audioStreamer = AudioStreamer(audioRecord, connection)
        audioStreamer.start()
        screenshotSampler = ScreenshotSampler(mediaProjection, resources.displayMetrics, connection)
        return START_NOT_STICKY
    }

    override fun onTaskRemoved(rootIntent: Intent) {
        stopSelf()
    }

    override fun onDestroy() {
        DisplayBridge.requestCheck = {}
        DisplayBridge.changeMode = {}
        screenshotSampler.stop()
        audioStreamer.finish()
        connection.close()
        mediaProjection.stop()
        val state = DisplayBridge.state
        DisplayBridge.publish(
            state.copy(
                isCapturing = false,
                display = Display.Hidden,
                errorMessage = "",
                session = state.session.copy(stoppedAtMillis = SystemClock.elapsedRealtime()),
            ),
        )
        super.onDestroy()
    }

    private fun notification(): Notification {
        val openApp = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return Notification
            .Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_live)
            .setContentTitle(getString(R.string.live_capture_notification))
            .setOngoing(true)
            .setContentIntent(openApp)
            .build()
    }

    companion object {
        private const val EXTRA_RESULT_CODE = "result_code"
        private const val EXTRA_PROJECTION_DATA = "projection_data"
        private const val CHANNEL_ID = "live_capture"
        private const val NOTIFICATION_ID = 1

        private const val SAMPLE_RATE_HERTZ = 16_000

        fun startIntent(
            context: Context,
            resultCode: Int,
            projectionData: Intent,
        ): Intent =
            Intent(context, LiveCaptureService::class.java)
                .putExtra(EXTRA_RESULT_CODE, resultCode)
                .putExtra(EXTRA_PROJECTION_DATA, projectionData)
    }
}
