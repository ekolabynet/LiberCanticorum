// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.time.DayOfWeek
import java.time.LocalDate

/** Kalendarz liturgiczny bez internetu – jak w programie na komputerze (modul_liturgia): okres, rok A/B/C, I/II. */
object Liturgia {
    data class Dzien(val data: LocalDate, val okres: String, val rokNiedzielny: String, val rokPowszedni: String) {
        val opis get() = "$okres, rok $rokNiedzielny, $rokPowszedni"
        /** Kategoria pieśni w bazie pasująca do okresu (do podpowiedzi). */
        val kategoria get() = OKRES_KATEGORIA[okres] ?: ""
    }

    /** Sekcja liturgii dnia (antyfona, czytanie, psalm z refrenem, aklamacja z wersetem, Ewangelia…). */
    data class Sekcja(val klucz: String, val naglowek: String, val sigla: String, val tekst: String, val refren: String, val werset: String)
    data class Teksty(val data: String, val dzien: String, val kolor: String, val zrodlo: String, val sekcje: List<Sekcja>)

    val KOLEJNOSC = listOf("ant_wej", "kolekta", "czyt1", "psalm", "czyt2", "sekwencja", "aklamacja", "ewangelia",
        "offert", "dary", "prefacja", "ant_kom", "po_kom")

    private val POMIN = setOf("ktory", "ktora", "ktore", "ktorzy", "ponie", "przez", "tylko", "twoje", "twoja", "twoim",
        "swoje", "swego", "swoim", "jestem", "jestes", "bedzie", "bardzo", "wszyscy", "wszystko", "zawsze", "niech", "kiedy",
        "tobie", "ciebie", "naszym", "naszej", "nasze", "wasze", "waszym", "ponad", "potem", "jezus", "panie", "alleluja")

    private fun slowa(t: String) = Szukaj.fold(t).split(Regex("[^a-z]+")).filter { it.length >= 5 && it !in POMIN }
        .map { it.take(6) }.toSet()                        // prosty rdzeń: 6 pierwszych liter

    /**
     * Pieśni do dnia: kategoria okresu (bonus) i słowa wspólne z tekstami liturgii (rzadsze słowa ważą więcej;
     * refren psalmu i aklamacja – podwójnie). Części stałe Mszy pominięte. → (pieśń, wynik) od najlepszej.
     */
    fun propozycje(piesni: List<Piesn>, teksty: Teksty?, kategoria: String, limit: Int = 30): List<Pair<Piesn, Double>> {
        val zbiory = piesni.filter { !Szukaj.fold(it.kategoria).contains("czesci stale") }
            .map { it to slowa(it.title + " " + it.refren + " " + it.zwrotki) }
        val df = HashMap<String, Int>(); zbiory.forEach { (_, s) -> s.forEach { df[it] = (df[it] ?: 0) + 1 } }
        val n = zbiory.size.coerceAtLeast(1)
        val lit = HashMap<String, Double>()
        teksty?.sekcje?.forEach { s ->
            val w = if (s.klucz in setOf("psalm", "aklamacja", "ewangelia", "ant_wej", "ant_kom")) 1.5 else 1.0
            slowa(s.tekst).forEach { lit[it] = maxOf(lit[it] ?: 0.0, w) }
            slowa(s.refren + " " + s.werset).forEach { lit[it] = 2.5 }
        }
        return zbiory.map { (p, s) ->
            var wynik = s.sumOf { t -> (lit[t] ?: 0.0) * kotlin.math.ln(1.0 + n.toDouble() / (df[t] ?: 1)) } / (1 + 0.1 * kotlin.math.sqrt(s.size.toDouble()))
            if (kategoria.isNotBlank() && p.kategoria.equals(kategoria, true)) wynik += 3.0
            p to wynik
        }.filter { it.second > 0.5 }.sortedByDescending { it.second }.take(limit)
    }

    val OKRES_KATEGORIA = mapOf("Adwent" to "Adwent", "Okres Narodzenia Pańskiego" to "Boże Narodzenie",
        "Wielki Post" to "Wielki Post", "Triduum Paschalne" to "Triduum Paschalne", "Okres wielkanocny" to "Wielkanoc",
        "Okres zwykły" to "Okres zwykły")

    /** Niedziela Wielkanocna (algorytm Meeusa/Jonesa/Butchera). */
    fun wielkanoc(rok: Int): LocalDate {
        val a = rok % 19; val b = rok / 100; val c = rok % 100
        val d = b / 4; val e = b % 4; val f = (b + 8) / 25; val g = (b - f + 1) / 3
        val h = (19 * a + b - d - g + 15) % 30
        val i = c / 4; val k = c % 4
        val l = (32 + 2 * e + 2 * i - h - k) % 7
        val m = (a + 11 * h + 22 * l) / 451
        val mies = (h + l - 7 * m + 114) / 31
        val dzien = ((h + l - 7 * m + 114) % 31) + 1
        return LocalDate.of(rok, mies, dzien)
    }

    /** I niedziela Adwentu: czwarta niedziela przed Bożym Narodzeniem. */
    fun poczatekAdwentu(rok: Int): LocalDate {
        val bn = LocalDate.of(rok, 12, 25)
        val wstecz = ((bn.dayOfWeek.value % 7).takeIf { it != 0 } ?: 7).toLong()      // ostatnia niedziela przed 25 XII
        return bn.minusDays(wstecz).minusWeeks(3)
    }

    /** Chrzest Pański: niedziela po 6 stycznia. */
    fun chrzestPanski(rok: Int): LocalDate {
        var d = LocalDate.of(rok, 1, 7)
        while (d.dayOfWeek != DayOfWeek.SUNDAY) d = d.plusDays(1)
        return d
    }

    fun dzien(d: LocalDate): Dzien {
        val w = wielkanoc(d.year)
        val adw = poczatekAdwentu(d.year)
        val rokLit = if (!d.isBefore(adw)) d.year + 1 else d.year
        val okres = when {
            !d.isBefore(adw) && d.isBefore(LocalDate.of(d.year, 12, 25)) -> "Adwent"
            !d.isBefore(LocalDate.of(d.year, 12, 25)) || !d.isAfter(chrzestPanski(d.year)) -> "Okres Narodzenia Pańskiego"
            !d.isBefore(w.minusDays(46)) && d.isBefore(w.minusDays(3)) -> "Wielki Post"
            !d.isBefore(w.minusDays(3)) && !d.isAfter(w) -> "Triduum Paschalne"
            d.isAfter(w) && !d.isAfter(w.plusDays(49)) -> "Okres wielkanocny"
            else -> "Okres zwykły"
        }
        val rn = when (rokLit % 3) { 1 -> "A"; 2 -> "B"; else -> "C" }
        val rp = if (rokLit % 2 == 1) "I" else "II"
        return Dzien(d, okres, rn, rp)
    }
}
