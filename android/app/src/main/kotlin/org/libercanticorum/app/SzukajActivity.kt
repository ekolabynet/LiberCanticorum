// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.LinearLayout
import android.widget.Toast
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Piesn
import org.libercanticorum.core.Szukaj
import java.io.File

/**
 * Wyszukiwanie pieśni w bazie i w „Pobranych na telefonie” – po tytule i słowach, bez polskich znaków.
 * Tryby (kafle): „teksty”, „nuty” (tylko z nutami), „proba” (tylko z MIDI albo nagraniami).
 * Dotknięcie pieśni – okno pieśni (stamtąd nuty, odsłuch, tekst, MuseScore).
 */
class SzukajActivity : BazaActivity() {
    private val paczki = ArrayList<Paczka>()
    private val indeksy = ArrayList<Pair<Paczka, Szukaj.Indeks>>()
    private var wyniki: List<Pair<Paczka, Piesn>> = emptyList()
    private lateinit var adapter: BaseAdapter
    private var zapytanie = ""
    private var tryb = "teksty"
    private val filtry = HashSet<String>()          // materiały (wszystkie muszą być) i „tag:…” (którykolwiek)
    private val prefs by lazy { getSharedPreferences("szukaj", android.content.Context.MODE_PRIVATE) }

    private val MATERIALY = listOf(
        "xml" to "🎼 Nuty z akordami (MusicXML, z MuseScore)", "pdf" to "📄 Nuty PDF", "midi" to "🎹 MIDI (nauka głosów)",
        "nagrania" to "🎧 Nagrania", "tekst" to "📝 Z tekstem", "pobrane" to "📥 Pobrane na telefonie",
    )

    private fun tagi(s: Piesn) = s.tagi.split(',', ';', '\n').map { it.trim() }.filter { it.isNotEmpty() }

    private fun pasuje(p: Paczka, s: Piesn): Boolean {
        for (f in filtry) when (f) {
            "xml" -> if (s.musicxml().isEmpty()) return false
            "pdf" -> if (s.nuty().isEmpty()) return false
            "midi" -> if (s.midi().isEmpty()) return false
            "nagrania" -> if (s.nagrania().isEmpty()) return false
            "tekst" -> if (s.refren.isBlank() && s.zwrotki.isBlank()) return false
            "pobrane" -> if (p.rodzaj != "moje") return false
        }
        val wybraneTagi = filtry.filter { it.startsWith("tag:") }.map { it.removePrefix("tag:") }
        return wybraneTagi.isEmpty() || tagi(s).any { it in wybraneTagi }
    }

    /** Okno filtrów: materiały pieśni i tagi z bazy; zapamiętane dla tego kafla. */
    private fun oknoFiltrow() {
        val wszystkieTagi = paczki.flatMap { p -> p.songs.flatMap { tagi(it) } }.groupingBy { it }.eachCount()
            .entries.sortedByDescending { it.value }.take(60).map { it.key }
        val pozycje = MATERIALY + wszystkieTagi.map { "tag:$it" to "🏷 $it" }
        val zazn = BooleanArray(pozycje.size) { pozycje[it].first in filtry }
        MaterialAlertDialogBuilder(this).setTitle("Filtry")
            .setMultiChoiceItems(pozycje.map { it.second }.toTypedArray(), zazn) { _, i, c -> zazn[i] = c }
            .setPositiveButton("Pokaż") { _, _ ->
                filtry.clear(); pozycje.forEachIndexed { i, (k, _) -> if (zazn[i]) filtry += k }
                zapiszFiltry(); szukaj(zapytanie)
            }
            .setNeutralButton("Wyczyść") { _, _ -> filtry.clear(); zapiszFiltry(); szukaj(zapytanie) }
            .setNegativeButton("Anuluj", null).show()
    }

    private fun zapiszFiltry() { prefs.edit().putStringSet("filtry:$tryb", HashSet(filtry)).apply(); invalidateOptionsMenu() }

