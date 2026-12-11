package com.ainahack.app

import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.os.Handler
import android.os.HandlerThread
import android.util.DisplayMetrics
import java.io.ByteArrayOutputStream

// Mirrors the screen at 400 px wide and sends the newest frame once per second; older frames are dropped.
// Frames stay in memory only.
class ScreenshotSampler(
    mediaProjection: MediaProjection,
    displayMetrics: DisplayMetrics,
    private val connection: LiveConnection,
) {
    private val heightPixels = WIDTH_PIXELS * displayMetrics.heightPixels / displayMetrics.widthPixels
    private val thread = HandlerThread("ScreenshotSampler").apply { start() }
    private val handler = Handler(thread.looper)
    private val imageReader = ImageReader.newInstance(WIDTH_PIXELS, heightPixels, PixelFormat.RGBA_8888, MAX_IMAGES)
    private val virtualDisplay =
        mediaProjection.createVirtualDisplay(
            "AinaHackScreen",
            WIDTH_PIXELS,
            heightPixels,
            displayMetrics.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            imageReader.surface,
            null,
            handler,
        )
    private val sendNewestFrame =
        object : Runnable {
            override fun run() {
                imageReader.acquireLatestImage()?.use(::send)
                handler.postDelayed(this, SAMPLE_INTERVAL_MILLISECONDS)
            }
        }

    init {
        handler.post(sendNewestFrame)
    }

    fun stop() {
        handler.post {
            handler.removeCallbacks(sendNewestFrame)
            virtualDisplay.release()
            imageReader.close()
            thread.quitSafely()
        }
    }

    private fun send(image: Image) {
        val plane = image.planes[0]
        val paddedBitmap = Bitmap.createBitmap(plane.rowStride / plane.pixelStride, image.height, Bitmap.Config.ARGB_8888)
        paddedBitmap.copyPixelsFromBuffer(plane.buffer)
        val bitmap = Bitmap.createBitmap(paddedBitmap, 0, 0, image.width, image.height)
        val jpeg = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.JPEG, JPEG_QUALITY, jpeg)
        connection.send(LiveFrameKind.SCREENSHOT, jpeg.toByteArray())
    }

    private companion object {
        const val WIDTH_PIXELS = 400
        const val JPEG_QUALITY = 60
        const val MAX_IMAGES = 2
        const val SAMPLE_INTERVAL_MILLISECONDS = 1_000L
    }
}
