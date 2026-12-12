package com.ainahack.app

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.os.SystemClock
import android.util.AttributeSet
import android.view.View
import kotlin.math.ln
import kotlin.math.roundToInt
import kotlin.math.sin

// The brand dot waveform, live: each microphone read becomes a column of dots that enters at the
// wood playhead and scrolls left in Ampolla; faded dots breathe ahead of the playhead.
class DotWaveform(
    context: Context,
    attributes: AttributeSet,
) : View(context, attributes) {
    private class Column(
        val halfDots: Int,
        val addedAtMilliseconds: Long,
    )

    private val heardPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = context.getColor(R.color.ampolla) }
    private val aheadPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = context.getColor(R.color.salvia_light) }
    private val playheadPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = context.getColor(R.color.fusta) }
    private val density = resources.displayMetrics.density
    private val dotRadius = DOT_DIAMETER_DP * density / 2
    private val step = DOT_STEP_DP * density
    private val columns = ArrayDeque<Column>()

    fun addLevel(rms: Double) {
        val loudness = ((ln(rms.coerceAtLeast(QUIET_RMS)) - ln(QUIET_RMS)) / (ln(LOUD_RMS) - ln(QUIET_RMS))).coerceAtMost(1.0)
        columns.addLast(Column((loudness * maxHalfDots()).roundToInt(), SystemClock.uptimeMillis()))
        while (columns.size > width / step + 2) columns.removeFirst()
        invalidate()
    }

    fun clear() {
        columns.clear()
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val now = SystemClock.uptimeMillis()
        val centerY = height / 2f
        val playheadX = width - AHEAD_COLUMNS * step
        val scroll = columns.lastOrNull()?.let { ((now - it.addedAtMilliseconds) / READ_MILLISECONDS).coerceAtMost(1f) } ?: 1f
        for ((age, column) in columns.reversed().withIndex()) {
            val x = playheadX - (age + scroll) * step
            val growth = ((now - column.addedAtMilliseconds) / GROW_MILLISECONDS).coerceAtMost(1f)
            val halfDots = (column.halfDots * (1 - (1 - growth) * (1 - growth))).roundToInt()
            heardPaint.alpha = (OPAQUE * (x / (width * FADE_FRACTION)).coerceIn(0f, 1f)).toInt()
            drawColumn(canvas, x, centerY, halfDots, heardPaint)
        }
        repeat(AHEAD_COLUMNS) { index ->
            val wave = (sin(now / BREATH_MILLISECONDS + index * BREATH_RADIANS_PER_COLUMN) + 1) / 2
            drawColumn(canvas, playheadX + (index + 0.5f) * step, centerY, (wave * AHEAD_HALF_DOTS).roundToInt(), aheadPaint)
        }
        val playheadHalfHeight = maxHalfDots() * step + dotRadius
        canvas.drawRoundRect(
            playheadX - PLAYHEAD_WIDTH_DP * density / 2,
            centerY - playheadHalfHeight,
            playheadX + PLAYHEAD_WIDTH_DP * density / 2,
            centerY + playheadHalfHeight,
            density,
            density,
            playheadPaint,
        )
        if (isShown) postInvalidateOnAnimation()
    }

    private fun drawColumn(
        canvas: Canvas,
        x: Float,
        centerY: Float,
        halfDots: Int,
        paint: Paint,
    ) {
        for (row in -halfDots..halfDots) canvas.drawCircle(x, centerY + row * step, dotRadius, paint)
    }

    private fun maxHalfDots(): Int = ((height / step).toInt() - 1) / 2

    private companion object {
        const val DOT_DIAMETER_DP = 2.2f
        const val DOT_STEP_DP = 3.2f
        const val PLAYHEAD_WIDTH_DP = 2f
        const val AHEAD_COLUMNS = 5
        const val AHEAD_HALF_DOTS = 2.4
        const val FADE_FRACTION = 0.25f
        const val OPAQUE = 255

        // Speech RMS of 16-bit audio runs from a quiet room near 150 to a loud voice near 5000.
        const val QUIET_RMS = 150.0
        const val LOUD_RMS = 5000.0

        // DraftRecorder reads the microphone 20 times a second.
        const val READ_MILLISECONDS = 50f
        const val GROW_MILLISECONDS = 160f
        const val BREATH_MILLISECONDS = 260.0
        const val BREATH_RADIANS_PER_COLUMN = 0.9
    }
}
