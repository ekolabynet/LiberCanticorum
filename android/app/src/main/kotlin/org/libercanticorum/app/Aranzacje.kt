// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import org.libercanticorum.core.MusicXml
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Ref
import org.libercanticorum.core.Szukaj
import java.io.File

/**
 * Aranżacje pieśni: każda wersja nut MusicXML tej samej pieśni – z bazy, z paczek, z pobranych i z występów.
 * Domyślna: wybrana ręcznie, a bez wyboru – „1 głos na pięciolinię” (pewne rozpoznanie SATB), potem pierwsza.
 */
object Aranzacje {
    class A(val plik: File, val piesn: Int, val tytul: String, val nazwa: String, val ref: Ref, val zrodlo: String, val uklad: String) {
        val id get() = "${plik.name}|$piesn|$nazwa"
        val opis get() = "$zrodlo · ${MusicXml.opisUkladu(uklad)}"
    }

    private fun prefs(c: Context) = c.getSharedPreferences("aranzacje", Context.MODE_PRIVATE)
    private fun klucz(t: String) = Szukaj.fold(t).trim()

    fun zrodlo(p: Paczka, bib: Biblioteka): String = when {
        p.file == bib.moje -> "Pobrane na telefonie"
        p.file.name.startsWith("moj-wystep-") -> "Występ: " + (p.zestawy.firstOrNull()?.nazwa ?: "")
        p.rodzaj == "baza" -> "Baza"
        else -> p.zestawy.firstOrNull()?.let { z -> z.nazwa + (z.data.ifBlank { null }?.let { " ($it)" } ?: "") } ?: "Paczka z ${p.created.take(10)}"
    }

    /** Układ głosów pliku (zapamiętany po sumie kontrolnej – liczony raz). */
    fun uklad(c: Context, p: Paczka, nazwa: String, ref: Ref): String {
        val k = "u:" + ref.sha256.ifBlank { p.file.name + "/" + ref.plik }
        prefs(c).getString(k, null)?.let { return it }
        val u = runCatching {
            require(ref.rozmiar in 1..MusicXml.LIMIT)
            MusicXml.uklad(MusicXml.tekst(Biblioteka(c).plik(p, ref, nazwa.substringAfterLast('.', "musicxml")).readBytes()))
        }.getOrDefault("?")
        if (u != "?") prefs(c).edit().putString(k, u).apply()
        return u
    }

    /** Aranżacje jednej pieśni z jednej paczki. */
    fun zPiesni(c: Context, p: Paczka, idx: Int, bib: Biblioteka = Biblioteka(c)): List<A> {
        val s = p.songs.getOrNull(idx) ?: return emptyList()
        val zr = zrodlo(p, bib)
        return s.musicxml().map { (n, r) -> A(p.file, idx, s.title, n, r, zr, uklad(c, p, n, r)) }
    }

    /** Wszystkie aranżacje pieśni o tym tytule: najpierw z tej paczki, potem pobrane i inne paczki; bez powtórzeń pliku. */
    fun wszystkie(c: Context, plik: File?, idx: Int?, tytul: String): List<A> {
        val bib = Biblioteka(c)
        val wynik = ArrayList<A>()
        val k = klucz(tytul)
        fun zPaczki(f: File, tylko: Int?) = runCatching {
            Paczka(f).use { p ->
                val idxy = tylko?.let { listOf(it) } ?: p.songs.filter { klucz(it.title) == k }.map { it.index }
                idxy.forEach { i -> wynik += zPiesni(c, p, i, bib) }
            }
        }
        if (plik != null && idx != null) zPaczki(plik, idx)
        val inne = (listOfNotNull(bib.moje.takeIf { it.exists() }, bib.baza()) + bib.paczki()).distinct().filter { it != plik }
        inne.forEach { zPaczki(it, null) }
        return wynik.distinctBy { it.ref.sha256.ifBlank { it.id } }
    }

    fun wybrana(c: Context, tytul: String): String? = prefs(c).getString("w:" + klucz(tytul), null)
    fun wybierz(c: Context, tytul: String, a: A?) = prefs(c).edit().apply {
        if (a == null) remove("w:" + klucz(tytul)) else putString("w:" + klucz(tytul), a.id)
    }.apply()
    fun uzyta(c: Context, a: A) = prefs(c).edit().putLong("t:" + a.id, System.currentTimeMillis()).apply()
    fun kiedy(c: Context, a: A) = prefs(c).getLong("t:" + a.id, 0L)

    /** Domyślna aranżacja z listy. */
    fun domyslna(c: Context, lista: List<A>, tytul: String): A? {
        val w = wybrana(c, tytul)
        return lista.firstOrNull { it.id == w } ?: lista.firstOrNull { it.uklad == "rozdzielone" } ?: lista.firstOrNull()
    }

    /** Kolejność do pokazania: domyślna, potem ostatnio używane, potem reszta. */
    fun porzadek(c: Context, lista: List<A>, tytul: String): List<A> {
        val d = domyslna(c, lista, tytul)
        return lista.sortedWith(compareBy<A> { if (it === d) 0 else 1 }.thenByDescending { kiedy(c, it) })
    }

    /** Wybrana ręcznie aranżacja z innej paczki – gdy plik nadal istnieje i pasuje. */
    fun zWyboru(c: Context, tytul: String): A? {
        val w = wybrana(c, tytul) ?: return null
        val cz = w.split('|'); if (cz.size < 3) return null
        val f = File(Biblioteka(c).dir, cz[0]).takeIf { it.exists() } ?: Biblioteka(c).moje.takeIf { it.name == cz[0] && it.exists() } ?: return null
        val i = cz[1].toIntOrNull() ?: return null
        return runCatching { Paczka(f).use { p -> zPiesni(c, p, i).firstOrNull { it.nazwa == cz.drop(2).joinToString("|") && klucz(it.tytul) == klucz(tytul) } } }.getOrNull()
    }
}
