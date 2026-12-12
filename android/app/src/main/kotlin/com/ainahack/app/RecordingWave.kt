package com.ainahack.app

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.os.SystemClock
import android.util.AttributeSet
import android.view.View
import kotlin.math.sin

class RecordingWave(
    context: Context,
    attributes: AttributeSet,
) : View(context, attributes) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = context.getColor(R.color.ampolla) }
    private val density = resources.displayMetrics.density

    override fun onDraw(canvas: Canvas) {
        val seconds = SystemClock.uptimeMillis() / MILLISECONDS_PER_SECOND
        val barWidth = BAR_WIDTH_DP * density
        val step = barWidth + BAR_GAP_DP * density
        val firstLeft = (width - BAR_COUNT * step + BAR_GAP_DP * density) / 2
        repeat(BAR_COUNT) { bar ->
            val left = firstLeft + bar * step
            val wave = (sin(seconds * WAVE_RADIANS_PER_SECOND + bar * WAVE_RADIANS_PER_BAR) + 1) / 2
            val height = (MIN_HEIGHT_DP + WAVE_HEIGHT_DP * wave.toFloat()) * density
            val top = (this.height - height) / 2
            canvas.drawRoundRect(left, top, left + barWidth, top + height, barWidth / 2, barWidth / 2, paint)
        }
        if (isShown) postInvalidateOnAnimation()
    }

    private companion object {
        const val BAR_COUNT = 24
        const val BAR_WIDTH_DP = 5f
        const val BAR_GAP_DP = 5f
        const val MIN_HEIGHT_DP = 12f
        const val WAVE_HEIGHT_DP = 48f
        const val WAVE_RADIANS_PER_SECOND = 5.0
        const val WAVE_RADIANS_PER_BAR = 0.7
        const val MILLISECONDS_PER_SECOND = 1000.0
    }
}
