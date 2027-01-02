// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Intent
import android.graphics.Typeface
import android.media.MediaPlayer
import android.os.Bundle
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.StyleSpan
import android.view.Menu
import android.view.MenuItem
import android.view.ViewGroup
import android.widget.LinearLayout
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.R as MR
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import org.libercanticorum.core.Blok
import org.libercanticorum.core.Szukaj
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Piesn
import org.libercanticorum.core.Pozycja
import org.libercanticorum.core.Ref
import org.libercanticorum.core.Teksty
import java.io.File

/**
 * Okno pieśni: nuty (na cały ekran), odsłuch MIDI i nagrań, tekst pieśni, a w zestawie – uwagi, tekst dnia
 * i fragmenty przy pieśni. Odtwarzanie wbudowanym odtwarzaczem Androida (MIDI też), bez internetu.
 */
class PiesnActivity : BazaActivity() {
    private lateinit var paczka: Paczka
    private lateinit var piesn: Piesn
    private var poz: Pozycja? = null
    private var player: MediaPlayer? = null
    private var moje: Paczka? = null
    private val inne = ArrayList<Paczka>()

    /** Wiersz: nazwa pliku i małe przyciski obok. */
    private fun wiersz(l: LinearLayout, t: String, akcje: List<Pair<String, () -> Unit>>) {
        l.addView(LinearLayout(this).apply {
            gravity = android.view.Gravity.CENTER_VERTICAL
            addView(tekst(t, MR.style.TextAppearance_Material3_BodyMedium).apply { maxLines = 2 }, LinearLayout.LayoutParams(0, -2, 1f))
            akcje.forEach { (n, a) -> addView(przycisk(n, "tekst") { a() }) }
        })
    }

    /** Jedna wersja nut z paczki do „Pobranych na telefonie” (pod tytułem tej pieśni) – do dalszej pracy i wysyłki. */
    private fun doPobranych(p: Paczka, ref: Ref, nazwa: String) = runCatching {
        val f = Biblioteka(this).plik(p, ref, nazwa.substringAfterLast('.', "bin"))
        org.libercanticorum.core.Moje.dodaj(Biblioteka(this).moje, piesn.title, nazwa, f, "Liber Canticorum Android", "paczka")
    }.onSuccess { Toast.makeText(this, "Dodano „$nazwa” do Pobranych na telefonie.", Toast.LENGTH_LONG).show(); recreate() }
        .onFailure { e -> Toast.makeText(this, "Nie udało się: ${e.message}", Toast.LENGTH_LONG).show() }

