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
