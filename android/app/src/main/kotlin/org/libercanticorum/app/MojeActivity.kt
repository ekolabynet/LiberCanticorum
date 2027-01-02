// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Intent
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.FrameLayout
import androidx.activity.result.contract.ActivityResultContracts
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import org.libercanticorum.core.Paczka
import java.io.File

/**
 * Zaawansowane: „Pobrane na telefonie” (pliki dodane w telefonie – np. nuty z MuseScore) z wysyłką do komputera
 * oraz paczki wczytane do telefonu (z usuwaniem).
 */
class MojeActivity : BazaActivity() {
    private lateinit var bib: Biblioteka
    private val rows = ArrayList<Wiersz>()
    private lateinit var adapter: BaseAdapter

    /** piesn/plik ≥ 0 – pozycja w „Pobranych”; paczka != null – wczytana paczka. */
    private data class Wiersz(val tytul: String, val opis: String, val naglowek: Boolean = false, val piesn: Int = -1,
                              val plik: Int = -1, val paczka: File? = null)

    private val wybierz = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) startActivity(Intent(this, MainActivity::class.java).setAction(Intent.ACTION_VIEW).setData(uri)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "Zaawansowane"
        bib = Biblioteka(this)
        val list = lista()
        val gora = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 4))
            addView(przycisk("📤  Wyślij pobrane do komputera") { wyslijMoje() }, android.widget.LinearLayout.LayoutParams(-1, -2))
            addView(przycisk("📂  Dodaj plik nut z telefonu…", "tonalny") { wybierz.launch(arrayOf("*/*")) },
                    android.widget.LinearLayout.LayoutParams(-1, -2))
            addView(tekst("Na komputerze: Plik → „📦 Import paczki pieśni…”. Pieśni o tym samym tytule program " +
                "zaproponuje dołączyć do istniejących. Dotknij pliku – otwórz; przytrzymaj – usuń.",
                com.google.android.material.R.style.TextAppearance_Material3_BodySmall,
                com.google.android.material.R.attr.colorOnSurfaceVariant))
        }
        list.addHeaderView(gora, null, false)
        adapter = object : BaseAdapter() {
            override fun getCount() = rows.size
            override fun getItem(position: Int) = rows[position]
            override fun getItemId(position: Int) = position.toLong()
            override fun isEnabled(position: Int) = !rows[position].naglowek
            override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View {
                val w = rows[position]
                return karta(w.tytul, w.opis, naglowek = w.naglowek)
            }
        }
        list.adapter = adapter
        list.setOnItemClickListener { _, _, pos, _ -> rows.getOrNull(pos - list.headerViewsCount)?.let { otworz(it) } }
        list.setOnItemLongClickListener { _, _, pos, _ -> rows.getOrNull(pos - list.headerViewsCount)?.let { usun(it) }; true }
        setContentView(list)
    }

    override fun onResume() {
        super.onResume()
        odswiez()
    }

    private fun odswiez() {
        rows.clear()
        rows += Wiersz("📥 Pobrane na telefonie", "", naglowek = true)
        if (bib.moje.exists()) runCatching {
            Paczka(bib.moje).use { p ->
                p.songs.forEachIndexed { i, s ->
                    rows += Wiersz(s.title, s.zalaczniki.joinToString(" · ") { it.nazwa }, piesn = i)
                }
            }
        }
        if (rows.size == 1) rows += Wiersz("Nic jeszcze nie pobrano", "Nuty z MuseScore: w oknie pieśni „Szukaj w MuseScore”, pobierz plik i otwórz go w Liber Canticorum.", naglowek = true)
        rows += Wiersz("🎵 Paczki w telefonie", "", naglowek = true)
        for (f in bib.paczki().filter { it != bib.moje }) runCatching {
            Paczka(f).use { p ->
                val r = when (p.rodzaj) { "baza" -> "Cała baza"; "moje" -> "Z innego telefonu"; else -> "Paczka na występ" }
                rows += Wiersz("$r · ${p.created.take(16).replace('T', ' ')}",
                               "${p.songs.size} pieśni, ${p.zestawy.size} występów · ${f.length() / 1024 / 1024} MB", paczka = f)
            }
        }.onFailure { rows += Wiersz("⚠ Uszkodzona paczka", f.name, paczka = f) }
        adapter.notifyDataSetChanged()
    }

    private fun otworz(w: Wiersz) {
        when {
            w.piesn >= 0 -> startActivity(Intent(this, PiesnActivity::class.java).putExtra("paczka", bib.moje.absolutePath).putExtra("piesn", w.piesn))
            w.paczka != null -> {
                val f = w.paczka
                val zest = runCatching { Paczka(f).use { p -> p.zestawy.map { it.nazwa } } }.getOrDefault(emptyList())
                val opcje = listOf("Przeglądaj utwory tej paczki") + zest.map { "Występ „$it” – do innego występu…" } + "Pieśń z tej paczki – do występu…"
                MaterialAlertDialogBuilder(this).setTitle(w.tytul).setItems(opcje.toTypedArray()) { _, k ->
                    when {
                        k == 0 -> startActivity(Intent(this, SzukajActivity::class.java).putExtra("paczka", f.absolutePath).putExtra("tryb", "teksty").putExtra("tylko", true))
                        k <= zest.size -> DoWystepu.wystep(this, f, k - 1)
                        else -> runCatching { Paczka(f).use { p -> p.songs.map { it.index to it.title } } }.getOrNull()?.let { ps ->
                            MaterialAlertDialogBuilder(this).setTitle("Która pieśń?").setItems(ps.map { it.second }.toTypedArray()) { _, i ->
                                DoWystepu.piesn(this, f, ps[i].first, ps[i].second)
                            }.show()
                        }
                    }
                }.show()
            }
        }
    }

    private fun usun(w: Wiersz) {
        when {
            w.piesn >= 0 -> MaterialAlertDialogBuilder(this).setTitle("Usunąć „${w.tytul}” z pobranych?")
                .setMessage("Znikną pobrane pliki tej pieśni (na komputerze nic się nie zmieni).")
                .setPositiveButton("Usuń") { _, _ -> runCatching { bib.usunZMoich(w.piesn, -1) }; odswiez() }
                .setNegativeButton("Anuluj", null).show()
            w.paczka != null -> MaterialAlertDialogBuilder(this).setTitle("Usunąć paczkę z telefonu?")
                .setMessage("Paczka zniknie z tej aplikacji (razem z występami w niej). Na komputerze nic się nie zmieni.")
                .setPositiveButton("Usuń") { _, _ -> bib.usun(w.paczka); odswiez() }
                .setNegativeButton("Anuluj", null).show()
        }
    }
}
