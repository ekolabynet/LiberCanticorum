// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.view.ViewGroup
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import com.google.android.material.card.MaterialCardView
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.R as MR
import org.libercanticorum.core.Moje
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Rozpoznaj
import java.io.File

/**
 * Ekran startowy: kafle w kolejności zakładek programu na komputerze (Teksty, Slajdy, Nuty, Kalendarz, Zestaw,
 * Próba, Występ, Zaawansowane) i Otwórz paczkę / Ustawienia. Paczkę albo plik nut otwiera się też z innej aplikacji.
 */
class MainActivity : BazaActivity() {
    override val wstecz = false
    private lateinit var bib: Biblioteka
    private lateinit var info: android.widget.TextView

    private val wybierz = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) wczytaj(uri) }

    private lateinit var skroty: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        bib = Biblioteka(this)
        val l = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(context, 12), dp(context, 8), dp(context, 12), dp(context, 24))
        }
        l.addView(dzialy())
        skroty = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        l.addView(skroty)
        info = tekst("", MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant).apply {
            setPadding(dp(context, 8), dp(context, 16), dp(context, 8), dp(context, 8))
        }
        l.addView(info)
        setContentView(ScrollView(this).apply { addView(l, ViewGroup.LayoutParams(-1, -2)) })
        obsluz(intent)
    }

    override fun onResume() {
        super.onResume()
        odswiezInfo()
        odswiezSkroty()
    }

    private fun odswiezInfo() {
        val p = bib.paczki().filter { it != bib.moje }
        info.text = if (p.isEmpty())
            "Nie ma jeszcze żadnej paczki. Na komputerze w Liber Canticorum: Plik → „📱 Cała baza na telefon” albo " +
                "„📱 Paczka na telefon” (występ). Plik przenieś na telefon i otwórz w tej aplikacji – albo ⋮ → „Otwórz paczkę”."
        else runCatching {
            val b = bib.baza()?.let { f -> Paczka(f).use { "${if (it.rodzaj == "baza") "Baza" else "Paczka"}: ${it.songs.size} pieśni, z ${it.created.take(10)}" } }
            val m = if (bib.moje.exists()) Paczka(bib.moje).use { " · pobrane na telefonie: ${it.songs.size}" } else ""
            (b ?: "") + m
        }.getOrDefault("")
    }

    /** Dwa działy: Utwory (baza, teksty, nuty, pobrane) i Kalendarz (terminy, zestawy, występy). */
    private fun dzialy(): View {
        val g = LinearLayout(this)
        fun dzial(ikona: Int, t: String, opis: String, akcja: () -> Unit) {
            val card = MaterialCardView(this, null, MR.attr.materialCardViewElevatedStyle).apply {
                isClickable = true; isFocusable = true; setOnClickListener { akcja() }
                contentDescription = "$t: $opis"
            }
            val l = LinearLayout(this).apply {
                gravity = android.view.Gravity.CENTER_VERTICAL
                setPadding(dp(context, 14), dp(context, 14), dp(context, 12), dp(context, 14))
            }
            l.addView(android.widget.ImageView(this).apply {
                setImageResource(ikona)
                imageTintList = android.content.res.ColorStateList.valueOf(kolor(MR.attr.colorPrimary))
            }, LinearLayout.LayoutParams(dp(this, 28), dp(this, 28)).apply { marginEnd = dp(this@MainActivity, 12) })
            l.addView(LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                addView(tekst(t, MR.style.TextAppearance_Material3_TitleMedium))
                addView(tekst(opis, MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
            })
            card.addView(l)
            g.addView(card, LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(this@MainActivity, 4), dp(this@MainActivity, 4), dp(this@MainActivity, 4), dp(this@MainActivity, 4)) })
        }
        dzial(R.drawable.fa_music, "Utwory", "baza, teksty, nuty") { szukaj("teksty") }
        dzial(R.drawable.fa_calendar_days, "Kalendarz", "terminy, zestawy") { startActivity(Intent(this, KalendarzActivity::class.java)) }
        return g
    }

    // ---------- sekcje z miniaturami (jak w aplikacji MuseScore) ----------

    private fun sekcja(tytul: String, wiecej: (() -> Unit)?, elementy: List<View>, pusto: String? = null) {
        if (elementy.isEmpty() && pusto == null) return
        skroty.addView(LinearLayout(this).apply {
            gravity = android.view.Gravity.CENTER_VERTICAL
            setPadding(dp(context, 4), dp(context, 14), dp(context, 4), dp(context, 4))
            addView(tekst(tytul, MR.style.TextAppearance_Material3_TitleMedium), LinearLayout.LayoutParams(0, -2, 1f))
            if (wiecej != null) addView(przycisk("Wszystkie", "tekst") { wiecej() })
        })
        if (elementy.isEmpty()) { skroty.addView(tekst(pusto!!, MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant).apply { setPadding(dp(context, 4), 0, dp(context, 4), 0) }); return }
        skroty.addView(android.widget.HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            addView(LinearLayout(context).apply { elementy.forEach { addView(it) } })
        })
    }

    /** Karta-miniatura: obrazek (albo ikona), tytuł, podpis. */
    private fun miniatura(tytul: String, podpis: String, ikona: Int, akcja: () -> Unit, obraz: ((android.widget.ImageView) -> Unit)? = null,
                          naIkonie: String? = null): View {
        val szer = dp(this, 124)
        val card = MaterialCardView(this, null, MR.attr.materialCardViewElevatedStyle).apply {
            isClickable = true; isFocusable = true; setOnClickListener { akcja() }
            contentDescription = "$tytul. $podpis"
        }
        val l = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val ramka = android.widget.FrameLayout(this).apply { setBackgroundColor(kolor(MR.attr.colorSurfaceContainerHighest)) }
        val img = android.widget.ImageView(this).apply {
            setImageResource(ikona); scaleType = android.widget.ImageView.ScaleType.CENTER_INSIDE
            imageTintList = android.content.res.ColorStateList.valueOf(kolor(MR.attr.colorPrimary))
            setPadding(dp(context, 34), dp(context, 34), dp(context, 34), dp(context, 34))
        }
        ramka.addView(img, android.widget.FrameLayout.LayoutParams(-1, -1))
        if (naIkonie != null) {                   // data na karcie zamiast ikony (bez nakładania)
            img.visibility = View.GONE
            ramka.addView(tekst(naIkonie, MR.style.TextAppearance_Material3_HeadlineMedium, MR.attr.colorPrimary).apply { gravity = android.view.Gravity.CENTER },
                android.widget.FrameLayout.LayoutParams(-1, -1))
        }
        l.addView(ramka, LinearLayout.LayoutParams(szer, dp(this, 150)))
        l.addView(tekst(tytul, MR.style.TextAppearance_Material3_LabelLarge).apply { maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END; setPadding(dp(context, 8), dp(context, 6), dp(context, 8), 0) },
            LinearLayout.LayoutParams(szer, -2))
        l.addView(tekst(podpis, MR.style.TextAppearance_Material3_LabelSmall, MR.attr.colorOnSurfaceVariant).apply { maxLines = 2; setPadding(dp(context, 8), 0, dp(context, 8), dp(context, 8)) },
            LinearLayout.LayoutParams(szer, -2))
        card.addView(l)
        obraz?.invoke(img)
        return android.widget.FrameLayout(this).apply {
            setPadding(dp(context, 4), dp(context, 4), dp(context, 4), dp(context, 4))
            addView(card)
        }
    }

    private var dzienLit: java.time.LocalDate = java.time.LocalDate.now()

    private fun wybierzDzien() {
        android.app.DatePickerDialog(this, { _, y, m, d -> dzienLit = java.time.LocalDate.of(y, m + 1, d); odswiezSkroty() },
            dzienLit.year, dzienLit.monthValue - 1, dzienLit.dayOfMonth).show()
    }

    private fun miniaturaPdf(img: android.widget.ImageView, f: File, i: Int) {
        Thread {
            val b = Ostatnie.miniatura(this, f, i, dp(this, 124))
            if (b != null) runOnUiThread { img.imageTintList = null; img.setPadding(0, 0, 0, 0); img.scaleType = android.widget.ImageView.ScaleType.CENTER_CROP; img.setImageBitmap(b) }
        }.start()
    }

    /** Paczki do szukania pieśni: baza, zaimportowane paczki, pobrane (bez kopii występów z telefonu). */
    private fun paczkiPiesni() = (listOfNotNull(bib.baza()) + bib.paczki() + listOfNotNull(bib.moje.takeIf { it.exists() }))
        .distinct().filterNot { it.name.startsWith("moj-wystep-") }

    /** Pieśni o podanych kluczach tytułu (pierwsze trafienie: baza, potem paczki). */
    private fun znajdzPiesni(klucze: Set<String>): Map<String, Triple<File, Int, String>> {
        val wynik = HashMap<String, Triple<File, Int, String>>()
        for (f in paczkiPiesni()) runCatching { Paczka(f).use { p -> p.songs.forEach { s ->
            val k = Ulubione.klucz(s.title); if (k in klucze && k !in wynik) wynik[k] = Triple(f, s.index, s.title) } } }
        return wynik
    }

    /** Pieśni z kategorii (np. okresu liturgicznego), bez powtórzeń tytułów. */
    private fun piesniKategorii(kat: String): List<Triple<File, Int, String>> {
        val wynik = LinkedHashMap<String, Triple<File, Int, String>>()
        for (f in paczkiPiesni()) runCatching { Paczka(f).use { p -> p.songs.filter { it.kategoria.equals(kat, true) }.forEach { s ->
            wynik.putIfAbsent(Ulubione.klucz(s.title), Triple(f, s.index, s.title)) } } }
        return wynik.values.toList()
    }

    private val miesiace = listOf("sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru")
    private fun dzienMies(data: String) = runCatching { java.time.LocalDate.parse(data).let { "${it.dayOfMonth}\n${miesiace[it.monthValue - 1]}" } }.getOrNull()

    private var skrotyNr = 0

    /** Sekcje: dane (przeszukanie paczek: ulubione, pieśni na dzień, występy) w tle, potem widok – okno nie czeka. */
    private fun odswiezSkroty() {
        val nr = ++skrotyNr
        val ul = Ulubione.klucze(this)
        val dz = org.libercanticorum.core.Liturgia.dzien(dzienLit)
        Thread {
            val znalezione = if (ul.isEmpty()) emptyList() else runCatching { znajdzPiesni(ul.toSet()).let { m -> ul.mapNotNull { m[it] } } }.getOrDefault(emptyList())
            val propozycje = if (dz.kategoria.isBlank()) emptyList() else runCatching { piesniKategorii(dz.kategoria).take(15) }.getOrDefault(emptyList())
            val w = runCatching { KalendarzActivity.wystepy(bib, this) }.getOrDefault(emptyList())
            runOnUiThread { if (nr == skrotyNr && !isFinishing && !isDestroyed) budujSkroty(ul, znalezione, dz, propozycje, w) }
        }.start()
    }

    private fun budujSkroty(ul: List<String>, znalezione: List<Triple<File, Int, String>>, dz: org.libercanticorum.core.Liturgia.Dzien,
                            propozycje: List<Triple<File, Int, String>>, w: List<KalendarzActivity.Wyst>) {
        skroty.removeAllViews()
        // utwory
        val ost = Ostatnie.lista(this)
        sekcja("Ostatnio otwierane utwory", { szukaj("teksty") }, ost.map { o ->
            miniatura(o.tytul, "nuty", R.drawable.fa_music, { ProbaActivity.piesn(this, File(o.paczka), o.piesn) }, { img -> miniaturaPdf(img, File(o.paczka), o.piesn) })
        }, "Otwarte pieśni pojawią się tutaj.")
        // ulubione – szybki wybór
        if (ul.isNotEmpty()) {
            sekcja("★ Ulubione", { startActivity(Intent(this, SzukajActivity::class.java).putExtra("paczka", (bib.baza() ?: bib.moje).absolutePath)
                .putExtra("tryb", "teksty").putExtra("ulubione", true)) }, znalezione.take(20).map { (f, i, t) ->
                miniatura(t, "ulubiona", R.drawable.fa_music, { ProbaActivity.piesn(this, f, i) }, { img -> miniaturaPdf(img, f, i) })
            })
        }
        // dzień liturgiczny (bez internetu) i pieśni pasujące do okresu
        val kartaDnia = miniatura(DaneWystepu.opis(DaneWystepu.Dane(dzienLit.toString(), "", "")), dz.opis + " · teksty dnia i pieśni",
            R.drawable.fa_calendar_days, { LiturgiaActivity.otworz(this, dzienLit) }, naIkonie = dzienMies(dzienLit.toString()))
        sekcja("Dzień liturgiczny", { LiturgiaActivity.otworz(this, dzienLit) },
            listOf(kartaDnia) + propozycje.map { (f, i, t) -> miniatura(t, dz.kategoria, R.drawable.fa_music, { ProbaActivity.piesn(this, f, i) }, { img -> miniaturaPdf(img, f, i) }) })
        // występy
        val nadchodzace = w.filter { !it.minal }.take(10)
        sekcja("Najbliższe występy", { startActivity(Intent(this, KalendarzActivity::class.java)) }, nadchodzace.map { x ->
            miniatura(x.nazwa, listOf(x.opis, "${x.piesni} pieśni").filter { it.isNotBlank() }.joinToString(" · "), R.drawable.fa_calendar_days,
                { startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", x.plik.absolutePath).putExtra("zestaw", x.zestaw)) },
                naIkonie = dzienMies(x.data))
        }, "Występy z datą pojawią się tutaj – z paczki z komputera albo „➕ Nowy występ” w Kalendarzu.")
        // liturgia dnia: teksty dnia z najbliższego występu (psalm, aklamacja…)
        val teksty = ArrayList<View>()
        nadchodzace.firstOrNull()?.let { x ->
            runCatching {
                Paczka(x.plik).use { p ->
                    p.zestawy.getOrNull(x.zestaw)?.pozycje?.forEachIndexed { i, poz ->
                        val d = poz.dzien ?: return@forEachIndexed
                        val nazwa = d.tytul.ifBlank { d.rodzaj.replaceFirstChar { it.uppercase() } }
                        val piesnIdx = poz.piesn
                        teksty += miniatura(nazwa, listOf(d.sigla, d.refren.lineSequence().firstOrNull().orEmpty()).filter { it.isNotBlank() }.joinToString(" · "),
                            R.drawable.fa_file_lines, {
                                if (piesnIdx != null) startActivity(Intent(this, PiesnActivity::class.java).putExtra("paczka", x.plik.absolutePath)
                                    .putExtra("piesn", piesnIdx).putExtra("zestaw", x.zestaw).putExtra("poz", i))
                                else startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", x.plik.absolutePath).putExtra("zestaw", x.zestaw))
                            })
                    }
                }
            }
        }
        sekcja("Teksty dnia" + (nadchodzace.firstOrNull()?.let { " – ${it.nazwa}" } ?: ""), null, teksty,
            "Teksty dnia (psalm, aklamacja) przychodzą z zestawem z komputera – pojawią się tu dla najbliższego występu.")
        // zestawy: ułożone w telefonie i minione
        val zestawy = w.filter { it.plik.name.startsWith("moj-wystep-") } + w.filter { it.minal && !it.plik.name.startsWith("moj-wystep-") }.takeLast(8).reversed()
        sekcja("Zestawy", { startActivity(Intent(this, KalendarzActivity::class.java)) }, zestawy.distinctBy { it.plik.path + it.zestaw }.map { x ->
            miniatura(x.nazwa, (if (x.plik.name.startsWith("moj-wystep-")) "z telefonu · " else "") + x.opis.ifBlank { "${x.piesni} pieśni" },
                R.drawable.fa_file_lines, { startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", x.plik.absolutePath).putExtra("zestaw", x.zestaw)) },
                naIkonie = dzienMies(x.data))
        })
    }

    private fun wkrotce(t: String, opis: String) =
        MaterialAlertDialogBuilder(this).setTitle(t).setMessage(opis).setPositiveButton("OK", null).show()

    private fun szukaj(tryb: String) {
        val f = bib.baza() ?: bib.moje.takeIf { it.exists() }
        if (f == null) Toast.makeText(this, "Nie ma jeszcze żadnej paczki – otwórz paczkę albo całą bazę.", Toast.LENGTH_LONG).show()
        else startActivity(Intent(this, SzukajActivity::class.java).putExtra("paczka", f.absolutePath).putExtra("tryb", tryb))
    }

    /** Najnowszy występ (według daty) ze wszystkich paczek – lista (zestaw) albo od razu nuty (występ). */
    private fun ostatniZestaw(nuty: Boolean) {
        val w = KalendarzActivity.wystepy(bib, this).firstOrNull { !it.minal } ?: KalendarzActivity.wystepy(bib, this).lastOrNull { it.minal }
        if (w == null) { Toast.makeText(this, "Nie ma jeszcze żadnego występu – otwórz paczkę na występ.", Toast.LENGTH_LONG).show(); return }
        if (nuty) ProbaActivity.odPoczatku(this, w.plik, w.zestaw)
        else startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", w.plik.absolutePath).putExtra("zestaw", w.zestaw))
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        obsluz(intent)
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "Otwórz paczkę albo plik")
        menu.add(0, 2, 1, "Pobrane i paczki w telefonie")
        menu.add(0, 4, 2, "Slajdy (wkrótce)")
        menu.add(0, 5, 3, "Ustawienia")
        menu.add(0, 3, 4, "O aplikacji")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            1 -> wybierz.launch(arrayOf("*/*"))
            2 -> startActivity(Intent(this, MojeActivity::class.java))
            4 -> wkrotce("Slajdy i pokaz", "Wyświetlanie slajdów na rzutniku albo telewizorze z telefonu lub tabletu (przejściówka HDMI albo " +
                "Miracast), telefon jako pilot – także awaryjnie, gdy komputer zawiedzie. W przygotowaniu.")
            5 -> startActivity(Intent(this, UstawieniaActivity::class.java))
            3 -> MaterialAlertDialogBuilder(this).setTitle("Liber Canticorum").setMessage(
                "Wolny śpiewnik dla wspólnot – na telefon i tablet organisty, dyrygenta i chórzysty.\n\n" +
                    "Wersja ${packageManager.getPackageInfo(packageName, 0).versionName}. Licencja GPL-3.0.\n\n" +
                    "Nuty rysuje Verovio (LGPL-3.0). Ikony: Font Awesome Free (CC BY 4.0, fontawesome.com).\n\n" +
                    "Aplikacja nie ma żadnych uprawnień: widzi tylko pliki, które sam otworzysz. Nuty i nagrania " +
                    "zostają w pamięci aplikacji i nie trafiają do kopii zapasowej w chmurze."
            ).setPositiveButton("OK", null).show()
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }

    private fun obsluz(i: Intent?) {
        if (i == null) return
        val uri: Uri? = when (i.action) {
            Intent.ACTION_VIEW -> i.data
            Intent.ACTION_SEND -> strumien(i)
            else -> null
        }
        if (uri != null) {
            i.action = null                             // po obrocie ekranu nie wczytuj drugi raz
            wczytaj(uri)
        }
    }

    @Suppress("DEPRECATION")
    private fun strumien(i: Intent): Uri? =
        if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
        else i.getParcelableExtra(Intent.EXTRA_STREAM)

    private fun wczytaj(uri: Uri) {
        val dlg = MaterialAlertDialogBuilder(this).setMessage("Wczytuję…").setCancelable(false).show()
        Thread {
            val res = runCatching { bib.importuj(contentResolver, uri) }
            runOnUiThread {
                dlg.dismiss()
                res.onSuccess { w ->
                    when (w) {
                        is Biblioteka.Wynik.Pakiet -> {
                            val zest = runCatching { Paczka(w.plik).use { p -> p.zestawy.map { it.nazwa } } }.getOrDefault(emptyList())
                            val b = MaterialAlertDialogBuilder(this).setTitle("Wczytano paczkę").setMessage(w.opis).setPositiveButton("OK", null)
                            if (zest.isNotEmpty()) b.setNeutralButton("Do występu…") { _, _ ->      // występ z paczki – do istniejącego albo nowego
                                if (zest.size == 1) DoWystepu.wystep(this, w.plik, 0)
                                else MaterialAlertDialogBuilder(this).setTitle("Który występ z paczki?")
                                    .setItems(zest.toTypedArray()) { _, k -> DoWystepu.wystep(this, w.plik, k) }.show()
                            }
                            b.show()
                            odswiezInfo(); odswiezSkroty()
                        }
                        is Biblioteka.Wynik.Plik -> dokad(w)
                    }
                }.onFailure { e ->
                    MaterialAlertDialogBuilder(this).setTitle("Nie udało się wczytać")
                        .setMessage(e.message ?: e.toString()).setPositiveButton("OK", null).show()
                }
            }
        }.start()
    }

    /** Pobrany plik (np. z MuseScore): do pieśni, której właśnie szukano, do innej pieśni albo jako nowa pieśń. */
    private fun dokad(w: Biblioteka.Wynik.Plik) {
        val cel = Ustawienia.celMuseScore(this)
        val opcje = ArrayList<Pair<String, () -> Unit>>()
        if (cel != null) opcje += "Do pieśni „$cel” (szukanej w MuseScore)" to { dolacz(w, cel) }
        opcje += "Do innej pieśni… (wybierz z listy)" to {
            PiesnWybor.pokaz(this) { tytul -> if (tytul != null) dolacz(w, tytul) else w.tmp.delete() }
        }
        opcje += "Nowa pieśń „${Rozpoznaj.tytul(w.nazwa)}”" to { dolacz(w, Rozpoznaj.tytul(w.nazwa)) }
        opcje += "Nowa pieśń i do występu… (istniejącego albo nowego)" to { dolacz(w, Rozpoznaj.tytul(w.nazwa), doWystepu = true) }
        MaterialAlertDialogBuilder(this).setTitle("Dokąd dodać „${w.nazwa}”?")
            .setItems(opcje.map { it.first }.toTypedArray()) { _, k -> opcje[k].second() }
            .setNegativeButton("Anuluj") { _, _ -> w.tmp.delete() }
            .setOnCancelListener { w.tmp.delete() }
            .show()
    }

    private fun dolacz(w: Biblioteka.Wynik.Plik, tytul: String, doWystepu: Boolean = false) {
        runCatching { bib.dolacz(w, tytul, if (Ustawienia.celMuseScore(this) == tytul) "MuseScore" else "") }
            .onSuccess { i ->
                Ustawienia.setCelMuseScore(this, null)
                odswiezInfo()
                Toast.makeText(this, "Dodano do „$tytul” – Pobrane na telefonie.", Toast.LENGTH_LONG).show()
                if (doWystepu) DoWystepu.piesn(this, bib.moje, i, tytul)
                else startActivity(Intent(this, PiesnActivity::class.java).putExtra("paczka", bib.moje.absolutePath).putExtra("piesn", i))
            }.onFailure { e ->
                MaterialAlertDialogBuilder(this).setTitle("Nie udało się dodać").setMessage(e.message).setPositiveButton("OK", null).show()
            }
    }
}

