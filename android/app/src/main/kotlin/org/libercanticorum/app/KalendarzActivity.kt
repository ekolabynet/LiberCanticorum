// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Intent
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import org.libercanticorum.core.Paczka
import java.io.File
import java.time.LocalDate

/** Kalendarz: występy ze wszystkich paczek według daty – najpierw najbliższe, potem minione. */
class KalendarzActivity : BazaActivity() {
    data class Wyst(val plik: File, val zestaw: Int, val nazwa: String, val data: String, val piesni: Int, val minal: Boolean, val opis: String = "")

    companion object {
        /** Występy (zestawy z datą albo bez) ze wszystkich paczek: najpierw nadchodzące (od najbliższego), potem minione. */
        fun wystepy(bib: Biblioteka, c: android.content.Context? = null): List<Wyst> {
            val dzis = LocalDate.now().toString()
            val all = ArrayList<Wyst>()
            val seen = HashSet<String>()
            // występy zmienione w telefonie zastępują swoje oryginały z paczek
            val ukryte = HashSet<String>()
            for (f in bib.paczki()) runCatching { Paczka(f).use { p -> (p.lokalny["zrodlo"] as? String)?.takeIf { it.isNotBlank() }?.let { ukryte += it } } }
            for (f in bib.paczki()) {
                runCatching {
                    Paczka(f).use { p ->
                        p.zestawy.forEachIndexed { i, z ->
                            val klucz = z.nazwa + "|" + z.data
                            if (p.lokalny["id"] == null && klucz in ukryte) return@forEachIndexed
                            if (seen.add(klucz)) {   // ten sam występ w paczce bazy i paczce na występ – raz
                                val d = c?.let { DaneWystepu.dla(it, z) }
                                val data = d?.data ?: z.data
                                all += Wyst(f, i, z.nazwa, data, z.liczbaPiesni, data.isNotBlank() && data < dzis, d?.let { DaneWystepu.opis(it) } ?: z.data)
                            }
                        }
                    }
                }
            }
            val przyszle = all.filter { !it.minal }.sortedBy { it.data.ifBlank { "9999" } }
            val minione = all.filter { it.minal }.sortedByDescending { it.data }
            return przyszle + minione
        }
    }

    private var rows: List<Any> = emptyList()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "Kalendarz"
        val w = wystepy(Biblioteka(this), this)
        val przyszle = w.filter { !it.minal }
        val minione = w.filter { it.minal }
        rows = buildList {
            if (przyszle.isNotEmpty()) { add("Najbliższe"); addAll(przyszle) }
            if (minione.isNotEmpty()) { add("Minione"); addAll(minione) }
            if (isEmpty()) add("Nie ma jeszcze żadnych występów – wczytaj paczkę na występ albo całą bazę.")
        }
        val list = lista()
        list.adapter = object : BaseAdapter() {
            override fun getCount() = rows.size
            override fun getItem(position: Int) = rows[position]
            override fun getItemId(position: Int) = position.toLong()
            override fun isEnabled(position: Int) = rows[position] is Wyst
            override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View = when (val r = rows[position]) {
                is Wyst -> karta(r.nazwa, listOf(r.opis.ifBlank { "bez daty – dopisz w zestawie" }, "${r.piesni} pieśni").joinToString(" · "))
                else -> karta(r.toString(), "", naglowek = true)
            }
        }
        list.setOnItemClickListener { _, _, pos, _ ->
            val r = rows.getOrNull(pos - list.headerViewsCount) as? Wyst ?: return@setOnItemClickListener
            startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", r.plik.absolutePath).putExtra("zestaw", r.zestaw))
        }
        list.addHeaderView(android.widget.FrameLayout(this).apply {
            setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 4))
            addView(przycisk("➕  Nowy występ", "wypelniony") { nowy() }, android.widget.FrameLayout.LayoutParams(-1, -2))
        }, null, false)
        setContentView(list)
    }

    /** Nowy występ ułożony w telefonie: nazwa i dane, potem pieśni. */
    private fun nowy() {
        DaneWystepu.okno(this, "", DaneWystepu.Dane(LocalDate.now().toString(), "", ""), { n, d ->
            val w = MojeWystepy.nowy(n?.ifBlank { null } ?: "Występ ${d.data}", d.data).apply { godzina = d.godzina; miejsce = d.miejsce }
            runCatching { MojeWystepy.zapisz(this, w) }
            EdycjaActivity.otworz(this, w.id)
            finish()
        })
    }
}
