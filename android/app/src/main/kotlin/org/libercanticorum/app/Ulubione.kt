// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import org.libercanticorum.core.Szukaj

/** Ulubione utwory (po tytule – ta sama pieśń z bazy i z paczek) do szybkiego wyboru. */
object Ulubione {
    private fun sp(c: Context) = c.getSharedPreferences("ulubione", Context.MODE_PRIVATE)
    private fun k(tytul: String) = Szukaj.fold(tytul).trim()

    fun czy(c: Context, tytul: String) = sp(c).contains(k(tytul))
    fun przelacz(c: Context, tytul: String): Boolean {
        val teraz = !czy(c, tytul)
        sp(c).edit().apply { if (teraz) putLong(k(tytul), System.currentTimeMillis()) else remove(k(tytul)) }.apply()
        return teraz
    }
    /** Klucze ulubionych od ostatnio dodanych. */
    fun klucze(c: Context): List<String> = sp(c).all.entries.sortedByDescending { (it.value as? Long) ?: 0L }.map { it.key }
    fun klucz(tytul: String) = k(tytul)
}
