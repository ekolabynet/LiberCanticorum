// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.Menu
import android.view.MenuItem
import android.widget.Toast
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.LinearLayout
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Piesn
import org.libercanticorum.core.Szukaj
import java.io.File

/** Wszystkie pieśni z paczki (cała baza) – wyszukiwanie po tytule i słowach, bez polskich znaków. Organista. */
class SzukajActivity : BazaActivity() {
    private lateinit var paczka: Paczka
    private lateinit var indeks: Szukaj.Indeks
    private var wyniki: List<Piesn> = emptyList()
    private lateinit var adapter: BaseAdapter
    private var zapytanie = ""

    companion object {
        /** Wyszukiwanie nut na musescore.com – link otwiera aplikacja MuseScore (jeśli go przejmuje) albo przeglądarka.
         *  Nasza aplikacja nie łączy się z internetem: tylko przekazuje link systemowi. */
        const val MUSESCORE_SZUKAJ = "https://musescore.com/sheetmusic?text="

        fun szukajWMuseScore(a: Activity, co: String) {
            if (co.isBlank()) {
                Toast.makeText(a, "Wpisz, czego szukać.", Toast.LENGTH_SHORT).show()
                return
            }
            val uri = Uri.parse(MUSESCORE_SZUKAJ + Uri.encode(co.trim()))
            try {
                a.startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
            } catch (e: ActivityNotFoundException) {
                Toast.makeText(a, "Brak aplikacji, która otworzy link MuseScore.", Toast.LENGTH_LONG).show()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val path = intent.getStringExtra("paczka") ?: return finish()
        paczka = try { Paczka(File(path)) } catch (e: Exception) { toastFinish(e.message); return }
        indeks = Szukaj.Indeks(paczka.songs)
        title = "Wszystkie pieśni"
        val pole = TextInputLayout(this).apply {
            hint = "Szukaj: tytuł albo słowa"
            helperText = "Bez polskich znaków też: „zdrowas badz”. Przytrzymaj pieśń – szukaj jej w MuseScore."
            setStartIconDrawable(android.R.drawable.ic_menu_search)
        }
        val q = TextInputEditText(pole.context).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            setSingleLine()
        }
        pole.addView(q)
        val list = lista()
        adapter = object : BaseAdapter() {
            override fun getCount() = wyniki.size
            override fun getItem(position: Int) = wyniki[position]
            override fun getItemId(position: Int) = wyniki[position].index.toLong()
            override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View {
                val s = wyniki[position]
                val n = s.nuty().size
                val opis = listOf(if (n > 0) "🎼 nuty" else "bez nut", if (s.midi().isNotEmpty()) "🎹 MIDI" else "",
                                  if (s.nagrania().isNotEmpty()) "🎧 nagrania" else "", s.zrodlo).filter { it.isNotBlank() }
                return karta(s.title, opis.joinToString(" · "))
            }
        }
        list.adapter = adapter
        list.setOnItemClickListener { _, _, pos, _ ->
            startActivity(Intent(this, PiesnActivity::class.java).putExtra("paczka", path).putExtra("piesn", wyniki[pos].index))
        }
        list.setOnItemLongClickListener { _, _, pos, _ -> szukajWMuseScore(this, wyniki[pos].title); true }
        q.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun afterTextChanged(s: Editable?) = szukaj(s?.toString() ?: "")
        })
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, dp(context, 12), 0, 0)
        }
        root.addView(pole, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            setMargins(dp(this@SzukajActivity, 16), 0, dp(this@SzukajActivity, 16), dp(this@SzukajActivity, 4))
        })
        root.addView(list, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        szukaj("")
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "Szukaj w MuseScore").setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        if (item.itemId == 1) { szukajWMuseScore(this, zapytanie); return true }
        return super.onOptionsItemSelected(item)
    }

    private fun szukaj(t: String) {
        zapytanie = t
        wyniki = indeks.szukaj(t)
        supportActionBar?.subtitle = "${wyniki.size} z ${paczka.songs.size}"
        adapter.notifyDataSetChanged()
    }

    override fun onDestroy() {
        if (::paczka.isInitialized) paczka.close()
        super.onDestroy()
    }
}
