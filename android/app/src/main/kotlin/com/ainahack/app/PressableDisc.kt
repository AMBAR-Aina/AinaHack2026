package com.ainahack.app

import android.graphics.Canvas
import android.graphics.ColorFilter
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.drawable.Drawable

class PressableDisc(
    private val density: Float,
    private val darkShadowColor: Int,
    private val lightShadowColor: Int,
) : Drawable() {
    var fillColor = 0
        set(value) {
            field = value
            invalidateSelf()
        }

    var depth = 0f
        set(value) {
            field = value
            invalidateSelf()
        }

    private var isTouched = false
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val clip = Path()

    override fun draw(canvas: Canvas) {
        val centerX = bounds.exactCenterX()
        val centerY = bounds.exactCenterY()
        val radius = bounds.width() / 2f
        val pressed = if (isTouched) maxOf(depth, TOUCH_DEPTH) else depth
        val blur = SHADOW_BLUR_DP * density
        val offset = SHADOW_OFFSET_DP * density
        paint.style = Paint.Style.FILL
        paint.color = fillColor
        paint.setShadowLayer(blur, offset, offset, faded(darkShadowColor, 1 - pressed))
        canvas.drawCircle(centerX, centerY, radius, paint)
        paint.setShadowLayer(blur, -offset, -offset, faded(lightShadowColor, 1 - pressed))
        canvas.drawCircle(centerX, centerY, radius, paint)
        paint.clearShadowLayer()
        canvas.drawCircle(centerX, centerY, radius, paint)
        clip.reset()
        clip.addCircle(centerX, centerY, radius, Path.Direction.CW)
        canvas.save()
        canvas.clipPath(clip)
        paint.style = Paint.Style.STROKE
        paint.strokeWidth = blur * 2
        paint.setShadowLayer(blur, offset, offset, faded(darkShadowColor, pressed))
        canvas.drawCircle(centerX, centerY, radius + blur, paint)
        paint.setShadowLayer(blur, -offset, -offset, faded(lightShadowColor, pressed * INSET_LIGHT_STRENGTH))
        canvas.drawCircle(centerX, centerY, radius + blur, paint)
        paint.clearShadowLayer()
        canvas.restore()
    }

    override fun isStateful() = true

    override fun onStateChange(state: IntArray): Boolean {
        val isNowTouched = android.R.attr.state_pressed in state
        val hasChanged = isNowTouched != isTouched
        isTouched = isNowTouched
        if (hasChanged) invalidateSelf()
        return hasChanged
    }

    override fun setAlpha(alpha: Int) = Unit

    override fun setColorFilter(colorFilter: ColorFilter?) = Unit

    @Deprecated("Deprecated in Java")
    override fun getOpacity() = PixelFormat.TRANSLUCENT

    private fun faded(
        color: Int,
        strength: Float,
    ): Int = (color ushr ALPHA_SHIFT).times(strength.coerceIn(0f, 1f)).toInt() shl ALPHA_SHIFT or (color and RGB_MASK)

    private companion object {
        const val SHADOW_BLUR_DP = 18f
        const val SHADOW_OFFSET_DP = 10f
        const val TOUCH_DEPTH = 0.6f
        const val INSET_LIGHT_STRENGTH = 0.35f
        const val ALPHA_SHIFT = 24
        const val RGB_MASK = 0xFFFFFF
    }
}
