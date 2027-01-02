// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.Menu
import android.view.MenuItem
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Toast
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Szukaj
import java.io.File
import com.google.android.material.R as MR

/**
 * Zmiana występu w telefonie – na próbie albo bez komputera: dane występu, kolejność (▲ ▼), dodanie i usunięcie
 * pieśni albo tekstu, część Mszy, uwagi (tonacja, wykonawca…). „Gotowe” zapisuje paczkę występu i otwiera zestaw.
 */
class EdycjaActivity : BazaActivity() {
    private lateinit var w: MojeWystepy.Wyst
    private lateinit var lista: LinearLayout
    private var zmiany = false

    /** Plik z telefonu do występu: nuty (MusicXML, PDF, MIDI…) – nowa pieśń w pobranych; paczka – jej występ. */
    private val wybierzPlik = registerForActivityResult(androidx.activity.result.contract.ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@registerForActivityResult
        val bib = Biblioteka(this)
        runCatching { bib.importuj(contentResolver, uri) }.onSuccess { r ->
            when (r) {
                is Biblioteka.Wynik.Plik -> {
                    val tyt = org.libercanticorum.core.Rozpoznaj.tytul(r.nazwa)
                    val i = bib.dolacz(r, tyt)
                    wybierzCzesc { cz -> w.pozycje.add(w.pozycje.size, MojeWystepy.Poz(cz, tyt, bib.moje.name, i)); przeniesDoCzesci(w.pozycje.size - 1); zmiany = true; odswiez() }
                }
                is Biblioteka.Wynik.Pakiet -> zPaczki(r.plik)
            }
        }.onFailure { e -> MaterialAlertDialogBuilder(this).setTitle("Nie udało się dodać").setMessage(e.message).setPositiveButton("OK", null).show() }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val id = intent.getStringExtra("id")
        w = id?.let { MojeWystepy.wczytaj(this, it) } ?: return toastFinish("Nie ma takiego występu.")
        title = "Zmiana występu"
        val l = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 12), dp(context, 8), dp(context, 12), dp(context, 16)) }
        l.addView(przycisk("", "tonalny") { dane() }.also { it.tag = "dane" })
        lista = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        l.addView(lista)
        l.addView(LinearLayout(this).apply {
            addView(przycisk("➕  Pieśń", "tonalny") { dodajPiesn(w.pozycje.size) }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(context, 6) })
            addView(przycisk("➕  Tekst", "tonalny") { dodajTekst(w.pozycje.size) }, LinearLayout.LayoutParams(0, -2, 1f))
        })
        l.addView(LinearLayout(this).apply {
            addView(przycisk("➕  Plik z telefonu", "obrys") { wybierzPlik.launch(arrayOf("*/*")) }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(context, 6) })
            addView(przycisk("➕  Z paczki", "obrys") { wybierzPaczke() }, LinearLayout.LayoutParams(0, -2, 1f))
        })
        val dol = przycisk("✔  Gotowe – zapisz i otwórz występ", "wypelniony") { gotowe() }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(ScrollView(context).apply { addView(l) }, LinearLayout.LayoutParams(-1, 0, 1f))
            addView(dol, LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(context, 12), dp(context, 4), dp(context, 12), dp(context, 12)) })
        })
        odswiez()
        when (intent.getStringExtra("dodaj")) {              // wejście z „Dodaj do tego występu”
            "piesn" -> dodajPiesn(w.pozycje.size)
            "plik" -> wybierzPlik.launch(arrayOf("*/*"))
            "paczka" -> wybierzPaczke()
        }
    }

    /** Paczka w telefonie → jej występ (pozycje na koniec) albo pojedyncza pieśń. */
    private fun wybierzPaczke() {
        val bib = Biblioteka(this)
        val pliki = bib.paczki().filterNot { it.name.startsWith("moj-wystep-") || it == bib.moje }
        if (pliki.isEmpty()) { Toast.makeText(this, "Nie ma paczek w telefonie.", Toast.LENGTH_SHORT).show(); return }
        val opisy = pliki.map { f -> runCatching { Paczka(f).use { p -> (p.zestawy.firstOrNull()?.let { "${it.nazwa} ${it.data}".trim() } ?: "Paczka z ${p.created.take(10)}") + " · ${p.songs.size} pieśni" } }.getOrDefault(f.name) }
        MaterialAlertDialogBuilder(this).setTitle("Z której paczki?").setItems(opisy.toTypedArray()) { _, k -> zPaczki(pliki[k]) }.show()
    }

    private fun zPaczki(f: File) {
        val (zest, piesni) = runCatching { Paczka(f).use { p -> p.zestawy.map { it.nazwa } to p.songs.map { it.index to it.title } } }.getOrNull() ?: return
        val opcje = zest.map { "Cały występ „$it”" } + piesni.map { it.second }
        MaterialAlertDialogBuilder(this).setTitle("Co dodać?").setItems(opcje.toTypedArray()) { _, k ->
            if (k < zest.size) {
                runCatching { Paczka(f).use { p -> MojeWystepy.zZestawu(p, k).pozycje } }.onSuccess { w.pozycje.addAll(it); zmiany = true; odswiez() }
            } else {
                val (idx, tyt) = piesni[k - zest.size]
                wybierzCzesc { cz -> w.pozycje.add(MojeWystepy.Poz(cz, tyt, f.name, idx)); przeniesDoCzesci(w.pozycje.size - 1); zmiany = true; odswiez() }
            }
        }.show()
    }

    private fun odswiez() {
        (window.decorView.findViewWithTag<com.google.android.material.button.MaterialButton>("dane"))?.text =
            "✎  " + w.nazwa + "\n" + DaneWystepu.opis(DaneWystepu.Dane(w.data, w.godzina, w.miejsce)).ifBlank { "dodaj datę, godzinę, miejsce" }
        lista.removeAllViews()
        if (w.pozycje.isEmpty()) lista.addView(tekst("Występ jest pusty – dodaj pieśń albo tekst.", MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant)
            .apply { setPadding(dp(context, 8), dp(context, 16), dp(context, 8), dp(context, 16)) })
        var ostatnia = "\u0000"
        w.pozycje.forEachIndexed { i, q ->
            if (q.czesc != ostatnia) { lista.addView(naglowek(q.czesc.ifBlank { "Utwory" })); ostatnia = q.czesc }
            val opis = listOf(MojeWystepy.POLA.mapNotNull { (k, n) -> q.uwagi[k]?.toString()?.takeIf { it.isNotBlank() }?.let { "$n: $it" } }.joinToString(" · "),
                if (q.dodatki["dzien"] != null) "tekst dnia" else "").filter { it.isNotBlank() }.joinToString(" · ")
            val tyt = if (q.piesn != null || q.tytul.isNotBlank()) q.tytul else "📖 " + ((q.dodatki["fragment"] as? Map<*, *>)?.get("tytul")?.toString()?.ifBlank { null } ?: "Tekst")
            val karta = karta(tyt, opis)
            karta.setOnClickListener { pozycja(i) }
            lista.addView(LinearLayout(this).apply {
                gravity = Gravity.CENTER_VERTICAL
                addView(karta, LinearLayout.LayoutParams(0, -2, 1f))
                addView(przycisk("▲", "tekst") { przesun(i, -1) }.apply { isEnabled = i > 0; contentDescription = "Wyżej: $tyt"; minWidth = dp(context, 40); minimumWidth = minWidth })
                addView(przycisk("▼", "tekst") { przesun(i, 1) }.apply { isEnabled = i < w.pozycje.size - 1; contentDescription = "Niżej: $tyt"; minWidth = dp(context, 40); minimumWidth = minWidth })
            })
        }
    }

    private fun przesun(i: Int, d: Int) {
        val j = i + d
        if (j !in w.pozycje.indices) return
        val q = w.pozycje.removeAt(i)
        w.pozycje.add(j, q)
        if (w.pozycje[j].czesc != (w.pozycje.getOrNull(j - d)?.czesc ?: w.pozycje[j].czesc)) q.czesc = w.pozycje[j - d].czesc   // przesunięta za granicę części – przejmuje część sąsiada
        zmiany = true; odswiez()
    }

    private fun dane() = DaneWystepu.okno(this, w.nazwa, DaneWystepu.Dane(w.data, w.godzina, w.miejsce), { n, d ->
        w.nazwa = n?.ifBlank { null } ?: w.nazwa; w.data = d.data; w.godzina = d.godzina; w.miejsce = d.miejsce
        zmiany = true; odswiez()
    })

    /** Pozycja: uwagi, część, usuń. */
    private fun pozycja(i: Int) {
        val q = w.pozycje[i]
        val pola = MojeWystepy.POLA.map { (k, n) -> k to EditText(this).apply { hint = n; setText(q.uwagi[k]?.toString() ?: ""); inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES } }
        val czesc = przycisk("Część: " + q.czesc.ifBlank { "Utwory (wolna lista)" }, "obrys") {}
        var nowaCzesc = q.czesc
        czesc.setOnClickListener {
            MaterialAlertDialogBuilder(this).setTitle("Część występu")
                .setItems(MojeWystepy.CZESCI.map { it.ifBlank { "Utwory (wolna lista)" } }.toTypedArray()) { _, k ->
                    nowaCzesc = MojeWystepy.CZESCI[k]; czesc.text = "Część: " + nowaCzesc.ifBlank { "Utwory (wolna lista)" }
                }.show()
        }
        val frag = q.dodatki["fragment"] as? Map<*, *>
        val tekstFrag = frag?.let { EditText(this).apply { hint = "Tekst"; setText(it["tekst"]?.toString() ?: ""); minLines = 3 } }
        val l = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(context, 20), dp(context, 8), dp(context, 20), 0)
            addView(czesc)
            if (tekstFrag != null) addView(tekstFrag) else pola.forEach { addView(it.second) }
        }
        MaterialAlertDialogBuilder(this).setTitle(if (frag != null) "Tekst" else q.tytul).setView(ScrollView(this).apply { addView(l) })
            .setPositiveButton("Zapisz") { _, _ ->
                pola.forEach { (k, e) -> val v = e.text.toString().trim(); if (v.isEmpty()) q.uwagi.remove(k) else q.uwagi[k] = v }
                if (tekstFrag != null && frag != null) q.dodatki["fragment"] = LinkedHashMap(frag.mapKeys { it.key.toString() }).apply { put("tekst", tekstFrag.text.toString()) }
                if (nowaCzesc != q.czesc) { q.czesc = nowaCzesc; przeniesDoCzesci(i) }
                zmiany = true; odswiez()
            }
            .setNeutralButton("Usuń z występu") { _, _ ->
                MaterialAlertDialogBuilder(this).setMessage("Usunąć „${if (frag != null) "tekst" else q.tytul}” z występu?")
                    .setPositiveButton("Usuń") { _, _ -> w.pozycje.removeAt(i); zmiany = true; odswiez() }.setNegativeButton("Anuluj", null).show()
            }
            .setNegativeButton("Anuluj", null).show()
    }

    /** Po zmianie części pozycja trafia na koniec tej części (kolejność części jak w Mszy). */
    private fun przeniesDoCzesci(i: Int) {
        val q = w.pozycje.removeAt(i)
        val kol = MojeWystepy.CZESCI.indexOf(q.czesc).let { if (it < 0) 999 else it }
        val gdzie = w.pozycje.indexOfFirst { (MojeWystepy.CZESCI.indexOf(it.czesc).let { k -> if (k < 0) 999 else k }) > kol }
        w.pozycje.add(if (gdzie < 0) w.pozycje.size else gdzie, q)
    }

    private fun wybierzCzesc(po: (String) -> Unit) {
        val dom = w.pozycje.lastOrNull()?.czesc
        MaterialAlertDialogBuilder(this).setTitle("Do której części?")
            .setItems(MojeWystepy.CZESCI.map { (if (it == dom) "● " else "") + it.ifBlank { "Utwory (wolna lista)" } }.toTypedArray()) { _, k -> po(MojeWystepy.CZESCI[k]) }
            .show()
    }

    /** Pieśń z bazy w telefonie (i pobranych): wyszukiwanie po tytule i słowach. */
    private fun dodajPiesn(gdzie: Int) {
        val bib = Biblioteka(this)
        // wszystkie paczki w telefonie (baza, paczki występów, zwykłe paczki, pobrane) – bez występów z telefonu
        val pliki = (listOfNotNull(bib.baza()) + bib.paczki() + listOfNotNull(bib.moje.takeIf { it.exists() }))
            .distinct().filterNot { it.name.startsWith("moj-wystep-") }
        if (pliki.isEmpty()) { Toast.makeText(this, "Najpierw wczytaj bazę albo paczkę z pieśniami.", Toast.LENGTH_LONG).show(); return }
        val paczki = pliki.mapNotNull { runCatching { Paczka(it) }.getOrNull() }
        val indeksy = paczki.map { it to Szukaj.Indeks(it.songs) }
        val pole = com.google.android.material.textfield.TextInputLayout(this).apply { hint = "Szukaj: tytuł albo słowa" }
        val q = com.google.android.material.textfield.TextInputEditText(pole.context).apply { setSingleLine() }
        pole.addView(q)
        val lv = android.widget.ListView(this)
        fun bezPowtorzen(l: List<Pair<Paczka, org.libercanticorum.core.Piesn>>) = l.distinctBy { Szukaj.fold(it.second.title) }   // ta sama pieśń z kilku paczek – raz
        var wyniki = bezPowtorzen(indeksy.flatMap { (p, ix) -> ix.szukaj("").map { p to it } })
        val ad = android.widget.ArrayAdapter(this, android.R.layout.simple_list_item_1, ArrayList(wyniki.map { it.second.title }))
        lv.adapter = ad
        val l = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(context, 20), dp(context, 8), dp(context, 20), 0)
            addView(pole); addView(lv, LinearLayout.LayoutParams(-1, dp(context, 360)))
        }
        val dlg = MaterialAlertDialogBuilder(this).setTitle("Dodaj pieśń").setView(l).setNegativeButton("Anuluj", null)
            .setOnDismissListener { paczki.forEach { runCatching { it.close() } } }.show()
        q.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun afterTextChanged(s: android.text.Editable?) {
                wyniki = bezPowtorzen(indeksy.flatMap { (p, ix) -> ix.szukaj(s?.toString() ?: "").map { p to it } })
                ad.clear(); ad.addAll(wyniki.map { it.second.title })
            }
        })
        lv.setOnItemClickListener { _, _, pos, _ ->
            val (p, s) = wyniki[pos]
            val plik = p.file.name; val idx = s.index; val tyt = s.title
            dlg.dismiss()
            wybierzCzesc { cz ->
                w.pozycje.add(gdzie.coerceIn(0, w.pozycje.size), MojeWystepy.Poz(cz, tyt, plik, idx))
                przeniesDoCzesci(gdzie.coerceIn(0, w.pozycje.size - 1))
                zmiany = true; odswiez()
            }
        }
    }

    private fun dodajTekst(gdzie: Int) {
        val tyt = EditText(this).apply { hint = "Tytuł (np. Wprowadzenie, Ogłoszenie)"; setSingleLine(); inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES }
        val tr = EditText(this).apply { hint = "Tekst"; minLines = 4; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES }
        val rodzaje = listOf("czytany" to "Tekst czytany", "muzycy" to "Uwaga dla muzyków", "ogloszenie" to "Ogłoszenie na slajd", "nauka" to "Tekst do nauki")
        var rodzaj = "czytany"
        val rb = przycisk("Rodzaj: Tekst czytany", "obrys") {}
        rb.setOnClickListener {
            MaterialAlertDialogBuilder(this).setItems(rodzaje.map { it.second }.toTypedArray()) { _, k -> rodzaj = rodzaje[k].first; rb.text = "Rodzaj: " + rodzaje[k].second }.show()
        }
        val l = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 20), dp(context, 8), dp(context, 20), 0); addView(rb); addView(tyt); addView(tr) }
        MaterialAlertDialogBuilder(this).setTitle("Dodaj tekst").setView(l)
            .setPositiveButton("Dalej") { _, _ ->
                if (tr.text.isBlank()) return@setPositiveButton
                wybierzCzesc { cz ->
                    val q = MojeWystepy.Poz(cz, "", null, null)
                    q.dodatki["fragment"] = linkedMapOf("typ" to rodzaj, "tytul" to tyt.text.toString().trim(), "tekst" to tr.text.toString())
                    w.pozycje.add(gdzie.coerceIn(0, w.pozycje.size), q)
                    przeniesDoCzesci(gdzie.coerceIn(0, w.pozycje.size - 1))
                    zmiany = true; odswiez()
                }
            }.setNegativeButton("Anuluj", null).show()
    }

    private fun zapiszTeraz(): Boolean = runCatching { MojeWystepy.zapisz(this, w); zmiany = false; true }
        .getOrElse { e -> MaterialAlertDialogBuilder(this).setTitle("Nie udało się zapisać").setMessage(e.message).setPositiveButton("OK", null).show(); false }

    private fun gotowe() {
        if (!zapiszTeraz()) return
        startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", MojeWystepy.paczka(this, w.id).absolutePath).putExtra("zestaw", 0))
        finish()
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "Wyślij do komputera")
        menu.add(0, 2, 1, "Usuń ten występ z telefonu")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            1 -> if (zapiszTeraz()) wyslij(this, MojeWystepy.paczka(this, w.id), w.nazwa)
            2 -> MaterialAlertDialogBuilder(this).setMessage("Usunąć występ „${w.nazwa}” z telefonu? Paczki z komputera zostają.")
                .setPositiveButton("Usuń") { _, _ -> MojeWystepy.usun(this, w.id); finish() }.setNegativeButton("Anuluj", null).show()
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }

    override fun onPause() {
        if (zmiany) zapiszTeraz()                 // nic nie ginie przy wyjściu
        super.onPause()
    }

    companion object {
        fun otworz(c: Context, id: String, dodaj: String? = null) = c.startActivity(Intent(c, EdycjaActivity::class.java).putExtra("id", id).putExtra("dodaj", dodaj))

        /** Paczka występu przez udostępnianie (mail, Dysk, komunikator) – do programu na komputerze. */
        fun wyslij(a: android.app.Activity, f: File, nazwa: String) {
            val dir = File(a.cacheDir, "wyslij").apply { mkdirs() }
            val kopia = File(dir, safeNazwa("Liber Canticorum – występ – $nazwa") + ".lcpak")
            f.copyTo(kopia, overwrite = true)
            val uri = androidx.core.content.FileProvider.getUriForFile(a, a.packageName + ".pliki", kopia)
            a.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("application/octet-stream")
                .putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), "Wyślij występ"))
        }

        private fun safeNazwa(s: String) = s.map { if (it.isLetterOrDigit() || it in " –-_.,()") it else '_' }.joinToString("").take(120)
    }
}
