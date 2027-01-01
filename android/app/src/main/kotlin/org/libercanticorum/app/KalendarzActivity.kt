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
            for (f in bib.paczki()) {
                runCatching {
                    Paczka(f).use { p ->
                        p.zestawy.forEachIndexed { i, z ->
                            if (seen.add(z.nazwa + "|" + z.data)) {   // ten sam występ w paczce bazy i paczce na występ – raz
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
            val r = rows[pos] as? Wyst ?: return@setOnItemClickListener
            startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", r.plik.absolutePath).putExtra("zestaw", r.zestaw))
        }
        setContentView(list)
    }
}
