// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import com.google.android.material.card.MaterialCardView
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.R as MR
import org.libercanticorum.core.Paczka
import java.io.File

/**
 * Ekran startowy: kafelki (ostatni występ, szukaj pieśni, otwórz paczkę, ustawienia) i lista występów z paczek.
 * Paczkę otwiera się z innej aplikacji („Otwórz w…” / „Udostępnij”) albo kafelkiem „Otwórz paczkę”.
 */
class MainActivity : BazaActivity() {
    override val wstecz = false
    private lateinit var bib: Biblioteka
    private lateinit var list: ListView
    private val rows = ArrayList<Wiersz>()

    /** Wiersz listy: nagłówek paczki albo pozycja (zestaw / wszystkie pieśni). zestaw = -1 → wszystkie pieśni. */
    private data class Wiersz(val tytul: String, val opis: String, val plik: File?, val zestaw: Int, val naglowek: Boolean = false)

    private val wybierz = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) wczytaj(uri) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        bib = Biblioteka(this)
        list = lista()
        list.adapter = Adapter()
        list.addHeaderView(kafelki(), null, false)
        val empty = tekst("Nie ma jeszcze żadnej paczki.\n\nNa komputerze w Liber Canticorum: Plik → „📱 Paczka na telefon” " +
            "(występ) albo „📱 Cała baza na telefon”. Plik przenieś na telefon (Dysk Google, mail, komunikator, " +
            "kabel USB) i otwórz go w tej aplikacji – albo dotknij „Otwórz paczkę”.",
            MR.style.TextAppearance_Material3_BodyLarge, MR.attr.colorOnSurfaceVariant).apply {
            setPadding(dp(context, 28), dp(context, 12), dp(context, 28), dp(context, 12))
            gravity = Gravity.CENTER_HORIZONTAL
            visibility = View.GONE
        }
        list.addFooterView(empty, null, false)
        setContentView(list)
        list.setOnItemClickListener { _, _, pos, _ -> rows.getOrNull(pos - list.headerViewsCount)?.let { otworz(it) } }
        list.setOnItemLongClickListener { _, _, pos, _ -> rows.getOrNull(pos - list.headerViewsCount)?.let { usun(it) }; true }
        this.empty = empty
        odswiez()
        obsluz(intent)
    }

    private var empty: View? = null

    /** Kafelki: najczęstsze czynności na wierzchu (organista: szukanie pieśni; zespół: występ). */
    private fun kafelki(): View {
        val g = GridLayout(this).apply {
            columnCount = 2
            setPadding(dp(context, 12), dp(context, 12), dp(context, 12), dp(context, 4))
        }
        fun kafel(ikona: String, t: String, opis: String, akcja: () -> Unit) {
            val card = MaterialCardView(this, null, MR.attr.materialCardViewElevatedStyle).apply {
                isClickable = true
                isFocusable = true
                setOnClickListener { akcja() }
            }
            val l = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(context, 16), dp(context, 14), dp(context, 16), dp(context, 14))
            }
            l.addView(tekst(ikona, MR.style.TextAppearance_Material3_HeadlineSmall))
            l.addView(tekst(t, MR.style.TextAppearance_Material3_TitleMedium))
            l.addView(tekst(opis, MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
            card.addView(l)
            g.addView(card, GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
                width = 0
                setMargins(dp(this@MainActivity, 6), dp(this@MainActivity, 6), dp(this@MainActivity, 6), dp(this@MainActivity, 6))
            })
        }
        kafel("🎵", "Ostatni występ", "nuty na cały ekran") { ostatniWystep() }
        kafel("🔎", "Szukaj pieśni", "w całej bazie") { szukajWBazie() }
        kafel("📂", "Otwórz paczkę", "plik .lcpak z telefonu") { otworzPaczke() }
        kafel("⚙", "Ustawienia", "nuty, pedał, wygląd") { startActivity(Intent(this, UstawieniaActivity::class.java)) }
        return g
    }

    private fun otworzPaczke() = wybierz.launch(arrayOf("*/*"))

    /** Najnowszy występ z listy. */
    private fun ostatniWystep() {
        val w = rows.firstOrNull { it.zestaw >= 0 }
        if (w == null) Toast.makeText(this, "Nie ma jeszcze żadnego występu – otwórz paczkę.", Toast.LENGTH_LONG).show()
        else startActivity(Intent(this, WystepActivity::class.java).putExtra("paczka", w.plik!!.absolutePath).putExtra("zestaw", w.zestaw))
    }

    /** Wyszukiwanie w całej bazie (paczka „baza”), a gdy jej nie ma – w najnowszej paczce. */
    private fun szukajWBazie() {
        val f = bib.paczki().firstOrNull { f -> runCatching { Paczka(f).use { it.rodzaj } }.getOrNull() == "baza" }
            ?: bib.paczki().firstOrNull()
        if (f == null) Toast.makeText(this, "Nie ma jeszcze żadnej paczki – otwórz paczkę albo całą bazę.", Toast.LENGTH_LONG).show()
        else startActivity(Intent(this, SzukajActivity::class.java).putExtra("paczka", f.absolutePath))
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        obsluz(intent)
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "Otwórz paczkę")
        menu.add(0, 3, 1, "Szukaj pieśni")
        menu.add(0, 4, 2, "Ustawienia")
        menu.add(0, 2, 3, "O aplikacji")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            1 -> otworzPaczke()
            3 -> szukajWBazie()
            4 -> startActivity(Intent(this, UstawieniaActivity::class.java))
            2 -> MaterialAlertDialogBuilder(this).setTitle("Liber Canticorum").setMessage(
                "Wolny śpiewnik dla wspólnot – na telefon i tablet organisty i chórzysty.\n\n" +
                    "Wersja ${packageManager.getPackageInfo(packageName, 0).versionName}. Licencja GPL-3.0.\n\n" +
                    "Aplikacja nie ma żadnych uprawnień: widzi tylko paczki, które sam otworzysz. Nuty i nagrania " +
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
        val dlg = MaterialAlertDialogBuilder(this).setMessage("Wczytuję paczkę…").setCancelable(false).show()
        Thread {
            val res = runCatching { bib.importuj(contentResolver, uri) }
            runOnUiThread {
                dlg.dismiss()
                res.onSuccess { (_, opis) ->
                    Toast.makeText(this, opis, Toast.LENGTH_LONG).show()
                    odswiez()
                }.onFailure { e ->
                    MaterialAlertDialogBuilder(this).setTitle("Nie udało się wczytać")
                        .setMessage(e.message ?: e.toString()).setPositiveButton("OK", null).show()
                }
            }
        }.start()
    }

    private fun odswiez() {
        rows.clear()
        for (f in bib.paczki()) {
            try {
                Paczka(f).use { p ->
                    val baza = p.rodzaj == "baza"
                    val kiedy = p.created.take(16).replace('T', ' ')
                    rows += Wiersz((if (baza) "Cała baza" else "Paczka na występ") + " · $kiedy", "", f, -2, naglowek = true)
                    p.zestawy.withIndex().sortedByDescending { it.value.data }.forEach { (i, z) ->
                        rows += Wiersz("🎵 " + z.nazwa, listOf(z.data, "${z.liczbaPiesni} pieśni").filter { it.isNotBlank() }.joinToString(" · "), f, i)
                    }
                    rows += Wiersz("🔎 Wszystkie pieśni", "${p.songs.size} – szukaj po tytule i słowach", f, -1)
                }
            } catch (e: Exception) {
                rows += Wiersz("⚠ Uszkodzona paczka – przytrzymaj, żeby usunąć", e.message ?: "", f, -2, naglowek = true)
            }
        }
        empty?.visibility = if (rows.isEmpty()) View.VISIBLE else View.GONE
        (list.adapter as? BaseAdapter)?.notifyDataSetChanged()
        ((list.adapter as? android.widget.HeaderViewListAdapter)?.wrappedAdapter as? BaseAdapter)?.notifyDataSetChanged()
    }

    private fun otworz(w: Wiersz) {
        val f = w.plik ?: return
        when {
            w.naglowek -> return
            w.zestaw == -1 -> startActivity(Intent(this, SzukajActivity::class.java).putExtra("paczka", f.absolutePath))
            else -> startActivity(Intent(this, ZestawActivity::class.java).putExtra("paczka", f.absolutePath).putExtra("zestaw", w.zestaw))
        }
    }

    private fun usun(w: Wiersz) {
        val f = w.plik ?: return
        MaterialAlertDialogBuilder(this).setTitle("Usunąć paczkę z telefonu?")
            .setMessage("Paczka zniknie z tej aplikacji (razem ze wszystkimi występami w niej). Na komputerze nic się nie zmieni.")
            .setPositiveButton("Usuń") { _, _ -> bib.usun(f); odswiez() }
            .setNegativeButton("Anuluj", null).show()
    }

    private inner class Adapter : BaseAdapter() {
        override fun getCount() = rows.size
        override fun getItem(position: Int) = rows[position]
        override fun getItemId(position: Int) = position.toLong()
        override fun isEnabled(position: Int) = !rows[position].naglowek || rows[position].tytul.startsWith("⚠")
        override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View {
            val w = rows[position]
            return karta(w.tytul, w.opis, naglowek = w.naglowek)
        }
    }
}
