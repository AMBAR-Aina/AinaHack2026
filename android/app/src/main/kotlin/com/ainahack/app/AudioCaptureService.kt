package com.ainahack.app

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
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
import android.util.Log
import java.io.File
import java.util.concurrent.Executors

// Android only allows capturing other apps' audio through a MediaProjection held by a foreground service.
class AudioCaptureService : Service() {
    private lateinit var mediaProjection: MediaProjection
    private lateinit var recorder: ReelAudioRecorder
    private val factCheckExecutor = Executors.newSingleThreadExecutor()

    override fun onBind(intent: Intent): IBinder? = null

    // Pre: MainActivity obtained RECORD_AUDIO and the screen capture consent passed in the intent.
    @SuppressLint("MissingPermission")
    override fun onStartCommand(intent: Intent, flags: Int, startId: Int): Int {
        startForeground(NOTIFICATION_ID, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        @Suppress("DEPRECATION")
        val projectionData: Intent = intent.getParcelableExtra(EXTRA_PROJECTION_DATA)!!
        mediaProjection = getSystemService(MediaProjectionManager::class.java)
            .getMediaProjection(intent.getIntExtra(EXTRA_RESULT_CODE, 0), projectionData)
        mediaProjection.registerCallback(
            object : MediaProjection.Callback() {
                override fun onStop() {
                    stopSelf()
                }
            },
            Handler(Looper.getMainLooper()),
        )
        val captureConfiguration = AudioPlaybackCaptureConfiguration.Builder(mediaProjection)
            .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
            .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
            .build()
        val audioFormat = AudioFormat.Builder()
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setSampleRate(SAMPLE_RATE_HERTZ)
            .setChannelMask(AudioFormat.CHANNEL_IN_MONO)
            .build()
        val audioRecord = AudioRecord.Builder()
            .setAudioFormat(audioFormat)
            .setAudioPlaybackCaptureConfig(captureConfiguration)
            .build()
        recorder = ReelAudioRecorder(audioRecord, File(filesDir, "reel-audio").apply { mkdirs() }, ::checkFacts)
        recorder.start()
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        recorder.finish()
        factCheckExecutor.shutdown()
        mediaProjection.stop()
        super.onDestroy()
    }

    private fun checkFacts(chunk: File) {
        factCheckExecutor.execute {
            // Caught to show on the popup: a failed check must not stop capturing the next chunks.
            val outcome = try {
                FactCheckOutcome.Checked(FactCheckClient.checkAudio(chunk))
            } catch (error: Exception) {
                Log.e(TAG, "Fact check of ${chunk.name} failed", error)
                FactCheckOutcome.Failed(error.toString())
            }
            Log.d(TAG, "Fact check of ${chunk.name}: $outcome")
            ReelState.showFactCheckOutcome(outcome)
        }
    }

    private fun notification(): Notification {
        val channel = NotificationChannel(CHANNEL_ID, getString(R.string.audio_capture_channel), NotificationManager.IMPORTANCE_LOW)
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        return Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.presence_audio_online)
            .setContentTitle(getString(R.string.audio_capture_notification))
            .build()
    }

    companion object {
        private const val TAG = "ReelAudio"
        private const val EXTRA_RESULT_CODE = "result_code"
        private const val EXTRA_PROJECTION_DATA = "projection_data"
        private const val CHANNEL_ID = "audio_capture"
        private const val NOTIFICATION_ID = 1

        // 16 kHz mono is what speech-to-text models expect.
        private const val SAMPLE_RATE_HERTZ = 16_000

        fun startIntent(context: Context, resultCode: Int, projectionData: Intent): Intent =
            Intent(context, AudioCaptureService::class.java)
                .putExtra(EXTRA_RESULT_CODE, resultCode)
                .putExtra(EXTRA_PROJECTION_DATA, projectionData)
    }
}