/** Wybór pieśni z bazy (po tytule) – okno z wyszukiwaniem. */
object PiesnWybor {
    fun pokaz(a: BazaActivity, wynik: (String?) -> Unit) {
        val bib = Biblioteka(a)
        val f: File = bib.baza() ?: run { wynik(null); return }
        val p = Paczka(f)
        val ix = org.libercanticorum.core.Szukaj.Indeks(p.songs)
        val pole = com.google.android.material.textfield.TextInputLayout(a).apply { hint = "Szukaj pieśni" }
        val q = com.google.android.material.textfield.TextInputEditText(pole.context).apply { setSingleLine() }
        pole.addView(q)
        val lista = android.widget.ListView(a)
        var wyniki = ix.szukaj("")
        val ad = android.widget.ArrayAdapter(a, android.R.layout.simple_list_item_1, ArrayList(wyniki.map { it.title }))
        lista.adapter = ad
        val l = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(a, 20), dp(a, 8), dp(a, 20), 0)
            addView(pole)
            addView(lista, LinearLayout.LayoutParams(-1, dp(a, 360)))
        }
        var wybrano = false
        val dlg = MaterialAlertDialogBuilder(a).setTitle("Do której pieśni?").setView(l)
            .setNegativeButton("Anuluj", null)
            .setOnDismissListener { p.close(); if (!wybrano) wynik(null) }
            .show()
        q.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, x: Int, y: Int, z: Int) {}
            override fun onTextChanged(s: CharSequence?, x: Int, y: Int, z: Int) {}
            override fun afterTextChanged(s: android.text.Editable?) {
                wyniki = ix.szukaj(s?.toString() ?: "")
                ad.clear()
                ad.addAll(wyniki.map { it.title })
            }
        })
        lista.setOnItemClickListener { _, _, pos, _ ->
            wybrano = true
            val t = wyniki[pos].title
            dlg.dismiss()
            wynik(t)
        }
    }
}
