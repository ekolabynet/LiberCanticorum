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
    /** Wiersze listy: nagłówek grupy (tag) albo pieśń. */
    private sealed class Wiersz {
        class Grupa(val nazwa: String, val ile: Int, val zwinieta: Boolean, val klucz: String = nazwa, val poziom: Int = 0) : Wiersz()
        class Utwor(val p: Paczka, val s: Piesn, val inne: List<Pair<Paczka, Piesn>> = emptyList()) : Wiersz()
    }
    private var wiersze: List<Wiersz> = emptyList()
    private val zwiniete = HashSet<String>()
    private var rozwinieteDomyslnie = false
    private var grupuj = "kategorie"                  // kategorie (drzewo), tagi, spiewnik, alfabet
    private lateinit var adapter: BaseAdapter
    private var zapytanie = ""
    private var tryb = "teksty"
    private val filtry = HashSet<String>()          // materiały (wszystkie muszą być) i „tag:…” (którykolwiek)
    private val prefs by lazy { getSharedPreferences("szukaj", android.content.Context.MODE_PRIVATE) }

    private val MATERIALY = listOf(
        "xml" to "🎼 Nuty z akordami (MusicXML, z MuseScore)", "pdf" to "📄 Nuty PDF", "midi" to "🎹 MIDI (nauka głosów)",
        "nagrania" to "🎧 Nagrania", "tekst" to "📝 Z tekstem", "pobrane" to "📥 Pobrane na telefonie", "ulubione" to "★ Ulubione",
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
            "ulubione" -> if (!Ulubione.czy(this, s.title)) return false
        }
        val wybraneTagi = filtry.filter { it.startsWith("tag:") }.map { it.removePrefix("tag:") }
        return wybraneTagi.isEmpty() || (tagi(s) + s.kategoria).any { it in wybraneTagi }
    }

    /** Okno filtrów: materiały pieśni i tagi z bazy; zapamiętane dla tego kafla. */
    private fun oknoFiltrow() {
        val wszystkieTagi = paczki.flatMap { p -> p.songs.flatMap { tagi(it) + listOfNotNull(it.kategoria.ifBlank { null }) } }.groupingBy { it }.eachCount()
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
        intent.getStringExtra("kategoria")?.takeIf { it.isNotBlank() }?.let { filtry.removeAll { f -> f.startsWith("tag:") }; filtry += "tag:$it" }
        if (intent.getBooleanExtra("ulubione", false)) filtry += "ulubione"
        zwiniete += prefs.getStringSet("zwiniete", emptySet()).orEmpty()
        rozwinieteDomyslnie = prefs.getBoolean("rozwiniete", false)
        grupuj = prefs.getString("grupuj", "kategorie") ?: "kategorie"
        val bib = Biblioteka(this)
        // baza (albo wskazana paczka), pobrane i – jeśli włączone – utwory z zaimportowanych paczek (inne wersje, aranżacje)
        val tylkoTa = intent.getBooleanExtra("tylko", false)
        val zPaczek = !tylkoTa && prefs.getBoolean("z_paczek", true)
        title = when (tryb) { "nuty" -> "Nuty"; "proba" -> "Próba – odsłuch"; else -> "Utwory" }
        supportActionBar?.subtitle = "Wczytuję bazę i paczki…"
        // paczki wczytywane w tle – okno od razu reaguje; lista pojawia się po wczytaniu
        Thread {
            val dodatkowe = if (zPaczek) bib.paczki().filterNot { it.name.startsWith("moj-wystep-") } else emptyList()
            val wczytane = ArrayList<Pair<Paczka, Szukaj.Indeks>>()
            for (f in (listOf(File(path)) + dodatkowe + listOf(bib.moje)).distinct().filter { it.exists() }) {
                runCatching { Paczka(f) }.onSuccess { p -> wczytane += p to Szukaj.Indeks(p.songs) }
            }
            runOnUiThread {
                if (isFinishing || isDestroyed) { wczytane.forEach { runCatching { it.first.close() } }; return@runOnUiThread }
                if (wczytane.isEmpty()) { toastFinish("Nie można otworzyć paczki."); return@runOnUiThread }
                wczytane.forEach { (p, ix) -> paczki += p; indeksy += p to ix }
                szukaj(zapytanie)
            }
        }.start()
        val pole = TextInputLayout(this).apply {
            hint = "Szukaj: tytuł albo słowa (bez polskich znaków też)"
            setStartIconDrawable(android.R.drawable.ic_menu_search)
        }
        val q = TextInputEditText(pole.context).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            setSingleLine()
        }
        pole.addView(q)
        val list = lista()
        adapter = object : BaseAdapter() {
            override fun getCount() = wiersze.size
            override fun getItem(position: Int) = wiersze[position]
            override fun getItemId(position: Int) = position.toLong()
            override fun getViewTypeCount() = 2
            override fun getItemViewType(position: Int) = if (wiersze[position] is Wiersz.Grupa) 0 else 1
            override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View = when (val w = wiersze[position]) {
                is Wiersz.Grupa -> naglowekGrupy(w)
                is Wiersz.Utwor -> wierszUtworu(w.p, w.s, w.inne)
            }
        }
        list.adapter = adapter
        list.divider = null
        list.setOnItemClickListener { _, _, pos, _ ->
            when (val w = wiersze.getOrNull(pos)) {
                is Wiersz.Grupa -> {
                    if (w.klucz in zwiniete) zwiniete.remove(w.klucz) else zwiniete += w.klucz   // odstępstwo od stanu domyślnego
                    prefs.edit().putStringSet("zwiniete", HashSet(zwiniete)).apply()
                    szukaj(zapytanie)
                }
                is Wiersz.Utwor -> if (w.inne.isNotEmpty())        // kilka wersji – okno pieśni ze wszystkimi wersjami
                    startActivity(Intent(this, PiesnActivity::class.java).putExtra("paczka", w.p.file.absolutePath).putExtra("piesn", w.s.index))
                    else ProbaActivity.piesn(this, w.p.file, w.s.index)      // okno nut (bez nut – okno pieśni)
                null -> {}
            }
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
        root.addView(legenda(), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        root.addView(list, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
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
        // wersje tej samej pieśni z kilku paczek – jeden wiersz (baza pierwsza), reszta w oknie pieśni
        val laczyc = prefs.getBoolean("lacz_wersje", true)
        val inne = HashMap<String, MutableList<Pair<Paczka, Piesn>>>()
        if (laczyc) {
            val pierwsze = LinkedHashMap<String, Pair<Paczka, Piesn>>()
            for (ps in wyniki) { val k = Szukaj.fold(ps.second.title).trim()
                if (k in pierwsze) inne.getOrPut(k) { ArrayList() } += ps else pierwsze[k] = ps }
            wyniki = pierwsze.values.toList()
            supportActionBar?.subtitle = "${wyniki.size} pieśni" + (if (inne.isNotEmpty()) " · wersje z paczek: ${inne.values.sumOf { it.size }}" else "") +
                if (filtry.isNotEmpty()) " · filtry: ${filtry.size}" else ""
        }
        fun utwor(ps: Pair<Paczka, Piesn>) = Wiersz.Utwor(ps.first, ps.second, inne[Szukaj.fold(ps.second.title).trim()].orEmpty())
        wiersze = if (t.isNotBlank()) wyniki.map { utwor(it) }      // szukanie – płaska lista
        else {
            // drzewo: dział → podgrupa → pieśni (kategorie) albo jeden poziom (tagi, śpiewnik, alfabet); pobrane osobno
            val drzewo = LinkedHashMap<List<String>, MutableList<Pair<Paczka, Piesn>>>()
            wyniki.forEach { ps ->
                val sc = if (ps.first.rodzaj == "moje") listOf(listOf(POBRANE))
                         else if (grupuj == "paczka") listOf(listOf(nazwaPaczki(ps.first)))
                         else org.libercanticorum.core.Kategorie.sciezki(ps.second, grupuj, tagi(ps.second))
                sc.forEach { drzewo.getOrPut(it) { ArrayList() } += ps }
            }
            val zb = java.text.Collator.getInstance(java.util.Locale.forLanguageTag("pl"))
            val klucze = drzewo.keys.sortedWith(compareBy<List<String>> { if (it == listOf(POBRANE)) 1 else 0 }
                .thenBy { if (grupuj == "kategorie") org.libercanticorum.core.Kategorie.porzadek(it) else "" }
                .thenComparator { x, y -> zb.compare(x.joinToString("/"), y.joinToString("/")) })
            if (klucze.size <= 1) wyniki.map { utwor(it) }
            else {
                val out = ArrayList<Wiersz>()
                var dzial: String? = null
                var dzialZw = false
                for (k in klucze) {
                    if (k.size == 2) {
                        if (k[0] != dzial) {
                            dzial = k[0]
                            dzialZw = czyZwinieta(k[0])
                            val ile = klucze.filter { it.size == 2 && it[0] == k[0] }.flatMap { drzewo.getValue(it) }.distinctBy { it.first.file.path + "#" + it.second.index }.size
                            out += Wiersz.Grupa(k[0], ile, dzialZw, k[0], 0)
                        }
                        if (dzialZw) continue
                        val kl = k.joinToString("/")
                        val zw = czyZwinieta(kl)
                        out += Wiersz.Grupa(k[1], drzewo.getValue(k).size, zw, kl, 1)
                        if (!zw) drzewo.getValue(k).forEach { out += utwor(it) }
                    } else {
                        dzial = null
                        val zw = czyZwinieta(k[0])
                        out += Wiersz.Grupa(k[0], drzewo.getValue(k).size, zw, k[0], 0)
                        if (!zw) drzewo.getValue(k).forEach { out += utwor(it) }
                    }
                }
                out
            }
        }
        adapter.notifyDataSetChanged()
    }

    private val BEZ_TAGU = "Bez tagu"
    private val POBRANE = "📥 Pobrane na telefonie"

    /** Zbiór „zwiniete” trzyma grupy zmienione względem domyślnego stanu (domyślnie wszystkie zwinięte). */
    private fun czyZwinieta(g: String) = if (rozwinieteDomyslnie) g in zwiniete else g !in zwiniete

    private fun naglowekGrupy(w: Wiersz.Grupa): View = LinearLayout(this).apply {
        gravity = android.view.Gravity.CENTER_VERTICAL
        setPadding(dp(context, 16 + 20 * w.poziom), dp(context, if (w.poziom == 0) 12 else 8), dp(context, 16), dp(context, if (w.poziom == 0) 12 else 8))
        setBackgroundColor(kolor(if (w.poziom == 0) com.google.android.material.R.attr.colorSurfaceContainerHigh else com.google.android.material.R.attr.colorSurfaceContainer))
        addView(android.widget.ImageView(context).apply {
            setImageResource(if (w.zwinieta) R.drawable.fa_chevron_right else R.drawable.fa_chevron_down)
            imageTintList = android.content.res.ColorStateList.valueOf(kolor(com.google.android.material.R.attr.colorPrimary))
        }, LinearLayout.LayoutParams(dp(context, 14), dp(context, 14)).apply { marginEnd = dp(context, 10) })
        addView(tekst(if (w.poziom == 0) w.nazwa.uppercase() else w.nazwa,
            if (w.poziom == 0) com.google.android.material.R.style.TextAppearance_Material3_TitleSmall else com.google.android.material.R.style.TextAppearance_Material3_BodyLarge),
            LinearLayout.LayoutParams(0, -2, 1f))
        addView(tekst("${w.ile}", com.google.android.material.R.style.TextAppearance_Material3_LabelMedium, com.google.android.material.R.attr.colorOnSurfaceVariant))
        contentDescription = "Grupa ${w.nazwa}, ${w.ile} pieśni, " + if (w.zwinieta) "zwinięta – dotknij, aby rozwinąć" else "rozwinięta – dotknij, aby zwinąć"
    }

    /** Wyposażenie utworu: (ikona, opis) – nuty z akordami, PDF, MIDI, nagrania, tekst, pobrane. */
    private fun wyposazenie(p: Paczka, s: Piesn): List<Pair<Int, String>> = listOfNotNull(
        (R.drawable.fa_music to "nuty z akordami").takeIf { s.musicxml().isNotEmpty() },
        (R.drawable.fa_file_pdf to "nuty PDF").takeIf { s.nuty().isNotEmpty() },
        (R.drawable.fa_wave_square to "MIDI").takeIf { s.midi().isNotEmpty() },
        (R.drawable.fa_headphones to "nagrania").takeIf { s.nagrania().isNotEmpty() },
        (R.drawable.fa_file_lines to "tekst").takeIf { s.refren.isNotBlank() || s.zwrotki.isNotBlank() },
        (R.drawable.fa_download to "pobrane").takeIf { p.rodzaj == "moje" },
    )

    private fun ikonki(lista: List<Pair<Int, String>>, rozmiar: Int): LinearLayout = LinearLayout(this).apply {
        gravity = android.view.Gravity.CENTER_VERTICAL
        lista.forEach { (ik, _) ->
            addView(android.widget.ImageView(context).apply {
                setImageResource(ik)
                imageTintList = android.content.res.ColorStateList.valueOf(kolor(com.google.android.material.R.attr.colorOnSurfaceVariant))
            }, LinearLayout.LayoutParams(dp(context, rozmiar), dp(context, rozmiar)).apply { marginStart = dp(context, 7) })
        }
    }

    /** Nazwa paczki do podpisu: baza, pobrane albo występ z paczki (nazwa i data). */
    private val nazwyPaczek = HashMap<String, String>()
    private fun nazwaPaczki(p: Paczka): String = nazwyPaczek.getOrPut(p.file.path) {
        when {
            p.rodzaj == "moje" -> POBRANE
            p.file == paczki.firstOrNull()?.file -> if (p.rodzaj == "baza") "Baza" else "Paczka"
            p.zestawy.isNotEmpty() -> "Paczka: " + p.zestawy.first().let { z -> z.nazwa + (z.data.ifBlank { null }?.let { " ($it)" } ?: "") }
            else -> "Paczka z " + p.created.take(10)
        }
    }

    private fun wierszUtworu(p: Paczka, s: Piesn, inne: List<Pair<Paczka, Piesn>> = emptyList()): View = LinearLayout(this).apply {
        gravity = android.view.Gravity.CENTER_VERTICAL
        setPadding(dp(context, 20), dp(context, 9), dp(context, 16), dp(context, 9))
        val zPaczki = p.file != paczki.firstOrNull()?.file && p.rodzaj != "moje"
        addView(LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            addView(tekst((if (Ulubione.czy(context, s.title)) "★ " else "") + s.title, com.google.android.material.R.style.TextAppearance_Material3_BodyLarge)
                .apply { maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
            val podpis = listOfNotNull(nazwaPaczki(p).takeIf { zPaczki }, if (inne.isNotEmpty()) "+${inne.size} " + (if (inne.size == 1) "wersja" else if (inne.size < 5) "wersje" else "wersji") + " z paczek" else null)
            if (podpis.isNotEmpty()) addView(tekst(podpis.joinToString(" · "), com.google.android.material.R.style.TextAppearance_Material3_LabelSmall, com.google.android.material.R.attr.colorOnSurfaceVariant)
                .apply { maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
        }, LinearLayout.LayoutParams(0, -2, 1f))
        val w = (listOf(p to s) + inne).flatMap { (pp, ss) -> wyposazenie(pp, ss) }.distinct()      // wyposażenie wszystkich wersji
        addView(ikonki(w, 15))
        contentDescription = s.title + if (w.isNotEmpty()) ": " + w.joinToString(", ") { it.second } else ""
    }

    /** Objaśnienie symboli – jeden wiersz pod wyszukiwaniem. */
    private fun legenda(): View = android.widget.HorizontalScrollView(this).apply {
        val l = LinearLayout(context).apply { gravity = android.view.Gravity.CENTER_VERTICAL; setPadding(dp(context, 12), 0, dp(context, 12), dp(context, 6)) }
        listOf(R.drawable.fa_music to "akordy", R.drawable.fa_file_pdf to "PDF", R.drawable.fa_wave_square to "MIDI",
               R.drawable.fa_headphones to "nagrania", R.drawable.fa_file_lines to "tekst", R.drawable.fa_download to "pobrane").forEach { (ik, t) ->
            l.addView(ikonki(listOf(ik to t), 12))
            l.addView(tekst(t, com.google.android.material.R.style.TextAppearance_Material3_LabelSmall, com.google.android.material.R.attr.colorOnSurfaceVariant)
                .apply { setPadding(dp(context, 3), 0, dp(context, 6), 0) })
        }
        addView(l)
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 5, 0, "Grupuj według…")
        if (!intent.getBooleanExtra("tylko", false)) {
            menu.add(0, 6, 0, "Pokazuj utwory z paczek").setCheckable(true).isChecked = prefs.getBoolean("z_paczek", true)
            menu.add(0, 7, 0, "Łącz wersje z paczek w jeden wiersz").setCheckable(true).isChecked = prefs.getBoolean("lacz_wersje", true)
        }
        menu.add(0, 3, 0, "Rozwiń / zwiń wszystkie")
        menu.add(0, 4, 0, "Pobrane i paczki")
        menu.add(0, 2, 0, if (filtry.isEmpty()) "Filtry" else "Filtry (${filtry.size})").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        menu.add(0, 1, 1, "Szukaj w MuseScore").setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        if (item.itemId == 1) { szukajWMuseScore(this, zapytanie); return true }
        if (item.itemId == 2) { oknoFiltrow(); return true }
        if (item.itemId == 3) {
            rozwinieteDomyslnie = !rozwinieteDomyslnie; zwiniete.clear()
            prefs.edit().putBoolean("rozwiniete", rozwinieteDomyslnie).putStringSet("zwiniete", emptySet()).apply(); szukaj(zapytanie); return true
        }
        if (item.itemId == 4) { startActivity(Intent(this, MojeActivity::class.java)); return true }
        if (item.itemId == 7) { prefs.edit().putBoolean("lacz_wersje", !prefs.getBoolean("lacz_wersje", true)).apply(); szukaj(zapytanie); invalidateOptionsMenu(); return true }
        if (item.itemId == 6) {
            prefs.edit().putBoolean("z_paczek", !prefs.getBoolean("z_paczek", true)).apply(); recreate(); return true
        }
        if (item.itemId == 5) {
            val opcje = listOf("kategorie" to "Kategorie (części stałe, okresy, pieśni, śpiewniki)", "tagi" to "Tagi",
                "spiewnik" to "Śpiewnik pochodzenia", "paczka" to "Paczka (baza, paczki występów)", "alfabet" to "Alfabet")
            MaterialAlertDialogBuilder(this).setTitle("Grupuj według")
                .setSingleChoiceItems(opcje.map { it.second }.toTypedArray(), opcje.indexOfFirst { it.first == grupuj }.coerceAtLeast(0)) { d, i ->
                    grupuj = opcje[i].first; prefs.edit().putString("grupuj", grupuj).apply(); d.dismiss(); szukaj(zapytanie)
                }.setNegativeButton("Anuluj", null).show()
            return true
        }
        return super.onOptionsItemSelected(item)
    }

    override fun onDestroy() {
        paczki.forEach { runCatching { it.close() } }
        super.onDestroy()
    }
}
