// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.app.Activity
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.pdf.PdfRenderer
import android.os.Build
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.RelativeSizeSpan
import android.text.style.StyleSpan
import android.view.GestureDetector
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.ScrollView
import android.widget.TextView
import org.libercanticorum.core.Material
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Pozycja
import org.libercanticorum.core.Wystep
import org.libercanticorum.core.Zestaw
import java.io.File
import kotlin.math.abs
import kotlin.math.min

/**
 * Występ: nuty na cały ekran, strona po stronie, przez cały zestaw (po ostatniej stronie pieśni – następna pieśń).
 * Przewracanie: dotknięcie prawej / lewej części ekranu, przesunięcie palcem, pedał Bluetooth (strzałki,
 * Page Up/Down, spacja, Enter, klawisze multimediów i głośności). Środek ekranu – pasek z tytułem.
 * Ekran nie gaśnie. Tekst dnia, fragmenty i pieśni bez nut – strony tekstowe.
 */
class WystepActivity : Activity() {
    private sealed class Strona(val poz: Int) {
        class Pdf(poz: Int, val doc: Int, val page: Int) : Strona(poz)
        class Tekst(poz: Int, val mat: Material.Tekst) : Strona(poz)
    }

    private lateinit var paczka: Paczka
    private lateinit var zestaw: Zestaw
    private val strony = ArrayList<Strona>()
    private val pdfy = ArrayList<PdfRenderer>()
    private val fds = ArrayList<ParcelFileDescriptor>()
    private var cur = 0
    private var bmp: Bitmap? = null

