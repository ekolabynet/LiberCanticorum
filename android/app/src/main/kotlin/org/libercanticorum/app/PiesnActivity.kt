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
    private lateinit var aranzW: LinearLayout
    private var inneTekstW: LinearLayout? = null
    private var innePlikiW: LinearLayout? = null
    @Volatile private var szuka = false

    private fun pokazAranzacje(lista: List<Aranzacje.A>) {
        aranzW.removeAllViews()
        aranzacje(aranzW, Aranzacje.porzadek(this, lista, piesn.title))
    }

    /** Na żądanie, w tle: aranżacje (z układem głosów), inne wersje tekstu i pliki z innych paczek. */
    private fun szukajWInnych(b: MaterialButton) {
        if (szuka) return
        szuka = true
        b.isEnabled = false; b.text = "Szukam w paczkach…"
        val plik = paczka.file; val idx = piesn.index; val tyt = piesn.title
        Thread {
            val bib = Biblioteka(this)
            val lista = runCatching { Aranzacje.wszystkie(this, plik, idx, tyt) }.getOrDefault(emptyList())
            val klucz = Szukaj.fold(tyt).trim()
            val otwarte = ArrayList<Paczka>()
            val wersje = ArrayList<Triple<Paczka, String, Piesn>>()
            for (f in bib.paczki().filter { it != plik && !it.name.startsWith("moj-wystep-") }) runCatching {
                val p2 = Paczka(f)
                val w = p2.songs.filter { Szukaj.fold(it.title).trim() == klucz }
                if (w.isEmpty()) { p2.close(); return@runCatching }
                otwarte += p2
                w.forEach { wersje += Triple(p2, Aranzacje.zrodlo(p2, bib), it) }
            }
            runOnUiThread {
                szuka = false
                if (isFinishing || isDestroyed) { otwarte.forEach { runCatching { it.close() } }; return@runOnUiThread }
                inne += otwarte
                b.isEnabled = true; b.text = "🔄  Szukaj ponownie w innych paczkach"
                pokazAranzacje(lista)
                inneTekstW?.let { w ->
                    w.removeAllViews()
                    val zTekstem = wersje.filter { it.third.refren.isNotBlank() || it.third.zwrotki.isNotBlank() }
                    if (zTekstem.isNotEmpty()) w.addView(rozwijana("Inne wersje tekstu (${zTekstem.size})", false) { r ->
                        zTekstem.forEach { (_, zr, v) ->
                            r.addView(przycisk("📝  $zr", "tekst") { _ ->
                                MaterialAlertDialogBuilder(this).setTitle(v.title).setMessage(Teksty.plain(listOf(v.refren, v.zwrotki).filter { it.isNotBlank() }.joinToString("\n\n")))
                                    .setPositiveButton("OK", null).show()
                            })
                        }
                    })
                }
                innePlikiW?.let { w ->
                    w.removeAllViews()
                    val pliki = wersje.flatMap { (p2, zr, v) -> v.zalaczniki.map { Triple(p2, zr, it) } }
                    if (pliki.isNotEmpty()) w.addView(rozwijana("Pliki z innych paczek (${pliki.size})", false) { r ->
                        pliki.forEach { (p2, zr, z) -> r.addView(wierszPliku(p2, z.ref, z.nazwa, zr + (z.opis.ifBlank { null }?.let { " · $it" } ?: ""))) }
                    })
                }
                Toast.makeText(this, "Znaleziono aranżacji: ${lista.size}, innych wersji: ${wersje.size}.", Toast.LENGTH_SHORT).show()
            }
        }.start()
    }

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

        // ---------- 1. Aranżacje (nuty MusicXML – format podstawowy) ----------
        // bez przeszukiwania paczek przy otwarciu: ta wersja + aranżacje znalezione wcześniej (pamięć podręczna);
        // szukanie w innych paczkach – na żądanie, w tle
        val bib = Biblioteka(this)
        l.addView(blok("🎼 Aranżacje – nuty z głosami i akordami").also { k ->
            val w = k.getChildAt(0) as LinearLayout
            aranzW = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            w.addView(aranzW)
            val znane = Aranzacje.zPamieci(this, piesn.title)
            pokazAranzacje((Aranzacje.zPiesni(this, paczka, piesn.index, bib) + znane.orEmpty()).distinctBy { it.ref.sha256.ifBlank { it.id } })
            w.addView(przycisk(if (znane == null) "🔎  Szukaj w innych paczkach (aranżacje, teksty, pliki)" else "🔄  Szukaj ponownie w innych paczkach", "obrys") { b ->
                szukajWInnych(b)
            }.apply { isAllCaps = false }, LinearLayout.LayoutParams(-1, -2))
        })

        // ---------- 2. Nuty PDF i odsłuch ----------
        val nuty = piesn.nuty()
        val midi = piesn.midi()
        val nagrania = piesn.nagrania()
        if (nuty.isNotEmpty() || midi.isNotEmpty() || nagrania.isNotEmpty()) l.addView(blok("📄 Nuty PDF i odsłuch").also { k ->
            val w = k.getChildAt(0) as LinearLayout
            if (nuty.isNotEmpty()) w.addView(przycisk("Nuty PDF na cały ekran" + if (nuty.size > 1) " (${nuty.size} pliki)" else "", "tonalny") { _ ->
                val i = Intent(this, WystepActivity::class.java).putExtra("paczka", path)
                val p = poz
                if (p != null && zi >= 0) i.putExtra("zestaw", zi).putExtra("start", intent.getIntExtra("poz", 0))
                else i.putExtra("piesn", piesn.index)
                startActivity(i)
            }, LinearLayout.LayoutParams(-1, -2))
            midi.forEach { (nazwa, ref) -> w.addView(przycisk("▶  🎹 $nazwa", "tekst") { b -> graj(b, paczka, ref, nazwa) }) }
            nagrania.forEach { (nazwa, ref) -> w.addView(przycisk("▶  🎧 $nazwa", "tekst") { b -> graj(b, paczka, ref, nazwa) }) }
            if (piesn.musicxml().isEmpty()) midi.forEach { (nazwa, ref) ->
                w.addView(przycisk("🎚  Próba – nauka głosów" + if (midi.size > 1) " ($nazwa)" else "", "wypelniony") { _ ->
                    ProbaActivity.zPaczki(this, paczka, ref, nazwa, piesn.title, piesn.index)
                }, LinearLayout.LayoutParams(-1, -2))
            }
        })

        // ---------- 3. Na ten występ ----------
        poz?.let { p ->
            if (p.opis().isNotBlank() || p.dzien != null || p.fragmenty.isNotEmpty()) l.addView(blok("📅 Na ten występ").also { k ->
                val w = k.getChildAt(0) as LinearLayout
                if (p.opis().isNotBlank()) w.addView(tekst(p.opis(), MR.style.TextAppearance_Material3_BodyLarge))
                p.dzien?.let { d -> w.addView(this.naglowek("📜 Tekst dnia")); w.addView(kartaTekstu(bloki(d.tytul, Teksty.tekstDnia(d, piesn.title)))) }
                p.fragmenty.forEach { f -> w.addView(this.naglowek(f.label())); w.addView(kartaTekstu(Teksty.plain(f.tekst))) }
            })
        }

        // ---------- 4. Tekst ----------
        val slowa = Teksty.piesn(piesn)
        l.addView(blok("📝 Tekst").also { k ->
            val w = k.getChildAt(0) as LinearLayout
            if (slowa.isNotEmpty()) w.addView(kartaTekstu(bloki("", slowa)))
            else w.addView(tekst("Ta wersja nie ma tekstu.", MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant))
            inneTekstW = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            w.addView(inneTekstW)
            if (piesn.uwagi.isNotBlank()) { w.addView(this.naglowek("Uwagi do pieśni")); w.addView(tekst(piesn.uwagi, MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant)) }
        })

        // ---------- 5. Pozostałe pliki ----------
        l.addView(blok("📎 Pliki").also { k ->
            val w = k.getChildAt(0) as LinearLayout
            if (piesn.zalaczniki.isEmpty()) w.addView(tekst("Ta wersja nie ma plików.", MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant))
            else w.addView(rozwijana("Pliki tej wersji (${piesn.zalaczniki.size})", piesn.zalaczniki.size <= 4) { r ->
                piesn.zalaczniki.forEach { z -> r.addView(wierszPliku(paczka, z.ref, z.nazwa, "ta wersja" + (z.opis.ifBlank { null }?.let { " · $it" } ?: ""))) }
            })
            innePlikiW = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            w.addView(innePlikiW)
        })

        // ---------- 6. Szukaj i dodaj ----------
        l.addView(blok("🔎 Szukaj i dodaj").also { k ->
            val w = k.getChildAt(0) as LinearLayout
            w.addView(przycisk("Szukaj nut w MuseScore", "obrys") { _ -> SzukajActivity.szukajWMuseScore(this, piesn.title) }, LinearLayout.LayoutParams(-1, -2))
            w.addView(przycisk("Dodaj plik z telefonu do tej pieśni…", "obrys") { _ -> wybierz.launch(arrayOf("*/*")) }, LinearLayout.LayoutParams(-1, -2))
            w.addView(przycisk("➕  Dodaj pieśń do występu…", "tonalny") { _ -> DoWystepu.piesn(this, paczka.file, piesn.index, piesn.title) }, LinearLayout.LayoutParams(-1, -2))
        })
        setContentView(ScrollView(this).apply { addView(l, ViewGroup.LayoutParams(-1, -2)) })
    }

    /** Jasny blok (karta z tytułem); treść – pierwsze dziecko karty (LinearLayout). */
    private fun blok(tytul: String): MaterialCardView {
        val c = MaterialCardView(this, null, MR.attr.materialCardViewFilledStyle)
        val w = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(context, 14), dp(context, 10), dp(context, 14), dp(context, 12))
            addView(tekst(tytul, MR.style.TextAppearance_Material3_TitleMedium))
        }
        c.addView(w)
        c.layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(this@PiesnActivity, 12) }
        return c
    }

    private fun kartaTekstu(t: CharSequence) = TextView(this).apply {
        text = t; textSize = Ustawienia.tekst(this@PiesnActivity)
        setTextColor(kolor(MR.attr.colorOnSurface)); setLineSpacing(0f, 1.1f); setTextIsSelectable(true)
        setPadding(0, dp(context, 6), 0, dp(context, 6))
    }

    /** Rozwijana lista: nagłówek ▸/▾ i treść budowana przy pierwszym rozwinięciu. */
    private fun rozwijana(tytul: String, otwarta: Boolean, buduj: (LinearLayout) -> Unit): LinearLayout {
        val tresc = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = android.view.View.GONE }
        var zbudowana = false
        val n = przycisk("", "tekst") {}.apply { isAllCaps = false; gravity = android.view.Gravity.START or android.view.Gravity.CENTER_VERTICAL }
        fun ustaw(o: Boolean) {
            if (o && !zbudowana) { buduj(tresc); zbudowana = true }
            tresc.visibility = if (o) android.view.View.VISIBLE else android.view.View.GONE
            n.text = (if (o) "▾  " else "▸  ") + tytul
        }
        n.setOnClickListener { ustaw(tresc.visibility != android.view.View.VISIBLE) }
        ustaw(otwarta)
        return LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; addView(n, LinearLayout.LayoutParams(-1, -2)); addView(tresc) }
    }

    /** Plik: nazwa, skąd jest, i „⋮” z jasnymi akcjami. */
    private fun wierszPliku(p: Paczka, ref: Ref, nazwa: String, opis: String) = LinearLayout(this).apply {
        gravity = android.view.Gravity.CENTER_VERTICAL
        addView(LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            addView(tekst(nazwa, MR.style.TextAppearance_Material3_BodyMedium).apply { maxLines = 2 })
            addView(tekst(opis, MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant).apply { maxLines = 1 })
        }, LinearLayout.LayoutParams(0, -2, 1f))
        addView(przycisk("⋮", "tekst") { b -> menuPliku(b, p, ref, nazwa) })
    }

    private fun menuPliku(v: android.view.View, p: Paczka, ref: Ref, nazwa: String, a: Aranzacje.A? = null) {
        val m = android.widget.PopupMenu(this, v)
        if (a != null) m.menu.add(0, 1, 0, "Ustaw jako domyślną aranżację")
        m.menu.add(0, 2, 1, "Otwórz w innej aplikacji")
        if (p.file != Biblioteka(this).moje) m.menu.add(0, 3, 2, "Zapisz w telefonie (Pobrane)")
        if (nazwa.lowercase().endsWith(".pdf")) m.menu.add(0, 4, 3, "Music PDF: wyjmij nuty MusicXML i nagrania")
        m.setOnMenuItemClickListener {
            when (it.itemId) {
                1 -> { Aranzacje.wybierz(this, piesn.title, a); Toast.makeText(this, "„${a!!.nazwa}” – domyślna aranżacja.", Toast.LENGTH_SHORT).show(); recreate() }
                2 -> otworzW(p, ref, nazwa)
                3 -> doPobranych(p, ref, nazwa)
                4 -> runCatching { Biblioteka(this).let { b -> b.zMusicPdf(b.plik(p, ref, "pdf"), nazwa, piesn.title) } }
                    .onSuccess { n ->
                        if (n == 0) Toast.makeText(this, "To zwykły PDF – nie ma w nim nut MusicXML ani nagrań.", Toast.LENGTH_LONG).show()
                        else { Toast.makeText(this, "Dodano do Pobranych: $n pliki z Music PDF.", Toast.LENGTH_LONG).show(); recreate() }
                    }.onFailure { e -> Toast.makeText(this, "Nie udało się: ${e.message}", Toast.LENGTH_LONG).show() }
            }
            true
        }
        m.show()
    }

    /** Aranżacje: domyślna i ostatnio używane na wierzchu, pozostałe w rozwijanych listach wg źródła. */
    private fun aranzacje(w: LinearLayout, lista: List<Aranzacje.A>) {
        if (lista.isEmpty()) {
            w.addView(tekst("W tej wersji nie ma nut MusicXML. Inne aranżacje znajdziesz przyciskiem niżej; nuty z MuseScore (.mscz) zamieni na MusicXML program na komputerze.",
                MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant)); return
        }
        val d = Aranzacje.domyslna(this, lista, piesn.title)
        val naWierzchu = lista.take(3)
        val pozostale = lista.drop(3)
        naWierzchu.forEach { w.addView(kartaAranzacji(it, it === d)) }
        pozostale.groupBy { it.zrodlo }.forEach { (zr, l2) ->
            w.addView(rozwijana("$zr (${l2.size})", false) { r -> l2.forEach { r.addView(kartaAranzacji(it, false)) } })
        }
        if (lista.none { it.uklad == "rozdzielone" } && lista.none { it.uklad == "?" })
            w.addView(tekst("Żadna aranżacja nie ma osobnej pięciolinii dla każdego głosu – głosy rozpoznane z kluczy.",
                MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
    }

    private fun kartaAranzacji(a: Aranzacje.A, domyslna: Boolean): android.view.View {
        val c = MaterialCardView(this, null, MR.attr.materialCardViewOutlinedStyle)
        val w = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 12), dp(context, 8), dp(context, 4), dp(context, 8)) }
        w.addView(LinearLayout(this).apply {
            gravity = android.view.Gravity.CENTER_VERTICAL
            addView(TextView(context).apply {
                text = "MXL"; textSize = 11f; setTypeface(typeface, Typeface.BOLD)
                setTextColor(kolor(MR.attr.colorOnPrimaryContainer)); setBackgroundColor(kolor(MR.attr.colorPrimaryContainer))
                setPadding(dp(context, 6), dp(context, 2), dp(context, 6), dp(context, 2))
            })
            addView(LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL; setPadding(dp(context, 10), 0, 0, 0)
                addView(tekst(a.nazwa + if (domyslna) "  ★ domyślna" else "", MR.style.TextAppearance_Material3_BodyLarge).apply { maxLines = 2 })
                addView(tekst(a.opis, MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant).apply { maxLines = 2 })
            }, LinearLayout.LayoutParams(0, -2, 1f))
        })
        val p = if (a.plik == paczka.file) paczka else inne.firstOrNull { it.file == a.plik }
        w.addView(LinearLayout(this).apply {
            gravity = android.view.Gravity.END or android.view.Gravity.CENTER_VERTICAL
            addView(przycisk("Nuty", "wypelniony") { _ ->
                runCatching { Paczka(a.plik).use { pp -> ProbaActivity.nuty(this@PiesnActivity, pp, a.nazwa, a.ref, a.tytul, a.piesn) } }
                    .onFailure { e -> Toast.makeText(this@PiesnActivity, "Nie udało się: ${e.message}", Toast.LENGTH_LONG).show() }
            })
            addView(przycisk("Do występu", "tonalny") { _ -> DoWystepu.piesn(this@PiesnActivity, paczka.file, piesn.index, piesn.title, a) })
            addView(przycisk("⋮", "tekst") { b ->
                if (p != null) menuPliku(b, p, a.ref, a.nazwa, a)
                else runCatching { val pp = Paczka(a.plik); inne += pp; menuPliku(b, pp, a.ref, a.nazwa, a) }
            })
        })
        c.addView(w)
        c.layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(this@PiesnActivity, 8) }
        return c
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
