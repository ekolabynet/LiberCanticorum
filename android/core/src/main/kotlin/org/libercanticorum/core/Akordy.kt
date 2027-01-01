// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

/** Akordy ułożone z brzmiących dźwięków (np. czterogłosu) – nazwa akordu, polskie nazwy (H, B), transpozycja. */
object Akordy {
    data class Akord(val pryma: Int, val rodzaj: String, val bas: Int)

    private val WZORY = listOf(
        "" to listOf(0, 4, 7), "m" to listOf(0, 3, 7), "7" to listOf(0, 4, 7, 10), "maj7" to listOf(0, 4, 7, 11),
        "m7" to listOf(0, 3, 7, 10), "dim" to listOf(0, 3, 6), "m7b5" to listOf(0, 3, 6, 10), "+" to listOf(0, 4, 8),
        "sus4" to listOf(0, 5, 7), "" to listOf(0, 4), "m" to listOf(0, 3), "7" to listOf(0, 4, 10), "" to listOf(0, 7),
    )

    /** Akord z wysokości MIDI albo null (mniej niż dwie różne klasy dźwięków, niejednoznaczne). */
    fun rozpoznaj(wys: List<Int>): Akord? {
        val pcs = wys.map { ((it % 12) + 12) % 12 }.distinct()
        if (pcs.size < 2) return null
        val bas = ((wys.min() % 12) + 12) % 12
        var best: Pair<Akord, Double>? = null
        for (r in pcs) WZORY.forEachIndexed { i, (rodzaj, iv) ->
            val rel = pcs.map { (it - r + 12) % 12 }
            val traf = rel.count { it in iv }
            val wynik = traf * 2.0 - (rel.size - traf) * 3 - (iv.size - traf) * 1.2 + (if (r == bas) 0.6 else 0.0) - i * 0.01
            if (best == null || wynik > best!!.second) best = Akord(r, rodzaj, bas) to wynik
        }
        return best?.takeIf { it.second > 1 }?.first
    }

    private val KRZYZ = listOf("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
    private val MIESZ = listOf("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")

    fun dzwiek(pc: Int, polskie: Boolean, krzyzyki: Boolean = false): String {
        val n = (if (krzyzyki) KRZYZ else MIESZ)[((pc % 12) + 12) % 12]
        if (!polskie) return n
        return when (n) { "B" -> "H"; "Bb" -> "B"; "A#" -> "B"; else -> n }
    }

    fun nazwa(a: Akord, transpozycja: Int = 0, polskie: Boolean = true): String {
        val r = a.pryma + transpozycja; val b = a.bas + transpozycja
        return dzwiek(r, polskie) + a.rodzaj + if (a.bas != a.pryma) "/" + dzwiek(b, polskie) else ""
    }

    /**
     * Akordy z pliku MIDI na każdą miarę taktu, gdy zmienia się harmonia: lista taktów, w każdym akordy
     * (miara → akord). Perkusja pominięta.
     */
    fun zMidi(m: Midi): List<List<Pair<Int, Akord>>> {
        val nuty = m.nuty().filter { it.kanal != 9 }
        if (nuty.isEmpty() || m.division <= 0) return emptyList()
        val (licznik, mianownik) = m.metrum()
        var miara = (m.division * 4L shr mianownik).coerceAtLeast(1)
        var miarWTakcie = licznik
        if (mianownik == 3 && licznik % 3 == 0) { miara *= 3; miarWTakcie = licznik / 3 }      // 6/8, 9/8, 12/8
        val takt = miara * miarWTakcie
        val koniec = nuty.maxOf { it.koniec }
        val wejscia = nuty.map { it.start }.toHashSet()
        val wynik = ArrayList<List<Pair<Int, Akord>>>()
        var poprz: Akord? = null
        var t0 = 0L
        while (t0 < koniec && wynik.size < 2000) {
            val w = ArrayList<Pair<Int, Akord>>()
            for (i in 0 until miarWTakcie) {
                val t = t0 + i * miara
                if (nuty.none { it.start == t } && i > 0 && t !in wejscia) continue
                val a = rozpoznaj(nuty.filter { it.start <= t && it.koniec > t }.map { it.wys }) ?: continue
                if (a == poprz) continue
                poprz = a; w += i to a
            }
            wynik += w
            t0 += takt
        }
        return wynik
    }
}
