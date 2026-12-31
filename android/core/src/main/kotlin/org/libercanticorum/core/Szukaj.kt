// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.text.Normalizer

/** Wyszukiwanie pieśni jak w programie na komputerze: bez wielkości liter i polskich znaków, po tytule i słowach. */
object Szukaj {
    private val MARKS = Regex("\\p{M}+")

    fun fold(t: String): String =
        MARKS.replace(Normalizer.normalize(t.lowercase().replace('ł', 'l'), Normalizer.Form.NFD), "")

    /** Indeks pieśni: złożony raz tekst do przeszukiwania (tytuł, refren, zwrotki, źródło, tagi). */
    class Indeks(songs: List<Piesn>) {
        private val items = songs.map { s ->
            s to fold(listOf(s.title, Teksty.plain(s.refren), Teksty.plain(s.zwrotki), s.zrodlo, s.tagi).joinToString(" "))
        }
        private val titles = songs.associate { it.index to fold(it.title) }

        /** Pieśni pasujące do wszystkich słów zapytania; najpierw te, których tytuł zaczyna się od zapytania. */
        fun szukaj(query: String): List<Piesn> {
            val words = fold(query).split(Regex("\\s+")).filter { it.isNotEmpty() }
            val all = items.filter { (_, t) -> words.all { it in t } }.map { it.first }
            val q = words.joinToString(" ")
            return all.sortedWith(compareBy<Piesn>({ if (q.isNotEmpty() && titles[it.index]!!.startsWith(q)) 0 else 1 },
                                                   { titles[it.index] }))
        }
    }
}
