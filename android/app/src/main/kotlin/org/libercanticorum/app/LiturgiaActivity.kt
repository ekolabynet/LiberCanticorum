// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import android.content.Intent
import android.graphics.Typeface
import android.os.Bundle
import android.view.Gravity
import android.view.Menu
import android.view.MenuItem
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.libercanticorum.core.Liturgia
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Piesn
import org.libercanticorum.core.Szukaj
import java.io.File
import java.time.LocalDate
import com.google.android.material.R as MR

/**
 * Dzień liturgiczny: okres i rok (liczone w telefonie), teksty liturgii z paczek z komputera (antyfony, czytania,
 * psalm z refrenem, aklamacja, Ewangelia), występy tego dnia i pieśni dobrane do okresu i słów liturgii.
 */
class LiturgiaActivity : BazaActivity() {
    private var dzien: LocalDate = LocalDate.now()
    private lateinit var l: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        dzien = runCatching { LocalDate.parse(intent.getStringExtra("data")) }.getOrDefault(LocalDate.now())
        l = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 16), dp(context, 8), dp(context, 16), dp(context, 24)) }
        setContentView(ScrollView(this).apply { addView(l) })
        rysuj()
    }

    private fun rysuj() {
        l.removeAllViews()
        val dz = Liturgia.dzien(dzien)
        val bib = Biblioteka(this)
        val paczki = (listOfNotNull(bib.baza()) + bib.paczki() + listOfNotNull(bib.moje.takeIf { it.exists() }))
            .distinct().filterNot { it.name.startsWith("moj-wystep-") }
        val teksty = paczki.firstNotNullOfOrNull { f -> runCatching { Paczka(f).use { it.liturgia[dzien.toString()] } }.getOrNull() }
        title = "Dzień liturgiczny"
        supportActionBar?.subtitle = DaneWystepu.opis(DaneWystepu.Dane(dzien.toString(), "", ""))

        l.addView(karta(teksty?.dzien?.ifBlank { null } ?: dz.okres,
            listOfNotNull(dz.opis, teksty?.kolor?.ifBlank { null }?.let { "kolor szat: $it" }).joinToString(" · ")))

        // teksty liturgii
        if (teksty == null || teksty.sekcje.isEmpty()) {
            l.addView(tekst("Teksty liturgii tego dnia przychodzą z programu na komputerze: tam „Liturgia dnia” → pobierz, " +
                "potem „📱 Paczka na telefon” albo „📱 Cała baza na telefon” (dni od tygodnia wstecz do dwóch miesięcy naprzód).",
                MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant).apply { setPadding(0, dp(context, 12), 0, dp(context, 4)) })
        } else teksty.sekcje.forEach { s ->
            l.addView(naglowek(s.naglowek.ifBlank { s.klucz } + if (s.sigla.isNotBlank()) " · ${s.sigla}" else ""))
            if (s.refren.isNotBlank()) l.addView(tekst("Refren: " + s.refren, MR.style.TextAppearance_Material3_TitleSmall, MR.attr.colorPrimary)
                .apply { setTypeface(typeface, Typeface.BOLD_ITALIC); setPadding(0, 0, 0, dp(context, 4)) })
            val t = tekst(s.tekst, MR.style.TextAppearance_Material3_BodyMedium).apply { maxLines = 6; setTextIsSelectable(false) }
            t.setOnClickListener { t.maxLines = if (t.maxLines == 6) Int.MAX_VALUE else 6 }
            t.contentDescription = s.naglowek + ". " + s.tekst.take(200) + " – dotknij, aby rozwinąć"
            l.addView(t)
        }
        teksty?.zrodlo?.ifBlank { null }?.let { l.addView(tekst("Źródło tekstów: $it", MR.style.TextAppearance_Material3_LabelSmall, MR.attr.colorOnSurfaceVariant)) }

        // występy tego dnia
        val wyst = runCatching { KalendarzActivity.wystepy(bib, this) }.getOrDefault(emptyList()).filter { it.data == dzien.toString() }
        if (wyst.isNotEmpty()) {
            l.addView(naglowek("Występy tego dnia"))
            wyst.forEach { w ->
                l.addView(karta(w.nazwa, w.opis).apply { setOnClickListener {
                    startActivity(Intent(this@LiturgiaActivity, ZestawActivity::class.java).putExtra("paczka", w.plik.absolutePath).putExtra("zestaw", w.zestaw)) } })
            }
        }

        // propozycje pieśni (w tle – duża baza)
        l.addView(naglowek("Pieśni na ten dzień"))
        val miejsce = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        l.addView(miejsce)
        miejsce.addView(tekst("Dobieram pieśni…", MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
        val dla = dzien
        Thread {
            val wszystkie = LinkedHashMap<String, Triple<File, Piesn, Unit>>()
            for (f in paczki) runCatching { Paczka(f).use { p -> p.songs.forEach { s -> wszystkie.putIfAbsent(Szukaj.fold(s.title), Triple(f, s, Unit)) } } }
            val lista = wszystkie.values.toList()
            val wyn = Liturgia.propozycje(lista.map { it.second }, teksty, dz.kategoria, 30)
            val plikDla = lista.associate { it.second to it.first }
            runOnUiThread {
                if (isDestroyed || dla != dzien) return@runOnUiThread
                miejsce.removeAllViews()
                if (wyn.isEmpty()) miejsce.addView(tekst("Brak propozycji – w bazie nie ma pieśni z kategorii „${dz.kategoria}” ani pasujących do tekstów dnia.",
                    MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
                wyn.forEach { (s, _) ->
                    val f = plikDla[s] ?: return@forEach
                    miejsce.addView(LinearLayout(this).apply {
                        gravity = Gravity.CENTER_VERTICAL
                        addView(karta(s.title, s.kategoria).apply { setOnClickListener { ProbaActivity.piesn(this@LiturgiaActivity, f, s.index) } },
                            LinearLayout.LayoutParams(0, -2, 1f))
                        addView(przycisk("＋", "tekst") { DoWystepu.piesn(this@LiturgiaActivity, f, s.index, s.title) }
                            .apply { contentDescription = "Dodaj do występu: ${s.title}"; minWidth = dp(context, 44); minimumWidth = minWidth })
                    })
                }
            }
        }.start()
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "◀").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        menu.add(0, 2, 1, "▶").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        menu.add(0, 3, 2, "Wybierz dzień…")
        menu.add(0, 4, 3, "Dziś")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            1 -> { dzien = dzien.minusDays(1); rysuj() }
            2 -> { dzien = dzien.plusDays(1); rysuj() }
            3 -> android.app.DatePickerDialog(this, { _, y, m, d -> dzien = LocalDate.of(y, m + 1, d); rysuj() },
                dzien.year, dzien.monthValue - 1, dzien.dayOfMonth).show()
            4 -> { dzien = LocalDate.now(); rysuj() }
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }

    companion object {
        fun otworz(c: Context, d: LocalDate) = c.startActivity(Intent(c, LiturgiaActivity::class.java).putExtra("data", d.toString()))
    }
}
