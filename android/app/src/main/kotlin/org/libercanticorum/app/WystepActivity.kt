// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Intent
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.dialog.MaterialAlertDialogBuilder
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
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.ScrollView
import android.widget.TextView
import org.libercanticorum.core.Blok
import org.libercanticorum.core.Material
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Pozycja
import org.libercanticorum.core.Wystep
import org.libercanticorum.core.Zestaw
import java.io.File
import kotlin.math.min

/**
 * Występ: nuty na cały ekran, strona po stronie, przez cały zestaw (po ostatniej stronie pieśni – następna pieśń).
 * Pasek na dole: ⏮ pieśń wstecz, ◀ strona wstecz, 📋 spis, 🔍 dopasowanie, ▶ strona dalej, ⏭ następna pieśń, ⋮ menu.
 * Dopasowanie do szerokości: „dalej” najpierw przewija w dół, potem przechodzi na następną stronę (dobre dla pedału).
 * Dotknięcie lewej / prawej krawędzi – wstecz / dalej; środek – pokaż / schowaj pasek. Dwa palce – powiększenie.
 */
class WystepActivity : AppCompatActivity() {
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
    private var gotowe = false

    private lateinit var zoom: ZoomView
    private lateinit var scroll: ScrollView
    private lateinit var text: TextView
    private lateinit var top: TextView
    private lateinit var pasek: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        if (Ustawienia.koloryTapety(this)) com.google.android.material.color.DynamicColors.applyToActivityIfAvailable(this)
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
        zoom = ZoomView(this)
        zoom.onTap = { x -> dotkniecie(x) }
        zoom.onFitChanged = { fit -> Ustawienia.setDopasowanie(this, if (fit) "szerokosc" else "strona") }
        text = TextView(this).apply {
            textSize = Ustawienia.tekst(this@WystepActivity) + 2f
            setTextColor(Color.rgb(25, 25, 25))
            setLineSpacing(0f, 1.15f)
            setPadding(56, 140, 56, 260)
            setOnClickListener { pokazPasek(pasek.visibility != View.VISIBLE) }
        }
        scroll = ScrollView(this).apply {
            setBackgroundColor(Color.WHITE)
            addView(text)
            visibility = View.GONE
        }
        top = TextView(this).apply {
            textSize = 15f
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.argb(200, 0, 0, 0))
            setPadding(32, 20, 32, 20)
            gravity = Gravity.CENTER
            maxLines = 2
        }
        pasek = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(Color.argb(215, 0, 0, 0))
            setPadding(8, 8, 8, 8)
        }
        fun przycisk(t: String, opis: String, akcja: (View) -> Unit) {
            pasek.addView(Button(this).apply {
                text = t
                textSize = 20f
                setTextColor(Color.WHITE)
                setBackgroundColor(Color.TRANSPARENT)
                contentDescription = opis
                setOnClickListener { akcja(it) }
                setOnLongClickListener { android.widget.Toast.makeText(this@WystepActivity, opis, android.widget.Toast.LENGTH_SHORT).show(); true }
            }, LinearLayout.LayoutParams(0, -2, 1f))
        }
        przycisk("⏮", "Poprzednia pieśń") { piesnObok(-1) }
        przycisk("◀", "Strona wstecz") { idz(-1) }
        przycisk("📋", "Spis zestawu") { spis() }
        przycisk("🔍", "Dopasowanie: szerokość / cała strona") { zoom.setFit(!zoom.fitWidth); Ustawienia.setDopasowanie(this, if (zoom.fitWidth) "szerokosc" else "strona") }
        przycisk("▶", "Strona dalej") { idz(1) }
        przycisk("⏭", "Następna pieśń") { piesnObok(1) }
        przycisk("⋮", "Menu") { menu(it) }
        root.addView(zoom, FrameLayout.LayoutParams(-1, -1))
        root.addView(scroll, FrameLayout.LayoutParams(-1, -1))
        root.addView(top, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))
        root.addView(pasek, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
        setContentView(root)
        pelnyEkran()
        pokazPasek(Ustawienia.pasek(this))
        top.text = "Przygotowuję nuty…"
        top.visibility = View.VISIBLE
        val start = intent.getIntExtra("start", 0)
        val saved = savedInstanceState?.getInt("strona", -1) ?: -1
        Thread {
            val err = runCatching { przygotuj() }.exceptionOrNull()
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                if (strony.isEmpty()) { toastFinish(err?.message ?: "W tym zestawie nie ma nut ani tekstów."); return@runOnUiThread }
                cur = if (saved in strony.indices) saved else strony.indexOfFirst { it.poz >= start }.coerceAtLeast(0)
                gotowe = true
                root.post { pokaz(false) }
            }
        }.start()
    }

    /** Rozpisanie zestawu na strony: PDF – tyle stron, ile ma plik; teksty – jedna przewijana strona. */
    private fun przygotuj() {
        val bib = Biblioteka(this)
        zestaw.pozycje.forEachIndexed { i, poz ->
            val mats = Wystep.materialy(paczka, poz)
            for (m in mats) {
                when (m) {
                    is Material.Nuty -> try {
                        val f = bib.plik(paczka, m.ref, "pdf")
                        val fd = ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY)
                        val r = PdfRenderer(fd)
                        fds.add(fd)
                        pdfy.add(r)
                        for (pg in 0 until r.pageCount) strony.add(Strona.Pdf(i, pdfy.size - 1, pg))
                    } catch (e: Exception) {
                        strony.add(Strona.Tekst(i, Material.Tekst(m.nazwa, listOf(Blok("", listOf("Nie można otworzyć nut: ${e.message}"))))))
                    }
                    is Material.Tekst -> strony.add(Strona.Tekst(i, m))
                }
            }
            if (mats.isEmpty())
                strony.add(Strona.Tekst(i, Material.Tekst(Wystep.tytul(paczka, poz), listOf(Blok("", listOf("(brak nut i tekstu w paczce)"))))))
        }
    }

    private fun dotkniecie(x: Float) {
        when {
            x > 0.75f -> idz(1)
            x < 0.25f -> idz(-1)
            else -> pokazPasek(pasek.visibility != View.VISIBLE)
        }
    }

    private fun pokazPasek(v: Boolean) {
        val vis = if (v) View.VISIBLE else View.GONE
        pasek.visibility = vis
        top.visibility = vis
    }

    /** Dalej / wstecz: najpierw przewinięcie w obrębie strony (nuty dopasowane do szerokości, długi tekst). */
    private fun idz(d: Int) {
        if (!gotowe) return
        val s = strony.getOrNull(cur) ?: return
        if (s is Strona.Pdf && (if (d > 0) zoom.dalej() else zoom.wstecz())) return
        if (s is Strona.Tekst && scroll.canScrollVertically(d)) {
            scroll.smoothScrollBy(0, (d * scroll.height * 0.85f).toInt())
            return
        }
        val n = (cur + d).coerceIn(0, strony.size - 1)
        if (n != cur) { cur = n; pokaz(d < 0) }
    }

    /** Początek poprzedniej / następnej pieśni zestawu. */
    private fun piesnObok(d: Int) {
        if (!gotowe) return
        val poz = strony[cur].poz
        val first = strony.indexOfFirst { it.poz == poz }
        val n = if (d > 0) strony.indexOfFirst { it.poz > poz }
                else if (cur > first) first else strony.indexOfLast { it.poz < poz }.let { last -> if (last < 0) -1 else strony.indexOfFirst { it.poz == strony[last].poz } }
        if (n >= 0) { cur = n; pokaz(false) }
    }

    private fun spis() {
        if (!gotowe) return
        val items = zestaw.pozycje.mapIndexed { i, p ->
            (if (i == strony[cur].poz) "▶ " else "") + listOf(p.czesc, Wystep.tytul(paczka, p)).filter { it.isNotBlank() }.joinToString(" – ")
        }.toTypedArray()
        MaterialAlertDialogBuilder(this).setTitle(zestaw.nazwa.ifBlank { "Spis" }).setItems(items) { _, i ->
            val n = strony.indexOfFirst { it.poz == i }
            if (n >= 0) { cur = n; pokaz(false) }
        }.setNegativeButton("Zamknij", null).show()
    }

    private fun menu(anchor: View) {
        val pm = PopupMenu(this, anchor)
        pm.menu.add(0, 1, 0, if (zoom.fitWidth) "Cała strona na ekranie" else "Dopasuj do szerokości")
        pm.menu.add(0, 2, 1, "Okno pieśni (teksty, MIDI, nagrania)")
        if (zestaw.pozycje.size > 1) pm.menu.add(0, 3, 2, "Plan występu")
        pm.menu.add(0, 4, 3, "Tekst większy")
        pm.menu.add(0, 5, 4, "Tekst mniejszy")
        pm.menu.add(0, 6, 5, "Ustawienia")
        pm.menu.add(0, 7, 6, "Zakończ występ")
        pm.setOnMenuItemClickListener { mi ->
            when (mi.itemId) {
                1 -> { zoom.setFit(!zoom.fitWidth); Ustawienia.setDopasowanie(this, if (zoom.fitWidth) "szerokosc" else "strona") }
                2 -> strony.getOrNull(cur)?.let { s ->
                    val poz = zestaw.pozycje[s.poz]
                    if (poz.piesn != null) startActivity(Intent(this, PiesnActivity::class.java)
                        .putExtra("paczka", paczka.file.absolutePath).putExtra("piesn", poz.piesn)
                        .putExtra("zestaw", if (intent.getIntExtra("piesn", -1) >= 0) -1 else intent.getIntExtra("zestaw", 0))
                        .putExtra("poz", s.poz))
                }
                3 -> startActivity(Intent(this, PlanActivity::class.java).putExtra("paczka", paczka.file.absolutePath)
                    .putExtra("zestaw", intent.getIntExtra("zestaw", 0)))
                4, 5 -> {
                    Ustawienia.setTekst(this, Ustawienia.tekst(this) + if (mi.itemId == 4) 2f else -2f)
                    text.textSize = Ustawienia.tekst(this) + 2f
                }
                6 -> startActivity(Intent(this, UstawieniaActivity::class.java))
                7 -> finish()
            }
            true
        }
        pm.show()
    }

    private fun pokaz(odDolu: Boolean) {
        val s = strony.getOrNull(cur) ?: return
        val poz = zestaw.pozycje[s.poz]
        val wPoz = strony.withIndex().filter { it.value.poz == s.poz }
        val nr = wPoz.indexOfFirst { it.index == cur } + 1
        val nPoz = zestaw.pozycje.size
        top.text = listOf(poz.czesc, Wystep.tytul(paczka, poz), "s. $nr/${wPoz.size}",
                          if (nPoz > 1) "${s.poz + 1}/$nPoz" else "").filter { it.isNotBlank() }.joinToString("  ·  ")
        when (s) {
            is Strona.Pdf -> {
                scroll.visibility = View.GONE
                zoom.visibility = View.VISIBLE
                val page = pdfy[s.doc].openPage(s.page)
                try {
                    // ostrość przy powiększeniu: dwa razy szerzej niż ekran, z limitem pamięci
                    val vw = zoom.width.coerceAtLeast(1)
                    val w = min(vw * 2, 3200).coerceAtLeast(1)
                    var h = (w.toFloat() * page.height / page.width).toInt().coerceAtLeast(1)
                    var ww = w
                    if (ww.toLong() * h > 10_000_000L) {
                        val f = Math.sqrt(10_000_000.0 / (ww.toLong() * h))
                        ww = (ww * f).toInt().coerceAtLeast(1)
                        h = (h * f).toInt().coerceAtLeast(1)
                    }
                    val b = Bitmap.createBitmap(ww, h, Bitmap.Config.ARGB_8888)
                    b.eraseColor(Color.WHITE)
                    page.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    zoom.setPage(b, Ustawienia.dopasowanie(this) != "strona", odDolu)
                    bmp?.recycle()
                    bmp = b
                } finally {
                    page.close()
                }
            }
            is Strona.Tekst -> {
                zoom.visibility = View.GONE
                scroll.visibility = View.VISIBLE
                text.text = sformatuj(s.mat)
                scroll.post { scroll.scrollTo(0, if (odDolu) text.height else 0) }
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
        val gl = Ustawienia.glosnosc(this)
        when (keyCode) {
            KeyEvent.KEYCODE_PAGE_DOWN, KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_SPACE,
            KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_MEDIA_NEXT, KeyEvent.KEYCODE_N -> { idz(1); return true }
            KeyEvent.KEYCODE_PAGE_UP, KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DEL,
            KeyEvent.KEYCODE_MEDIA_PREVIOUS, KeyEvent.KEYCODE_P -> { idz(-1); return true }
            KeyEvent.KEYCODE_VOLUME_DOWN -> if (gl) { idz(1); return true }
            KeyEvent.KEYCODE_VOLUME_UP -> if (gl) { idz(-1); return true }
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        zoom.post { if (gotowe) pokaz(false) }          // obrót ekranu – strona na nowo w nowym rozmiarze
    }

    override fun onResume() {
        super.onResume()
        if (::text.isInitialized) text.textSize = Ustawienia.tekst(this) + 2f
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
            val c: WindowInsetsController? = window.insetsController
            c?.hide(WindowInsets.Type.systemBars())
            c?.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        } else {
            window.decorView.systemUiVisibility = (View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE)
        }
    }

    override fun onDestroy() {
        pdfy.forEach { runCatching { it.close() } }
        fds.forEach { runCatching { it.close() } }
        zoom.setPage(null, true)
        bmp?.recycle()
        if (::paczka.isInitialized) paczka.close()
        super.onDestroy()
    }
}
