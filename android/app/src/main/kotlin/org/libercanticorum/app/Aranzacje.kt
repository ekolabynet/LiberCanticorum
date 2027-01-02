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

    private fun kluczUkladu(p: Paczka?, ref: Ref) = "u:" + ref.sha256.ifBlank { (p?.file?.name ?: "") + "/" + ref.plik }

    /** Układ głosów z pamięci podręcznej – bez czytania pliku; „?”, gdy jeszcze nieznany. */
    fun ukladZPamieci(c: Context, p: Paczka?, ref: Ref): String = prefs(c).getString(kluczUkladu(p, ref), null) ?: "?"

    /** Zapamiętuje układ głosów pliku (np. po otwarciu nut w oknie nut – tekst MusicXML jest już w pamięci). */
    fun zapamietajUklad(c: Context, sha: String, uklad: String) {
        if (sha.isNotBlank() && uklad != "?") prefs(c).edit().putString("u:$sha", uklad).apply()
    }

    /** Układ głosów pliku: z pamięci podręcznej, a gdy nieznany – czytany z pliku (tylko w tle!). */
    fun uklad(c: Context, p: Paczka, nazwa: String, ref: Ref): String {
        val k = kluczUkladu(p, ref)
        prefs(c).getString(k, null)?.let { return it }
        val u = runCatching {
            require(ref.rozmiar in 1..MusicXml.LIMIT)
            MusicXml.uklad(MusicXml.tekst(Biblioteka(c).plik(p, ref, nazwa.substringAfterLast('.', "musicxml")).readBytes()))
        }.getOrDefault("?")
        if (u != "?") prefs(c).edit().putString(k, u).apply()
        return u
    }

    /** Aranżacje jednej pieśni z jednej paczki; [czytaj] = false – układ tylko z pamięci podręcznej (bez czytania plików). */
    fun zPiesni(c: Context, p: Paczka, idx: Int, bib: Biblioteka = Biblioteka(c), czytaj: Boolean = false): List<A> {
        val s = p.songs.getOrNull(idx) ?: return emptyList()
        val zr = zrodlo(p, bib)
        return s.musicxml().map { (n, r) -> A(p.file, idx, s.title, n, r, zr, if (czytaj) uklad(c, p, n, r) else ukladZPamieci(c, p, r)) }
    }

    /**
     * Wszystkie aranżacje pieśni o tym tytule: najpierw z tej paczki, potem pobrane i inne paczki; bez powtórzeń pliku.
     * Czyta paczki i pliki nut – wywoływać TYLKO w tle i na żądanie. Wynik trafia do pamięci podręcznej ([zPamieci]).
     */
    fun wszystkie(c: Context, plik: File?, idx: Int?, tytul: String): List<A> {
        val bib = Biblioteka(c)
        val wynik = ArrayList<A>()
        val k = klucz(tytul)
        fun zPaczki(f: File, tylko: Int?) = runCatching {
            Paczka(f).use { p ->
                val idxy = tylko?.let { listOf(it) } ?: p.songs.filter { klucz(it.title) == k }.map { it.index }
                idxy.forEach { i -> wynik += zPiesni(c, p, i, bib, czytaj = true) }
            }
        }
        if (plik != null && idx != null) zPaczki(plik, idx)
        val inne = (listOfNotNull(bib.moje.takeIf { it.exists() }, bib.baza()) + bib.paczki()).distinct().filter { it != plik }
        inne.forEach { zPaczki(it, null) }
        return wynik.distinctBy { it.ref.sha256.ifBlank { it.id } }.also { zapiszIndeks(c, tytul, it) }
    }

    private fun zapiszIndeks(c: Context, tytul: String, l: List<A>) {
        val a = org.json.JSONArray()
        l.forEach { x ->
            a.put(org.json.JSONObject().put("plik", x.plik.absolutePath).put("piesn", x.piesn).put("tytul", x.tytul).put("nazwa", x.nazwa)
                .put("ref", x.ref.plik).put("sha", x.ref.sha256).put("rozmiar", x.ref.rozmiar).put("zrodlo", x.zrodlo).put("uklad", x.uklad))
        }
        prefs(c).edit().putString("i:" + klucz(tytul), a.toString()).apply()
    }

    /** Aranżacje z ostatniego szukania (bez czytania paczek); pliki, których już nie ma, pomijane. null – nie szukano. */
    fun zPamieci(c: Context, tytul: String): List<A>? {
        val t = prefs(c).getString("i:" + klucz(tytul), null) ?: return null
        return runCatching {
            val a = org.json.JSONArray(t)
            (0 until a.length()).map { a.getJSONObject(it) }.mapNotNull { o ->
                val f = File(o.getString("plik")).takeIf { it.exists() } ?: return@mapNotNull null
                val ref = Ref(o.getString("ref"), o.optString("sha"), o.optLong("rozmiar"))
                A(f, o.getInt("piesn"), o.optString("tytul"), o.getString("nazwa"), ref, o.optString("zrodlo"),
                    prefs(c).getString(kluczUkladu(null, ref), null) ?: o.optString("uklad", "?"))
            }
        }.getOrNull()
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
        zPamieci(c, tytul)?.firstOrNull { it.id == w || (it.plik == f && it.piesn == i && it.nazwa == cz.drop(2).joinToString("|")) }?.let { return it }
        return runCatching { Paczka(f).use { p -> zPiesni(c, p, i).firstOrNull { it.nazwa == cz.drop(2).joinToString("|") && klucz(it.tytul) == klucz(tytul) } } }.getOrNull()
    }
}
