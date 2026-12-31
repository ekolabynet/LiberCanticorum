// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.Button
import android.widget.ListView
import org.libercanticorum.core.Material
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Wystep
import org.libercanticorum.core.Zestaw
import java.io.File

/** Zestaw (występ) w kolejności: części, pieśni z uwagami, fragmenty tekstowe. Dotknięcie pieśni – nuty od niej. */
class ZestawActivity : Activity() {
    private lateinit var paczka: Paczka
    private lateinit var zestaw: Zestaw
    private val rows = ArrayList<Pair<String, Int>>()     // (nagłówek części, -1) albo ("", numer pozycji)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val path = intent.getStringExtra("paczka") ?: return finish()
        paczka = try { Paczka(File(path)) } catch (e: Exception) { toastFinish(e.message); return }
        zestaw = paczka.zestawy.getOrNull(intent.getIntExtra("zestaw", 0)) ?: paczka.wszystkie()
        title = zestaw.nazwa
        actionBar?.subtitle = listOf(zestaw.data, "${zestaw.liczbaPiesni} pieśni").filter { it.isNotBlank() }.joinToString(" · ")
        var last = ""
        zestaw.pozycje.forEachIndexed { i, p ->
            if (p.czesc.isNotBlank() && p.czesc != last) rows += p.czesc to -1
            last = p.czesc
            rows += "" to i
        }
        val list = ListView(this)
        val start = Button(this).apply {
            text = "▶  Występ od początku – nuty na cały ekran"
            textSize = 18f
            setOnClickListener { wystep(0) }
        }
        list.addHeaderView(start, null, false)
        list.adapter = Adapter()
        list.setOnItemClickListener { _, _, pos, _ ->
            val (_, i) = rows.getOrNull(pos - list.headerViewsCount) ?: return@setOnItemClickListener
            if (i < 0) return@setOnItemClickListener
            val poz = zestaw.pozycje[i]
            val f = poz.fragment
            if (f != null && poz.piesn == null) {
                AlertDialog.Builder(this).setTitle(f.label()).setMessage(org.libercanticorum.core.Teksty.plain(f.tekst))
                    .setPositiveButton("OK", null).setNeutralButton("Pokaż w występie") { _, _ -> wystep(i) }.show()
            } else wystep(i)
        }
        setContentView(list)
    }

    private fun wystep(i: Int) {
        startActivity(Intent(this, WystepActivity::class.java).putExtra("paczka", paczka.file.absolutePath)
            .putExtra("zestaw", intent.getIntExtra("zestaw", 0)).putExtra("start", i))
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
            if (i < 0) return dwuwiersz(this@ZestawActivity, czesc, "", naglowek = true)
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
            return dwuwiersz(this@ZestawActivity, Wystep.tytul(paczka, poz), opis, kursywa = poz.piesn == null)
        }
    }
}

fun Activity.toastFinish(msg: String?) {
    android.widget.Toast.makeText(this, msg ?: "Błąd", android.widget.Toast.LENGTH_LONG).show()
    finish()
}
