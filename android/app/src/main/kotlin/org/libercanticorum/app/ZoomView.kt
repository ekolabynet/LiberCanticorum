// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.view.GestureDetector
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import android.view.View
import kotlin.math.max
import kotlin.math.min

/**
 * Strona nut z powiększaniem: dwa palce – powiększenie, palec – przesuwanie, dwuklik – dopasowanie
 * (do szerokości ↔ cała strona). Dotknięcie bez przesuwania zgłasza [onTap] z położeniem x (0..1).
 * [dalej] / [wstecz] przewijają w obrębie strony, a gdy dojdą do końca – zwracają false (wtedy następna strona).
 */
class ZoomView(ctx: Context) : View(ctx) {
    var onTap: ((Float) -> Unit)? = null
    var onFitChanged: ((Boolean) -> Unit)? = null
    var fitWidth = true
        private set

    private var bmp: Bitmap? = null
    private var scale = 1f              // piksele ekranu na piksel bitmapy
    private var tx = 0f
    private var ty = 0f
    private val paint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
    private val m = Matrix()

    private val scaleDet = ScaleGestureDetector(ctx, object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
        override fun onScale(d: ScaleGestureDetector): Boolean {
            val b = bmp ?: return false
            val ns = (scale * d.scaleFactor).coerceIn(fitPageScale(b) * 0.9f, fitWidthScale(b) * 4f)
            val f = ns / scale
            tx = d.focusX - (d.focusX - tx) * f
            ty = d.focusY - (d.focusY - ty) * f
            scale = ns
            clamp()
            invalidate()
            return true
        }
    })

    private val gest = GestureDetector(ctx, object : GestureDetector.SimpleOnGestureListener() {
        override fun onSingleTapConfirmed(e: MotionEvent): Boolean {
            onTap?.invoke(e.x / max(1, width))
            return true
        }

        override fun onDoubleTap(e: MotionEvent): Boolean {
            setFit(!fitWidth)
            onFitChanged?.invoke(fitWidth)
            return true
        }

        override fun onScroll(e1: MotionEvent?, e2: MotionEvent, dx: Float, dy: Float): Boolean {
            tx -= dx
            ty -= dy
            clamp()
            invalidate()
            return true
        }
    })

    init {
        setBackgroundColor(Color.rgb(40, 40, 40))
    }

    /** Nowa strona; odDolu – pokaż jej dół (przy cofaniu ze strony następnej). */
    fun setPage(b: Bitmap?, fit: Boolean, odDolu: Boolean = false) {
        bmp = b
        fitWidth = fit
        refit(odDolu)
    }

    fun setFit(fit: Boolean) {
        fitWidth = fit
        refit(false)
    }

    private fun fitWidthScale(b: Bitmap) = width.toFloat() / b.width
    private fun fitPageScale(b: Bitmap) = min(width.toFloat() / b.width, height.toFloat() / b.height)

    private fun refit(odDolu: Boolean) {
        val b = bmp
        if (b == null || width == 0) { invalidate(); return }
        scale = if (fitWidth) fitWidthScale(b) else fitPageScale(b)
        tx = (width - b.width * scale) / 2
        ty = if (odDolu) height - b.height * scale else (height - b.height * scale) / 2
        clamp()
        invalidate()
    }

    private fun clamp() {
        val b = bmp ?: return
        val w = b.width * scale
        val h = b.height * scale
        tx = if (w <= width) (width - w) / 2 else tx.coerceIn(width - w, 0f)
        ty = if (h <= height) (height - h) / 2 else ty.coerceIn(height - h, 0f)
    }

    /** Przewinięcie w dół o prawie ekran; false – już na dole strony. */
    fun dalej(): Boolean {
        val b = bmp ?: return false
        val h = b.height * scale
        if (h <= height + 2 || ty <= height - h + 2) return false
        ty -= height * 0.85f
        clamp()
        invalidate()
        return true
    }

    /** Przewinięcie w górę; false – już na górze strony. */
    fun wstecz(): Boolean {
        val b = bmp ?: return false
        val h = b.height * scale
        if (h <= height + 2 || ty >= -2) return false
        ty += height * 0.85f
        clamp()
        invalidate()
        return true
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        refit(false)
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val b = bmp ?: return
        if (b.isRecycled) return
        m.reset()
        m.postScale(scale, scale)
        m.postTranslate(tx, ty)
        canvas.drawBitmap(b, m, paint)
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        scaleDet.onTouchEvent(event)
        if (!scaleDet.isInProgress) gest.onTouchEvent(event)
        return true
    }
}