    /** Plik z telefonu dołączany do tej pieśni (do „Pobranych na telefonie”). */
    private val wybierz = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@registerForActivityResult
        val bib = Biblioteka(this)
        runCatching {
            when (val w = bib.importuj(contentResolver, uri)) {
                is Biblioteka.Wynik.Plik -> { bib.dolacz(w, piesn.title); "Dodano „${w.nazwa}” – Pobrane na telefonie." }
                is Biblioteka.Wynik.Pakiet -> w.opis
            }
        }.onSuccess { Toast.makeText(this, it, Toast.LENGTH_LONG).show(); recreate() }
            .onFailure { e -> MaterialAlertDialogBuilder(this).setTitle("Nie udało się dodać").setMessage(e.message).setPositiveButton("OK", null).show() }
    }
    private var grajacy: MaterialButton? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val path = intent.getStringExtra("paczka") ?: return finish()
        paczka = try { Paczka(File(path)) } catch (e: Exception) { toastFinish(e.message); return }
        piesn = paczka.songs.getOrNull(intent.getIntExtra("piesn", -1)) ?: return toastFinish("Brak pieśni w paczce.")
        val zi = intent.getIntExtra("zestaw", -1)
        poz = paczka.zestawy.getOrNull(zi)?.pozycje?.getOrNull(intent.getIntExtra("poz", -1))
        Ostatnie.dodaj(this, paczka.file, piesn.index, piesn.title)
        title = piesn.title
        supportActionBar?.subtitle = listOfNotNull(poz?.czesc?.ifBlank { null }, piesn.zrodlo.ifBlank { null }).joinToString(" · ")

        val l = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(context, 16), dp(context, 4), dp(context, 16), dp(context, 32))
        }
        fun naglowek(t: String) = l.addView(this.naglowek(t))
        fun przycisk(t: String, rodzaj: String = "tonalny", akcja: (MaterialButton) -> Unit): MaterialButton =
            this.przycisk(t, rodzaj, akcja).also { l.addView(it, LinearLayout.LayoutParams(-1, -2)) }
        /** Tekst na karcie (tekst dnia, fragmenty, tekst pieśni). */
        fun karta(t: CharSequence, wielkosc: Float) {
            val c = MaterialCardView(this, null, MR.attr.materialCardViewOutlinedStyle)
            c.addView(TextView(this).apply {
                text = t
                textSize = wielkosc
                setTextColor(kolor(MR.attr.colorOnSurface))
                setLineSpacing(0f, 1.1f)
                setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 12))
                setTextIsSelectable(true)
            })
            l.addView(c, LinearLayout.LayoutParams(-1, -2))
        }

        val nuty = piesn.nuty()
        val xmle = piesn.musicxml()
        naglowek("Nuty")
        xmle.forEach { (nazwa, ref) ->
            przycisk("🎼  Nuty z akordami i zwrotkami" + if (xmle.size > 1) " – $nazwa" else "", "wypelniony") { _ ->
                ProbaActivity.nuty(this, paczka, nazwa, ref, piesn.title, piesn.index)
            }
        }
        if (nuty.isEmpty() && xmle.isEmpty()) l.addView(tekst("W paczce nie ma nut tej pieśni.", MR.style.TextAppearance_Material3_BodyLarge, MR.attr.colorOnSurfaceVariant))
        else if (nuty.isNotEmpty()) {
            przycisk("📄  Nuty PDF na cały ekran" + if (nuty.size > 1) " (${nuty.size} pliki)" else "", if (xmle.isEmpty()) "wypelniony" else "tonalny") { _ ->
                val i = Intent(this, WystepActivity::class.java).putExtra("paczka", path)
                val p = poz
                if (p != null && zi >= 0) i.putExtra("zestaw", zi).putExtra("start", intent.getIntExtra("poz", 0))
                else i.putExtra("piesn", piesn.index)
                startActivity(i)
            }
        }

        val midi = piesn.midi()
        val nagrania = piesn.nagrania()
        if (midi.isNotEmpty() || nagrania.isNotEmpty()) {
            naglowek("Odsłuch")
            midi.forEach { (nazwa, ref) -> przycisk("▶  🎹 $nazwa") { b -> graj(b, paczka, ref, nazwa) } }
            nagrania.forEach { (nazwa, ref) -> przycisk("▶  🎧 $nazwa") { b -> graj(b, paczka, ref, nazwa) } }
            if (xmle.isNotEmpty()) {                    // są nuty MusicXML – próba na nutach z kursorem
                val (xn, xr) = xmle.first()
                przycisk("🎚  Próba – nauka głosów na nutach", "wypelniony") { _ -> ProbaActivity.nuty(this, paczka, xn, xr, piesn.title, piesn.index) }
            } else midi.forEach { (nazwa, ref) ->
                przycisk("🎚  Próba – nauka głosów" + if (midi.size > 1) " ($nazwa)" else "", "wypelniony") { _ ->
                    ProbaActivity.zPaczki(this, paczka, ref, nazwa, piesn.title, piesn.index)
                }
            }
        }

        // materiały tej pieśni pobrane na telefonie (np. nuty z MuseScore) – gdy oglądamy pieśń z bazy
        val bib = Biblioteka(this)
        if (paczka.file != bib.moje && bib.moje.exists()) runCatching {
            val m = Paczka(bib.moje)
            moje = m
            m.songs.filter { Szukaj.fold(it.title) == Szukaj.fold(piesn.title) }.forEach { ms ->
                naglowek("📥 Pobrane na telefonie")
                if (ms.nuty().isNotEmpty()) przycisk("🎼  Pobrane nuty na cały ekran") { _ ->
                    startActivity(Intent(this, WystepActivity::class.java).putExtra("paczka", m.file.absolutePath).putExtra("piesn", ms.index))
                }
                ms.musicxml().forEach { (nazwa, ref) ->
                    przycisk("🎼  Nuty z akordami – $nazwa", "wypelniony") { _ -> ProbaActivity.nuty(this, m, nazwa, ref, piesn.title, ms.index) }
                }
                ms.midi().forEach { (nazwa, ref) ->
                    przycisk("▶  🎹 $nazwa") { b -> graj(b, m, ref, nazwa) }
                    przycisk("🎚  Próba – nauka głosów ($nazwa)") { _ -> ProbaActivity.zPaczki(this, m, ref, nazwa, piesn.title, ms.index) }
                }
                ms.nagrania().forEach { (nazwa, ref) -> przycisk("▶  🎧 $nazwa") { b -> graj(b, m, ref, nazwa) } }
                ms.zalaczniki.filter { it.ext in setOf("mscz", "mscx") }.forEach { z ->
                    przycisk("↗  Otwórz „${z.nazwa}” w…", "obrys") { _ -> otworzW(m, z.ref, z.nazwa) }
                }
            }
        }

        // ta sama pieśń w innych paczkach: wersje tekstu, nuty, aranżacje – każdą można wziąć osobno
        val klucz = Szukaj.fold(piesn.title).trim()
        for (f in bib.paczki().filter { it != paczka.file && it != bib.moje && !it.name.startsWith("moj-wystep-") }) runCatching {
            val p2 = Paczka(f)
            val wersje = p2.songs.filter { Szukaj.fold(it.title).trim() == klucz }
            if (wersje.isEmpty()) { p2.close(); return@runCatching }
            inne += p2
            val nazwaP = p2.zestawy.firstOrNull()?.let { z -> z.nazwa + (z.data.ifBlank { null }?.let { " ($it)" } ?: "") } ?: (if (p2.rodzaj == "baza") "Baza" else "Paczka z ${p2.created.take(10)}")
            wersje.forEach { v ->
                naglowek("📦 Wersja z paczki: $nazwaP")
                if (v.refren.isNotBlank() || v.zwrotki.isNotBlank()) przycisk("📝  Tekst tej wersji", "tekst") { _ ->
                    MaterialAlertDialogBuilder(this).setTitle(v.title).setMessage(org.libercanticorum.core.Teksty.plain(listOf(v.refren, v.zwrotki).filter { it.isNotBlank() }.joinToString("\n\n")))
                        .setPositiveButton("OK", null).show()
                }
                v.musicxml().forEach { (n, r) -> przycisk("🎼  Nuty z akordami – $n", "tonalny") { _ -> ProbaActivity.nuty(this, p2, n, r, v.title, v.index) } }
                v.midi().forEach { (n, r) -> przycisk("🎚  Próba – $n", "tekst") { _ -> ProbaActivity.zPaczki(this, p2, r, n, v.title, v.index) } }
                v.zalaczniki.forEach { z ->
                    wiersz(l, z.nazwa + (z.opis.ifBlank { null }?.let { " – $it" } ?: ""), listOf(
                        "Otwórz" to { otworzW(p2, z.ref, z.nazwa) },
                        "⤓ Do pobranych" to { doPobranych(p2, z.ref, z.nazwa) }))
                }
                przycisk("➕  Tę wersję do występu…", "obrys") { _ -> DoWystepu.piesn(this, f, v.index, v.title) }
            }
        }

        naglowek("Szukaj i dodaj")
        przycisk("🔎  Szukaj nut w MuseScore", "obrys") { _ -> SzukajActivity.szukajWMuseScore(this, piesn.title) }
        przycisk("📂  Dodaj plik z telefonu do tej pieśni…", "obrys") { _ -> wybierz.launch(arrayOf("*/*")) }

        poz?.let { p ->
            if (p.opis().isNotBlank()) {
                naglowek("Uwagi na ten występ")
                l.addView(tekst(p.opis(), MR.style.TextAppearance_Material3_BodyLarge))
            }
            p.dzien?.let { d ->
                naglowek("📜 Tekst dnia")
                karta(bloki(d.tytul, Teksty.tekstDnia(d, piesn.title)), Ustawienia.tekst(this))
            }
            p.fragmenty.forEach { f ->
                naglowek(f.label())
                karta(Teksty.plain(f.tekst), Ustawienia.tekst(this))
            }
        }

        val slowa = Teksty.piesn(piesn)
        if (slowa.isNotEmpty()) {
            naglowek("Tekst")
            karta(bloki("", slowa), Ustawienia.tekst(this))
        }
        if (piesn.zalaczniki.isNotEmpty()) {
            naglowek("Pliki – otwórz w innej aplikacji")
            piesn.zalaczniki.forEach { z -> przycisk("↗  ${z.nazwa}", "tekst") { _ -> otworzW(paczka, z.ref, z.nazwa) } }
        }
        if (piesn.uwagi.isNotBlank()) {
            naglowek("Uwagi do pieśni")
            l.addView(tekst(piesn.uwagi, MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant))
        }
        setContentView(ScrollView(this).apply { addView(l, ViewGroup.LayoutParams(-1, -2)) })
    }

    private fun bloki(tytul: String, b: List<Blok>): CharSequence {
        val sb = SpannableStringBuilder()
        if (tytul.isNotBlank()) { val a = sb.length; sb.append(tytul + "\n\n"); sb.setSpan(StyleSpan(Typeface.BOLD), a, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE) }
        for (x in b) {
            if (x.etykieta.isNotBlank()) { val a = sb.length; sb.append(x.etykieta + " "); sb.setSpan(StyleSpan(Typeface.BOLD), a, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE) }
            val a = sb.length
            sb.append(x.wiersze.joinToString("\n"))
            if (x.refren) sb.setSpan(StyleSpan(Typeface.ITALIC), a, sb.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            sb.append("\n\n")
        }
        return sb
    }

    /** Odtwarzanie / zatrzymanie pliku MIDI albo nagrania (jeden naraz). */
    private fun graj(b: MaterialButton, p: Paczka, ref: Ref, nazwa: String) {
        val byl = grajacy
        stop()
        if (byl == b) return
        try {
            val f = Biblioteka(this).plik(p, ref, nazwa.substringAfterLast('.', "bin"))
            val mp = MediaPlayer()
            mp.setDataSource(f.absolutePath)
            mp.setOnCompletionListener { stop() }
            mp.prepare()
            mp.start()
            player = mp
            grajacy = b
            b.text = b.text.toString().replaceFirst("▶", "⏸")
        } catch (e: Exception) {
            Toast.makeText(this, "Nie można odtworzyć: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    private fun stop() {
        player?.let { runCatching { it.stop() }; it.release() }
        player = null
        grajacy?.let { it.text = it.text.toString().replaceFirst("⏸", "▶") }
        grajacy = null
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        if (intent.getIntExtra("zz", -1) >= 0) {             // z zestawu: przełączanie pieśni
            menu.add(0, 11, 0, "◀").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
            menu.add(0, 12, 0, "▶").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        }
        menu.add(0, 4, 0, if (Ulubione.czy(this, piesn.title)) "★" else "☆").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        menu.add(0, 3, 1, "Dodaj do występu…")
        menu.add(0, 1, 1, "Szukaj nut w MuseScore")
        menu.add(0, 2, 2, "Ustawienia")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            1 -> SzukajActivity.szukajWMuseScore(this, piesn.title)
            2 -> startActivity(Intent(this, UstawieniaActivity::class.java))
            3 -> DoWystepu.piesn(this, paczka.file, piesn.index, piesn.title)
            4 -> { val u = Ulubione.przelacz(this, piesn.title); item.title = if (u) "★" else "☆"
                   Toast.makeText(this, if (u) "Dodano do ulubionych." else "Usunięto z ulubionych.", Toast.LENGTH_SHORT).show() }
            11 -> ProbaActivity.sasiednia(this, -1)
            12 -> ProbaActivity.sasiednia(this, 1)
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }

    override fun onPause() {
        stop()
        super.onPause()
    }

    override fun onDestroy() {
        stop()
        if (::paczka.isInitialized) paczka.close()
        moje?.close()
        inne.forEach { runCatching { it.close() } }
        super.onDestroy()
    }
}