    private lateinit var image: ImageView
    private lateinit var scroll: ScrollView
    private lateinit var text: TextView
    private lateinit var bar: TextView
    private lateinit var gest: GestureDetector

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val path = intent.getStringExtra("paczka") ?: return finish()
        paczka = try { Paczka(File(path)) } catch (e: Exception) { toastFinish(e.message); return }
        val piesn = intent.getIntExtra("piesn", -1)
        zestaw = when {
            piesn >= 0 -> Zestaw("", "", "", listOf(Pozycja("", piesn, emptyMap(), null, emptyList(), null)))
            else -> paczka.zestawy.getOrNull(intent.getIntExtra("zestaw", 0)) ?: paczka.wszystkie()
        }
        val root = FrameLayout(this).apply { setBackgroundColor(Color.rgb(40, 40, 40)) }
        image = ImageView(this).apply { scaleType = ImageView.ScaleType.FIT_CENTER }
        text = TextView(this).apply {
            textSize = 22f
            setTextColor(Color.rgb(25, 25, 25))
            setLineSpacing(0f, 1.15f)
            setPadding(56, 56, 56, 160)
        }
        scroll = ScrollView(this).apply {
            setBackgroundColor(Color.WHITE)
            addView(text)
            visibility = View.GONE
        }
        bar = TextView(this).apply {
            textSize = 15f
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.argb(190, 0, 0, 0))
            setPadding(32, 18, 32, 18)
            gravity = Gravity.CENTER
        }
        root.addView(image, FrameLayout.LayoutParams(-1, -1))
        root.addView(scroll, FrameLayout.LayoutParams(-1, -1))
        root.addView(bar, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))
        setContentView(root)
        pelnyEkran()
        gest = GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onSingleTapUp(e: MotionEvent): Boolean {
                val w = root.width.toFloat()
                when {
                    e.x > w * 0.62f -> idz(1)
                    e.x < w * 0.38f -> idz(-1)
                    else -> bar.visibility = if (bar.visibility == View.VISIBLE) View.GONE else View.VISIBLE
                }
                return true
            }

            override fun onFling(e1: MotionEvent?, e2: MotionEvent, vx: Float, vy: Float): Boolean {
                if (abs(vx) > abs(vy) * 1.5f && abs(vx) > 800) { idz(if (vx < 0) 1 else -1); return true }
                return false
            }
        })
        bar.text = "Przygotowuję nuty…"
        val start = intent.getIntExtra("start", 0)
        val saved = savedInstanceState?.getInt("strona", -1) ?: -1
        Thread {
            val err = runCatching { przygotuj() }.exceptionOrNull()
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                if (strony.isEmpty()) { toastFinish(err?.message ?: "W tym zestawie nie ma nut ani tekstów."); return@runOnUiThread }
                cur = if (saved in strony.indices) saved else strony.indexOfFirst { it.poz >= start }.coerceAtLeast(0)
                root.post { pokaz() }
            }
        }.start()
    }

    /** Rozpisanie zestawu na strony: PDF – tyle stron, ile ma plik; teksty – jedna przewijana strona. */
    private fun przygotuj() {
        val bib = Biblioteka(this)
        zestaw.pozycje.forEachIndexed { i, poz ->
            val mats = Wystep.materialy(paczka, poz)
            for (m in mats) when (m) {
                is Material.Nuty -> try {
                    val f = bib.plik(paczka, m.ref, "pdf")
                    val fd = ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY)
                    val r = PdfRenderer(fd)
                    fds += fd
                    pdfy += r
                    for (pg in 0 until r.pageCount) strony += Strona.Pdf(i, pdfy.size - 1, pg)
                } catch (e: Exception) {
                    strony += Strona.Tekst(i, Material.Tekst(m.nazwa, listOf(org.libercanticorum.core.Blok("", listOf("Nie można otworzyć nut: ${e.message}")))))
                }
                is Material.Tekst -> strony += Strona.Tekst(i, m)
            }
            if (mats.isEmpty())
                strony += Strona.Tekst(i, Material.Tekst(Wystep.tytul(paczka, poz), listOf(org.libercanticorum.core.Blok("", listOf("(brak nut i tekstu w paczce)")))))
        }
    }

    private fun idz(d: Int) {
        val n = (cur + d).coerceIn(0, strony.size - 1)
        if (n != cur) { cur = n; pokaz() }
    }

    private fun pokaz() {
        val s = strony.getOrNull(cur) ?: return
        val poz = zestaw.pozycje[s.poz]
        val wPoz = strony.withIndex().filter { it.value.poz == s.poz }
        val nr = wPoz.indexOfFirst { it.index == cur } + 1
        val nPiesni = zestaw.pozycje.size
        bar.text = listOf(poz.czesc, Wystep.tytul(paczka, poz), "s. $nr/${wPoz.size}",
                          if (nPiesni > 1) "poz. ${s.poz + 1}/$nPiesni" else "").filter { it.isNotBlank() }.joinToString("  ·  ")
        when (s) {
            is Strona.Pdf -> {
                scroll.visibility = View.GONE
                image.visibility = View.VISIBLE
                val r = pdfy[s.doc]
                val page = r.openPage(s.page)
                try {
                    val vw = image.width.coerceAtLeast(1)
                    val vh = image.height.coerceAtLeast(1)
                    val sc = min(vw.toFloat() / page.width, vh.toFloat() / page.height)
                    val b = Bitmap.createBitmap((page.width * sc).toInt().coerceAtLeast(1), (page.height * sc).toInt().coerceAtLeast(1),
                                                Bitmap.Config.ARGB_8888)
                    b.eraseColor(Color.WHITE)
                    page.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    image.setImageBitmap(b)
                    bmp?.recycle()
                    bmp = b
                } finally {
                    page.close()
                }
            }
            is Strona.Tekst -> {
                image.visibility = View.GONE
                scroll.visibility = View.VISIBLE
                text.text = sformatuj(s.mat)
                scroll.scrollTo(0, 0)
            }
        }
    }

    private fun sformatuj(m: Material.Tekst): CharSequence {
        val sb = SpannableStringBuilder()
        fun span(t: String, vararg what: Any) {
            val a = sb.length
            sb.append(t)
            what.forEach { sb.setSpan(it, a, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE) }
        }
        span(m.tytul + "\n\n", StyleSpan(Typeface.BOLD), RelativeSizeSpan(1.15f))
        for (b in m.bloki) {
            if (b.etykieta.isNotBlank()) span(b.etykieta + (if (b.etykieta.length <= 4) " " else "\n"), StyleSpan(Typeface.BOLD))
            val body = b.wiersze.joinToString("\n")
            if (b.refren) span(body, StyleSpan(Typeface.BOLD_ITALIC)) else sb.append(body)
            sb.append("\n\n")
        }
        return sb
    }

    // pedał Bluetooth (klawiatura): różne pedały wysyłają różne klawisze – przyjmujemy najczęstsze
    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        when (keyCode) {
            KeyEvent.KEYCODE_PAGE_DOWN, KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_SPACE,
            KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_MEDIA_NEXT, KeyEvent.KEYCODE_VOLUME_DOWN, KeyEvent.KEYCODE_N -> { idz(1); return true }
            KeyEvent.KEYCODE_PAGE_UP, KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DEL,
            KeyEvent.KEYCODE_MEDIA_PREVIOUS, KeyEvent.KEYCODE_VOLUME_UP, KeyEvent.KEYCODE_P -> { idz(-1); return true }
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        if (::gest.isInitialized) gest.onTouchEvent(ev)
        return super.dispatchTouchEvent(ev)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        image.post { pokaz() }                          // obrót ekranu – strona na nowo w nowym rozmiarze
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) pelnyEkran()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putInt("strona", cur)
    }

    @Suppress("DEPRECATION")
    private fun pelnyEkran() {
        if (Build.VERSION.SDK_INT >= 30) {
            window.insetsController?.let {
                it.hide(WindowInsets.Type.systemBars())
                it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            window.decorView.systemUiVisibility = (View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE)
        }
    }

    override fun onDestroy() {
        pdfy.forEach { runCatching { it.close() } }
        fds.forEach { runCatching { it.close() } }
        bmp?.recycle()
        if (::paczka.isInitialized) paczka.close()
        super.onDestroy()
    }
}
