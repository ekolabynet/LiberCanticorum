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
                orientation = LinearLayout.VERTICAL
                gravity = android.view.Gravity.CENTER_HORIZONTAL
                setPadding(dp(context, 12), dp(context, 22), dp(context, 12), dp(context, 20))
            }
            l.addView(android.widget.ImageView(this).apply {
                setImageResource(ikona)
                imageTintList = android.content.res.ColorStateList.valueOf(kolor(MR.attr.colorPrimary))
            }, LinearLayout.LayoutParams(dp(this, 40), dp(this, 40)))
            l.addView(tekst(t, MR.style.TextAppearance_Material3_TitleLarge).apply { gravity = android.view.Gravity.CENTER; setPadding(0, dp(context, 10), 0, 0) })
            l.addView(tekst(opis, MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant).apply { gravity = android.view.Gravity.CENTER })
            card.addView(l)
            g.addView(card, LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(this@MainActivity, 6), dp(this@MainActivity, 6), dp(this@MainActivity, 6), dp(this@MainActivity, 6)) })
        }
        dzial(R.drawable.fa_music, "Utwory", "baza · teksty · nuty · pobrane") { szukaj("teksty") }
        dzial(R.drawable.fa_calendar_days, "Kalendarz", "terminy · zestawy · występy") { startActivity(Intent(this, KalendarzActivity::class.java)) }
        return g
    }

    /** Skróty: najbliższy występ (zestaw, nuty) i ostatnio otwarta pieśń. */
    private fun odswiezSkroty() {
        skroty.removeAllViews()
        val w = runCatching { KalendarzActivity.wystepy(bib, this) }.getOrDefault(emptyList())
        val najbl = w.firstOrNull { !it.minal }
        if (najbl != null) {
            skroty.addView(naglowek("Najbliższy występ"))
            val k = karta(najbl.nazwa, listOf(najbl.opis, "${najbl.piesni} pieśni").filter { it.isNotBlank() }.joinToString(" · "))
            k.setOnClickListener { startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", najbl.plik.absolutePath).putExtra("zestaw", najbl.zestaw)) }
            skroty.addView(k)
            skroty.addView(przycisk("▶  Nuty na występ", "tonalny") {
                ProbaActivity.odPoczatku(this, najbl.plik, najbl.zestaw)
            })
        }
        val sp = getSharedPreferences("start", MODE_PRIVATE)
        val ost = sp.getString("tytul", null)
        val plik = sp.getString("paczka", null)?.let { File(it) }
        if (ost != null && plik != null && plik.exists()) {
            skroty.addView(naglowek("Ostatnio otwarta pieśń"))
            val k = karta(ost, "dotknij – okno pieśni")
            k.setOnClickListener { startActivity(Intent(this, PiesnActivity::class.java).putExtra("paczka", plik.absolutePath).putExtra("piesn", sp.getInt("piesn", 0))) }
            skroty.addView(k)
        }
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
