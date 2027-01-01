// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

/**
 * Grupowanie pieśni na liście: drzewo kategorii (części stałe, okresy liturgiczne, pieśni, śpiewniki),
 * tagi, śpiewnik albo alfabet. Pieśń może być w kilku grupach (np. w kategorii i w śpiewniku).
 */
object Kategorie {
    val OKRESY = listOf("Adwent", "Boże Narodzenie", "Wielki Post", "Triduum Paschalne", "Wielkanoc",
        "Zesłanie Ducha Świętego", "Okres zwykły")
    val CZESCI = listOf("Części stałe Mszy", "Psalmy i śpiewy przed Ewangelią")

    const val CZESCI_STALE = "Części stałe"
    const val OKRESY_LIT = "Okresy liturgiczne"
    const val PIESNI = "Pieśni"
    const val SPIEWNIKI = "Śpiewniki"
    const val BEZ = "Bez kategorii"

    /** Ścieżki grup dla pieśni: listy [dział, podgrupa] (albo [grupa] przy płaskim grupowaniu). */
    fun sciezki(s: Piesn, wg: String, tagi: List<String>): List<List<String>> = when (wg) {
        "tagi" -> tagi.ifEmpty { listOf("Bez tagu") }.map { listOf(it) }
        "spiewnik" -> spiewniki(s).ifEmpty { listOf("Bez śpiewnika") }.map { listOf(it) }
        "alfabet" -> listOf(listOf(s.title.trim().firstOrNull()?.uppercaseChar()?.let { if (it.isLetter()) it.toString() else "#" } ?: "#"))
        else -> {
            val k = s.kategoria
            val dzial = when {
                k.isBlank() -> PIESNI
                CZESCI.any { it.equals(k, true) } || Szukaj.fold(k).contains("czesci stale") -> CZESCI_STALE
                OKRESY.any { it.equals(k, true) } -> OKRESY_LIT
                else -> PIESNI
            }
            listOf(listOf(dzial, k.ifBlank { BEZ })) + spiewniki(s).map { listOf(SPIEWNIKI, it) }
        }
    }

    fun spiewniki(s: Piesn) = s.spiewnik.split(';').map { it.trim() }.filter { it.isNotEmpty() }

    /** Kolejność działów i podgrup: działy jak w programie, okresy wg roku liturgicznego, reszta alfabetycznie. */
    fun porzadek(sciezka: List<String>): String {
        val dzialy = listOf(CZESCI_STALE, OKRESY_LIT, PIESNI, SPIEWNIKI)
        val d = dzialy.indexOf(sciezka[0]).let { if (it < 0) 9 else it }
        if (sciezka.size < 2) return "%d".format(d)
        val p = sciezka[1]
        val w = when {
            p == BEZ -> "zz"
            sciezka[0] == OKRESY_LIT -> "%02d".format(OKRESY.indexOfFirst { it.equals(p, true) }.let { if (it < 0) 99 else it })
            sciezka[0] == CZESCI_STALE -> "%02d".format(CZESCI.indexOfFirst { it.equals(p, true) }.let { if (it < 0) 99 else it })
            else -> "m" + Szukaj.fold(p)
        }
        return "%d/%s".format(d, w)
    }
}