    companion object {
        /** Wyszukiwanie nut na musescore.com – link otwiera aplikacja MuseScore (jeśli go przejmuje) albo przeglądarka.
         *  Nasza aplikacja nie łączy się z internetem: tylko przekazuje link systemowi. Pobrany plik otwórz potem
         *  w Liber Canticorum – dołączy się do tej pieśni. */
        const val MUSESCORE_SZUKAJ = "https://musescore.com/sheetmusic?text="

        fun szukajWMuseScore(a: Activity, co: String) {
            if (co.isBlank()) {
                Toast.makeText(a, "Wpisz, czego szukać.", Toast.LENGTH_SHORT).show()
                return
            }
            Ustawienia.setCelMuseScore(a, co.trim())
            val uri = Uri.parse(MUSESCORE_SZUKAJ + Uri.encode(co.trim()))
            try {
                a.startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
                Toast.makeText(a, "Pobrany plik otwórz w Liber Canticorum – dołączy się do „${co.trim()}”.", Toast.LENGTH_LONG).show()
            } catch (e: ActivityNotFoundException) {
                Toast.makeText(a, "Brak aplikacji, która otworzy link MuseScore.", Toast.LENGTH_LONG).show()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val path = intent.getStringExtra("paczka") ?: return finish()
        tryb = intent.getStringExtra("tryb") ?: "teksty"
        filtry += prefs.getStringSet("filtry:$tryb", emptySet()).orEmpty()
        val bib = Biblioteka(this)
        for (f in listOf(File(path), bib.moje).distinct().filter { it.exists() }) {
            runCatching { Paczka(f) }.onSuccess { p -> paczki += p; indeksy += p to Szukaj.Indeks(p.songs) }
        }
        if (paczki.isEmpty()) return toastFinish("Nie można otworzyć paczki.")
        title = when (tryb) { "nuty" -> "Nuty"; "proba" -> "Próba – odsłuch"; else -> "Teksty pieśni" }
        val pole = TextInputLayout(this).apply {
            hint = "Szukaj: tytuł albo słowa"
            helperText = "Bez polskich znaków też: „zdrowas badz”."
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
            override fun getItemId(position: Int) = position.toLong()
            override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View {
                val (p, s) = wyniki[position]
                val opis = listOf(if (p.rodzaj == "moje") "📥 pobrane" else "", if (s.musicxml().isNotEmpty()) "🎼 nuty z akordami" else if (s.nuty().isNotEmpty()) "🎼 nuty" else "bez nut",
                                  if (s.midi().isNotEmpty()) "🎹 MIDI" else "", if (s.nagrania().isNotEmpty()) "🎧 nagrania" else "",
                                  s.zrodlo).filter { it.isNotBlank() }
                return karta(s.title, opis.joinToString(" · "))
            }
        }
        list.adapter = adapter
        list.setOnItemClickListener { _, _, pos, _ ->
            val (p, s) = wyniki[pos]
            startActivity(Intent(this, PiesnActivity::class.java).putExtra("paczka", p.file.absolutePath).putExtra("piesn", s.index))
        }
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

    private fun szukaj(t: String) {
        zapytanie = t
        wyniki = indeksy.flatMap { (p, ix) -> ix.szukaj(t).map { p to it } }.filter { (p, s) ->
            when (tryb) {
                "nuty" -> s.nuty().isNotEmpty() || s.musicxml().isNotEmpty()
                "proba" -> s.midi().isNotEmpty() || s.nagrania().isNotEmpty() || s.musicxml().isNotEmpty()
                else -> true
            } && pasuje(p, s)
        }
        supportActionBar?.subtitle = "${wyniki.size} pieśni" + if (filtry.isNotEmpty()) " · filtry: ${filtry.size}" else ""
        adapter.notifyDataSetChanged()
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 2, 0, if (filtry.isEmpty()) "Filtry" else "Filtry (${filtry.size})").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        menu.add(0, 1, 1, "Szukaj w MuseScore").setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        if (item.itemId == 1) { szukajWMuseScore(this, zapytanie); return true }
        if (item.itemId == 2) { oknoFiltrow(); return true }
        return super.onOptionsItemSelected(item)
    }

    override fun onDestroy() {
        paczki.forEach { runCatching { it.close() } }
        super.onDestroy()
    }
}
