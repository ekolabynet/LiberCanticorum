// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Intent
import android.os.Bundle
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.FrameLayout
import android.widget.LinearLayout
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import org.libercanticorum.core.Material
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Wystep
import org.libercanticorum.core.Zestaw
import java.io.File

/** Zestaw (występ) w kolejności: części, pieśni z uwagami, fragmenty tekstowe. Dotknięcie pieśni – nuty od niej. */
class ZestawActivity : BazaActivity() {
    private lateinit var paczka: Paczka
    private lateinit var zestaw: Zestaw
    private val rows = ArrayList<Pair<String, Int>>()     // (nagłówek części, -1) albo ("", numer pozycji)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val path = intent.getStringExtra("paczka") ?: return finish()
        paczka = try { Paczka(File(path)) } catch (e: Exception) { toastFinish(e.message); return }
        zestaw = paczka.zestawy.getOrNull(intent.getIntExtra("zestaw", 0)) ?: paczka.wszystkie()
        title = zestaw.nazwa
        val prawdziwy = paczka.zestawy.getOrNull(intent.getIntExtra("zestaw", 0)) != null
        fun podtytul() { supportActionBar?.subtitle = listOf(DaneWystepu.opis(DaneWystepu.dla(this, zestaw)), "${zestaw.liczbaPiesni} pieśni").filter { it.isNotBlank() }.joinToString(" · ") }
        podtytul()
        var last = ""
        zestaw.pozycje.forEachIndexed { i, p ->
            if (p.czesc.isNotBlank() && p.czesc != last) rows += p.czesc to -1
            last = p.czesc
            rows += "" to i
        }
        val list = lista()
        val start = FrameLayout(this).apply {
            setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 4))
            addView(przycisk("▶  Nuty od pierwszej pieśni") { wystep(0) }, FrameLayout.LayoutParams(-1, -2))
        }
        list.addHeaderView(start, null, false)
        val lokalnyId = paczka.lokalny["id"] as? String
        if (prawdziwy) {                                 // zmiana występu w telefonie (próba, bez komputera)
            list.addHeaderView(FrameLayout(this).apply {
                setPadding(dp(context, 16), 0, dp(context, 16), dp(context, 4))
                addView(LinearLayout(context).apply {
                    addView(przycisk("➕  Dodaj do tego występu", "tonalny") { dodajDoWystepu() }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(context, 6) })
                    addView(przycisk("✎  Zmień", "obrys") { zmien() }, LinearLayout.LayoutParams(-2, -2))
                }, FrameLayout.LayoutParams(-1, -2))
            }, null, false)
        }
        if (prawdziwy && lokalnyId == null) {           // dane występu: dopisz, gdy brakuje; popraw w każdej chwili
            val btn = przycisk("", "tonalny") { }
            fun napis() { btn.text = if (DaneWystepu.brakuje(DaneWystepu.dla(this, zestaw))) "➕  Dodaj dane występu (data, godzina, miejsce)" else "✎  Dane występu" }
            btn.setOnClickListener { DaneWystepu.edytuj(this, zestaw) { napis(); podtytul() } }
            napis()
            list.addHeaderView(FrameLayout(this).apply {
                setPadding(dp(context, 16), 0, dp(context, 16), dp(context, 4))
                addView(btn, FrameLayout.LayoutParams(-1, -2))
            }, null, false)
        }
        list.addHeaderView(tekst("Dotknij pieśni – okno pieśni (nuty od niej, odsłuch, tekst).",
            com.google.android.material.R.style.TextAppearance_Material3_BodySmall,
            com.google.android.material.R.attr.colorOnSurfaceVariant).apply {
            setPadding(dp(context, 20), 0, dp(context, 20), dp(context, 4))
        }, null, false)
        list.adapter = Adapter()
        list.setOnItemClickListener { _, _, pos, _ ->
            val (_, i) = rows.getOrNull(pos - list.headerViewsCount) ?: return@setOnItemClickListener
            if (i < 0) return@setOnItemClickListener
            val poz = zestaw.pozycje[i]
            val f = poz.fragment
            if (f != null && poz.piesn == null) {
                MaterialAlertDialogBuilder(this).setTitle(f.label()).setMessage(org.libercanticorum.core.Teksty.plain(f.tekst))
                    .setPositiveButton("OK", null).show()
            } else ProbaActivity.zZestawu(this, paczka.file, intent.getIntExtra("zestaw", 0), i)
        }
        setContentView(list)
    }

    /** Nuty zestawu od pierwszej pieśni – w oknie nut (organista, chórzysta, dyrygent), ◀ ▶ między pieśniami. */
    private fun wystep(@Suppress("UNUSED_PARAMETER") i: Int) = ProbaActivity.odPoczatku(this, paczka.file, intent.getIntExtra("zestaw", 0))

    /** Występ zmieniony w telefonie – od razu do edycji; z paczki z komputera – najpierw kopia w telefonie. */
    /** Dodanie do tego występu: pieśń z bazy i paczek, plik z telefonu (MusicXML, PDF, MIDI, paczka) albo występ z paczki. */
    private fun dodajDoWystepu() {
        val opcje = listOf("piesn" to "Pieśń z bazy i paczek w telefonie", "plik" to "Plik z telefonu (MusicXML, PDF, MIDI, paczka)",
            "paczka" to "Z paczki w telefonie (cały występ albo pieśń)")
        MaterialAlertDialogBuilder(this).setTitle("Dodaj do tego występu").setItems(opcje.map { it.second }.toTypedArray()) { _, k -> zmien(opcje[k].first) }.show()
    }

    private fun zmien(dodaj: String? = null) {
        val id = paczka.lokalny["id"] as? String
        if (id != null && MojeWystepy.wczytaj(this, id) != null) { EdycjaActivity.otworz(this, id, dodaj); finish(); return }
        val zi = intent.getIntExtra("zestaw", 0)
        if (paczka.zestawy.getOrNull(zi) == null) return
        runCatching {
            val w = MojeWystepy.zZestawu(paczka, zi)
            MojeWystepy.zapisz(this, w)
            EdycjaActivity.otworz(this, w.id, dodaj)
            finish()
        }.onFailure { e -> MaterialAlertDialogBuilder(this).setTitle("Nie udało się").setMessage(e.message).setPositiveButton("OK", null).show() }
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "▶ Nuty").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        menu.add(0, 2, 1, "📄 Plan").setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
        menu.add(0, 4, 2, "✎ Zmień występ")
        if (paczka.lokalny["id"] != null) menu.add(0, 5, 3, "Wyślij do komputera")
        menu.add(0, 3, 4, "Ustawienia")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            1 -> wystep(0)
            2 -> startActivity(Intent(this, PlanActivity::class.java).putExtra("paczka", paczka.file.absolutePath)
                .putExtra("zestaw", intent.getIntExtra("zestaw", 0)))
            3 -> startActivity(Intent(this, UstawieniaActivity::class.java))
            4 -> zmien()
            5 -> EdycjaActivity.wyslij(this, paczka.file, zestaw.nazwa)
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }

    override fun onDestroy() {
        if (::paczka.isInitialized) paczka.close()
        super.onDestroy()
    }

    private inner class Adapter : BaseAdapter() {
        override fun getCount() = rows.size
        override fun getItem(position: Int) = rows[position]
        override fun getItemId(position: Int) = position.toLong()
        override fun isEnabled(position: Int) = rows[position].second >= 0
        override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View {
            val (czesc, i) = rows[position]
            if (i < 0) return karta(czesc, "", naglowek = true)
            val poz = zestaw.pozycje[i]
            val mats = Wystep.materialy(paczka, poz)
            val znaki = buildList {
                if (poz.dzien != null) add("📜 ${poz.dzien!!.tytul}")
                poz.fragmenty.forEach { add(it.label()) }
                if (poz.piesn != null && mats.none { it is Material.Nuty }) add("bez nut")
                if (poz.opis().isNotBlank()) add(poz.opis())
            }.joinToString(" · ")
            val opis = if (poz.fragment != null && poz.piesn == null)
                org.libercanticorum.core.Teksty.plain(poz.fragment!!.tekst).replace('\n', ' ').take(120) else znaki
            return karta(Wystep.tytul(paczka, poz), opis, kursywa = poz.piesn == null)
        }
    }
}

