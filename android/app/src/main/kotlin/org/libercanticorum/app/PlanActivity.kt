// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Intent
import android.graphics.Typeface
import android.os.Bundle
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.RelativeSizeSpan
import android.text.style.StyleSpan
import android.view.Menu
import android.view.MenuItem
import android.widget.ScrollView
import android.widget.TextView
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Teksty
import org.libercanticorum.core.Wystep
import org.libercanticorum.core.Zestaw
import java.io.File

/** Plan występu do czytania: części, pieśni z uwagami, tekst dnia, fragmenty i (opcjonalnie) teksty pieśni. */
class PlanActivity : BazaActivity() {
    private lateinit var paczka: Paczka
    private lateinit var zestaw: Zestaw
    private lateinit var tv: TextView
    private var zTekstami = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val path = intent.getStringExtra("paczka") ?: return finish()
        paczka = try { Paczka(File(path)) } catch (e: Exception) { toastFinish(e.message); return }
        zestaw = paczka.zestawy.getOrNull(intent.getIntExtra("zestaw", 0)) ?: paczka.wszystkie()
        title = "Plan: ${zestaw.nazwa}"
        tv = TextView(this).apply {
            setPadding(dp(context, 20), dp(context, 16), dp(context, 20), dp(context, 48))
            setTextColor(kolor(com.google.android.material.R.attr.colorOnSurface))
            setLineSpacing(0f, 1.1f)
            setTextIsSelectable(true)
        }
        setContentView(ScrollView(this).apply { addView(tv) })
        rysuj()
    }

    private fun rysuj() {
        tv.textSize = Ustawienia.tekst(this)
        val sb = SpannableStringBuilder()
        fun span(t: String, vararg what: Any) {
            val a = sb.length
            sb.append(t)
            what.forEach { sb.setSpan(it, a, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE) }
        }
        val szary = kolor(com.google.android.material.R.attr.colorOnSurfaceVariant)
        val akcent = kolor(com.google.android.material.R.attr.colorPrimary)
        span(zestaw.nazwa + "\n", StyleSpan(Typeface.BOLD), RelativeSizeSpan(1.2f))
        if (zestaw.data.isNotBlank()) span(zestaw.data + "\n", ForegroundColorSpan(szary))
        var last = ""
        var n = 0
        for (p in zestaw.pozycje) {
            if (p.czesc.isNotBlank() && p.czesc != last) span("\n" + p.czesc.uppercase() + "\n", StyleSpan(Typeface.BOLD), ForegroundColorSpan(akcent), RelativeSizeSpan(0.85f))
            last = p.czesc
            val f = p.fragment
            if (f != null && p.piesn == null) {
                span(f.label() + "\n", StyleSpan(Typeface.BOLD_ITALIC))
                sb.append(Teksty.plain(f.tekst).trim() + "\n")
                continue
            }
            n++
            span("$n. " + Wystep.tytul(paczka, p) + "\n", StyleSpan(Typeface.BOLD))
            if (p.opis().isNotBlank()) span(p.opis() + "\n", ForegroundColorSpan(szary))
            p.dzien?.let { d ->
                span("📜 " + d.tytul + "\n", StyleSpan(Typeface.ITALIC))
                for (b in Teksty.tekstDnia(d, paczka.songs[p.piesn!!].title).drop(1)) {
                    if (b.etykieta.isNotBlank()) span(b.etykieta + " ", StyleSpan(Typeface.BOLD))
                    if (b.refren) span(b.wiersze.joinToString("\n") + "\n", StyleSpan(Typeface.ITALIC)) else sb.append(b.wiersze.joinToString("\n") + "\n")
                }
            }
            p.fragmenty.forEach { fr ->
                span(fr.label() + ": ", StyleSpan(Typeface.BOLD))
                sb.append(Teksty.plain(fr.tekst).trim() + "\n")
            }
            if (zTekstami && p.dzien == null) {
                paczka.songs.getOrNull(p.piesn ?: -1)?.let { s ->
                    for (b in Teksty.piesn(s)) {
                        if (b.etykieta.isNotBlank()) span(b.etykieta + " ", StyleSpan(Typeface.BOLD))
                        if (b.refren) span(b.wiersze.joinToString("\n") + "\n", StyleSpan(Typeface.ITALIC)) else sb.append(b.wiersze.joinToString("\n") + "\n")
                    }
                }
            }
        }
        tv.text = sb
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "Teksty pieśni: pokaż / schowaj")
        menu.add(0, 2, 1, "Tekst większy")
        menu.add(0, 3, 2, "Tekst mniejszy")
        menu.add(0, 4, 3, "▶ Występ – nuty")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            1 -> { zTekstami = !zTekstami; rysuj() }
            2 -> { Ustawienia.setTekst(this, Ustawienia.tekst(this) + 2f); rysuj() }
            3 -> { Ustawienia.setTekst(this, Ustawienia.tekst(this) - 2f); rysuj() }
            4 -> startActivity(Intent(this, WystepActivity::class.java).putExtra("paczka", paczka.file.absolutePath)
                .putExtra("zestaw", intent.getIntExtra("zestaw", 0)))
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }

    override fun onDestroy() {
        if (::paczka.isInitialized) paczka.close()
        super.onDestroy()
    }
}
