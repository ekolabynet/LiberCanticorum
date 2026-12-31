// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.TextView
import android.widget.Toast
import org.libercanticorum.core.Paczka
import java.io.File

/**
 * Biblioteka: wczytane paczki – występy (zestawy) i „Wszystkie pieśni” z wyszukiwaniem (organista).
 * Paczkę otwiera się z innej aplikacji („Otwórz w…” / „Udostępnij”) albo przyciskiem „Otwórz paczkę”.
 */
class MainActivity : Activity() {
    private lateinit var bib: Biblioteka
    private lateinit var list: ListView
    private val rows = ArrayList<Wiersz>()

    /** Wiersz listy: nagłówek paczki albo pozycja (zestaw / wszystkie pieśni). zestaw = -1 → wszystkie pieśni. */
    private data class Wiersz(val tytul: String, val opis: String, val plik: File?, val zestaw: Int, val naglowek: Boolean = false)

    companion object {
        private const val OPEN = 1
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        bib = Biblioteka(this)
        list = ListView(this)
        list.adapter = Adapter()
        val empty = TextView(this).apply {
            text = "Nie ma jeszcze żadnej paczki.\n\nNa komputerze w Liber Canticorum: Plik → „📱 Paczka na telefon” " +
                "(występ) albo „📱 Cała baza na telefon”. Plik przenieś na telefon (Dysk Google, mail, komunikator, " +
                "kabel USB) i otwórz go w tej aplikacji – albo kliknij „Otwórz paczkę” u góry."
            textSize = 17f
            setPadding(48, 48, 48, 48)
            gravity = Gravity.CENTER_HORIZONTAL
        }
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(empty, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        root.addView(list, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        list.emptyView = empty
        setContentView(root)
        list.setOnItemClickListener { _, _, pos, _ -> otworz(rows[pos]) }
        list.setOnItemLongClickListener { _, _, pos, _ -> usun(rows[pos]); true }
        odswiez()
        obsluz(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        obsluz(intent)
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "Otwórz paczkę").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        menu.add(0, 2, 1, "O aplikacji")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        when (item.itemId) {
            1 -> startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "*/*"
            }, OPEN)
            2 -> AlertDialog.Builder(this).setTitle("Liber Canticorum").setMessage(
                "Wolny śpiewnik dla wspólnot – na telefon i tablet organisty i chórzysty.\n\n" +
                    "Wersja ${packageManager.getPackageInfo(packageName, 0).versionName}. Licencja GPL-3.0.\n\n" +
                    "Aplikacja nie ma żadnych uprawnień: widzi tylko paczki, które sam otworzysz. Nuty i nagrania " +
                    "zostają w pamięci aplikacji i nie trafiają do kopii zapasowej w chmurze."
            ).setPositiveButton("OK", null).show()
            else -> return super.onOptionsItemSelected(item)
        }
        return true
    }

    @Deprecated("Activity API")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == OPEN && resultCode == RESULT_OK) data?.data?.let { wczytaj(it) }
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
        val dlg = AlertDialog.Builder(this).setMessage("Wczytuję paczkę…").setCancelable(false).show()
        Thread {
            val res = runCatching { bib.importuj(contentResolver, uri) }
            runOnUiThread {
                dlg.dismiss()
                res.onSuccess { (_, opis) ->
                    Toast.makeText(this, opis, Toast.LENGTH_LONG).show()
                    odswiez()
                }.onFailure { e ->
                    AlertDialog.Builder(this).setTitle("Nie udało się wczytać")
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
                    rows += Wiersz(if (baza) "📚 Cała baza" else "🎵 Paczka", "${p.program} · $kiedy", f, -2, naglowek = true)
                    rows += Wiersz("🔎 Wszystkie pieśni", "${p.songs.size} – szukaj po tytule i słowach", f, -1)
                    p.zestawy.forEachIndexed { i, z ->
                        rows += Wiersz(z.nazwa, listOf(z.data, "${z.liczbaPiesni} pieśni").filter { it.isNotBlank() }.joinToString(" · "), f, i)
                    }
                }
            } catch (e: Exception) {
                rows += Wiersz("⚠ Uszkodzona paczka", e.message ?: "", f, -2, naglowek = true)
            }
        }
        (list.adapter as BaseAdapter).notifyDataSetChanged()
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
        AlertDialog.Builder(this).setTitle("Usunąć paczkę z telefonu?")
            .setMessage("Paczka zniknie z tej aplikacji (razem ze wszystkimi występami w niej). Na komputerze nic się nie zmieni.")
            .setPositiveButton("Usuń") { _, _ -> bib.usun(f); odswiez() }
            .setNegativeButton("Anuluj", null).show()
    }

    private inner class Adapter : BaseAdapter() {
        override fun getCount() = rows.size
        override fun getItem(position: Int) = rows[position]
        override fun getItemId(position: Int) = position.toLong()
        override fun isEnabled(position: Int) = !rows[position].naglowek
        override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View {
            val w = rows[position]
            return dwuwiersz(this@MainActivity, w.tytul, w.opis, naglowek = w.naglowek)
        }
    }
}

/** Wiersz listy: tytuł i opis pod spodem (bez plików układu – mniej miejsca na pomyłki). */
fun dwuwiersz(a: Activity, tytul: String, opis: String, naglowek: Boolean = false, kursywa: Boolean = false): View {
    val l = LinearLayout(a).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(40, if (naglowek) 36 else 24, 40, 24)
        if (naglowek) setBackgroundColor(0xFFEDE6D8.toInt())
    }
    l.addView(TextView(a).apply {
        text = tytul
        textSize = if (naglowek) 15f else 19f
        setTypeface(null, when {
            naglowek -> Typeface.BOLD
            kursywa -> Typeface.ITALIC
            else -> Typeface.NORMAL
        })
        setTextColor(if (naglowek) 0xFF6B5B45.toInt() else 0xFF222222.toInt())
    })
    if (opis.isNotBlank()) l.addView(TextView(a).apply {
        text = opis
        textSize = 14f
        setTextColor(0xFF7A6A55.toInt())
    })
    return l
}
