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

// Streams app audio and screenshots to the server; Android only allows this capture through a
// MediaProjection held by a foreground service.
class LiveCaptureService : Service() {
    private lateinit var mediaProjection: MediaProjection
    private lateinit var connection: LiveConnection
    private lateinit var audioStreamer: AudioStreamer
    private lateinit var screenshotSampler: ScreenshotSampler

    override fun onBind(intent: Intent): IBinder? = null

    // Pre: MainActivity obtained RECORD_AUDIO and the screen capture consent passed in the intent.
    @SuppressLint("MissingPermission")
    override fun onStartCommand(
        intent: Intent,
        flags: Int,
        startId: Int,
    ): Int {
        val channel = NotificationChannel(CHANNEL_ID, getString(R.string.live_capture_channel), NotificationManager.IMPORTANCE_LOW)
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        startForeground(NOTIFICATION_ID, notification(Display.Hidden), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        DisplayBridge.publish(LiveState(isCapturing = true, display = Display.Hidden, errorMessage = ""))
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
                accessToken = { SessionStore.freshAccessToken(this) },
                onDisplay = ::show,
                onError = { error ->
                    DisplayBridge.publish(DisplayBridge.state.copy(errorMessage = error.message ?: error.javaClass.simpleName))
                },
            )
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

    override fun onDestroy() {
        screenshotSampler.stop()
        audioStreamer.finish()
        connection.close()
        mediaProjection.stop()
        DisplayBridge.publish(DisplayBridge.state.copy(isCapturing = false, display = Display.Hidden))
        super.onDestroy()
    }

    private fun show(display: Display) {
        DisplayBridge.publish(DisplayBridge.state.copy(display = display))
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, notification(display))
    }

    private fun notification(display: Display): Notification {
        val openApp = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val builder =
            Notification
                .Builder(this, CHANNEL_ID)
                .setSmallIcon(android.R.drawable.presence_audio_online)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setContentIntent(openApp)
        when (display) {
            Display.Hidden -> builder.setContentTitle(getString(R.string.live_capture_notification))
            Display.Listening -> builder.setContentTitle(getString(R.string.popup_listening))
            is Display.Checked ->
                builder
                    .setContentTitle(getString(display.verdict.bannerTitleId))
                    .setContentText(display.claim)
                    .setStyle(Notification.BigTextStyle().bigText("${display.claim}\n${display.reason}"))
                    .setColor(getColor(display.verdict.videoColorId))
        }
        return builder.build()
    }

    companion object {
        private const val EXTRA_RESULT_CODE = "result_code"
        private const val EXTRA_PROJECTION_DATA = "projection_data"
        private const val CHANNEL_ID = "live_capture"
        private const val NOTIFICATION_ID = 1

        // The live protocol's audio format: 16 kHz mono signed 16-bit PCM.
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
