// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.io.ByteArrayInputStream
import java.util.zip.ZipInputStream

/** Tekst MusicXML z pliku .musicxml / .xml albo skompresowanego .mxl (ZIP z META-INF/container.xml). */
object MusicXml {
    const val LIMIT = 40L * 1024 * 1024

    fun tekst(dane: ByteArray): String {
        val zip = dane.size > 4 && dane[0] == 'P'.code.toByte() && dane[1] == 'K'.code.toByte()
        val xml = if (zip) zRozpakowaniem(dane) else dane
        val s = String(xml, Charsets.UTF_8).removePrefix("\uFEFF")
        require(s.contains("<score-partwise") || s.contains("<score-timewise")) { "To nie jest plik MusicXML." }
        return s
    }

    private fun zRozpakowaniem(dane: ByteArray): ByteArray {
        val pliki = LinkedHashMap<String, ByteArray>()
        ZipInputStream(ByteArrayInputStream(dane)).use { z ->
            var suma = 0L
            while (true) {
                val e = z.nextEntry ?: break
                if (e.isDirectory) continue
                val n = e.name
                if (n != "META-INF/container.xml" && !(n.endsWith(".xml") || n.endsWith(".musicxml"))) continue
                val b = z.readBytes()
                suma += b.size
                require(suma <= LIMIT) { "Plik MusicXML jest za duży." }
                pliki[n] = b
            }
        }
        val glowny = pliki["META-INF/container.xml"]?.let { c ->
            Regex("full-path=\"([^\"]+)\"").find(String(c, Charsets.UTF_8))?.groupValues?.get(1)
        }
        return glowny?.let { pliki[it] }
            ?: pliki.entries.firstOrNull { !it.key.startsWith("META-INF/") }?.value
            ?: throw IllegalArgumentException("W pliku .mxl nie ma nut MusicXML.")
    }

    /**
     * Układ głosów: „rozdzielone” – każdy głos na własnej pięciolinii (pewne rozpoznanie S, A, T, B),
     * „polaczone” – dwa głosy na jednej pięciolinii, „jeden” – jeden głos (melodia).
     */
    fun uklad(xml: String): String {
        val czesci = Regex("<part\\s[^>]*>([\\s\\S]*?)</part>").findAll(xml).map { it.groupValues[1] }.toList()
        var glosy = 0
        for (c in czesci) {
            val pary = HashMap<String, MutableSet<String>>()
            Regex("<note[\\s>][\\s\\S]*?</note>").findAll(c).forEach { n ->
                val t = n.value
                if (!t.contains("<pitch>")) return@forEach
                val v = Regex("<voice>\\s*([^<]+?)\\s*</voice>").find(t)?.groupValues?.get(1) ?: "1"
                val s = Regex("<staff>\\s*([^<]+?)\\s*</staff>").find(t)?.groupValues?.get(1) ?: "1"
                pary.getOrPut(s) { HashSet() } += v
            }
            if (pary.values.any { it.size > 1 }) return "polaczone"
            glosy += pary.size
        }
        return if (glosy >= 2) "rozdzielone" else "jeden"
    }

    fun opisUkladu(u: String) = when (u) { "rozdzielone" -> "1 głos na pięciolinię"; "polaczone" -> "głosy połączone"; "jeden" -> "jedna linia"; else -> "układ głosów jeszcze nieznany" }

    /** Czy w nutach są akordy (symbole harmonii) – wtedy domyślnie widok „melodia z akordami”. */
    fun maAkordy(xml: String): Boolean = xml.contains("<harmony")

    /** Podpis transpozycji (−6…+6 półtonów) do paska pod nutami. */
    fun opis(polTony: Int): String = when {
        polTony == 0 -> "bez transpozycji"
        polTony > 0 -> "+$polTony półt."
        else -> "$polTony półt."
    }
}
