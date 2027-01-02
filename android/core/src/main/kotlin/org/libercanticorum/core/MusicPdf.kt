// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.io.ByteArrayOutputStream
import java.util.zip.Inflater

/**
 * Music PDF: nuty PDF z załączonymi w środku plikami (PDF „embedded files”) – MusicXML (.mxl), MIDI, MP3 całości
 * i głosów, opis „music-pdf.json”. Tworzy go program na komputerze (pypdf, zwykła tablica xref).
 *
 * Czytnik jest celowo mały i ostrożny: tylko obiekty zapisane wprost (bez strumieni obiektów), strumienie bez filtra
 * albo FlateDecode, limity wielkości. PDF, którego nie umie przeczytać, traktuje jak zwykłe nuty (bez załączników).
 */
object MusicPdf {
    const val FORMAT = "liber-canticorum-music-pdf"
    const val OPIS = "music-pdf.json"
    const val MAX_PLIK = 64L * 1024 * 1024
    private const val MAX_PDF = 200L * 1024 * 1024

    private class Obj(val dict: String, val dane: IntRange?)

    /** Załączniki: nazwa pliku → bajty (pusta mapa, gdy ich nie ma albo PDF jest w innym zapisie). */
    fun zalaczniki(pdf: ByteArray): Map<String, ByteArray> = runCatching { czytaj(pdf) }.getOrDefault(emptyMap())

    /** Czy to Music PDF (albo PDF z MusicXML w środku). */
    fun jest(pdf: ByteArray): Boolean = zalaczniki(pdf).keys.any { it == OPIS || it.lowercase().let { n -> n.endsWith(".mxl") || n.endsWith(".musicxml") } }

    private fun czytaj(pdf: ByteArray): Map<String, ByteArray> {
        if (pdf.size < 16 || pdf.size > MAX_PDF || !String(pdf, 0, 5, Charsets.ISO_8859_1).startsWith("%PDF")) return emptyMap()
        val s = String(pdf, Charsets.ISO_8859_1)                 // 1 bajt = 1 znak: pozycje zgodne z tablicą bajtów
        if (!s.contains("/EmbeddedFile")) return emptyMap()
        val starty = Regex("(?<![0-9])(\\d{1,7})\\s+(\\d{1,5})\\s+obj\\b").findAll(s).map { it.groupValues[1].toInt() to it }.toList()
        val obiekty = HashMap<Int, Obj>()
        starty.forEachIndexed { i, (nr, m) ->
            val od = m.range.last + 1
            val koniec = if (i + 1 < starty.size) starty[i + 1].second.range.first else s.length
            val fragment = s.substring(od, koniec)
            val st = Regex(">>\\s*stream(\\r\\n|\\n|\\r)").find(fragment)
            obiekty[nr] = if (st == null) Obj(fragment.substringBefore("endobj"), null)
            else Obj(fragment.substring(0, st.range.first + 2), (od + st.range.last + 1) until koniec)
        }
        fun liczba(t: String?): Long? {
            t ?: return null
            Regex("^\\s*(\\d+)\\s+\\d+\\s+R").find(t)?.let { r -> return obiekty[r.groupValues[1].toInt()]?.dict?.trim()?.toLongOrNull() }
            return Regex("^\\s*(\\d+)").find(t)?.groupValues?.get(1)?.toLongOrNull()
        }
        fun strumien(nr: Int): ByteArray? {
            val o = obiekty[nr] ?: return null
            val zakres = o.dane ?: return null
            val dl = liczba(o.dict.substringAfter("/Length", "").takeIf { o.dict.contains("/Length") }) ?: return null
            if (dl < 0 || dl > MAX_PLIK || zakres.first + dl > pdf.size) return null
            val surowe = pdf.copyOfRange(zakres.first, (zakres.first + dl).toInt())
            return when {
                Regex("/Filter\\s*/FlateDecode").containsMatchIn(o.dict) -> inflate(surowe)
                o.dict.contains("/Filter") -> null                         // inne filtry – pomijamy
                else -> surowe
            }
        }
        val wynik = LinkedHashMap<String, ByteArray>()
        for ((_, o) in obiekty) {
            val d = o.dict
            if (!d.contains("/EF")) continue
            val ef = Regex("/EF\\s*<<[^>]*?/(?:UF|F)\\s+(\\d+)\\s+\\d+\\s+R").find(d) ?: continue
            val nazwa = (nazwaPola(d, "UF") ?: nazwaPola(d, "F") ?: continue).substringAfterLast('/').substringAfterLast('\\')
            if (nazwa.isBlank() || wynik.containsKey(nazwa)) continue
            strumien(ef.groupValues[1].toInt())?.let { wynik[nazwa] = it }
        }
        return wynik
    }

    /** Wartość /UF albo /F: napis (…) albo <hex>, także UTF-16 ze znacznikiem BOM. */
    private fun nazwaPola(d: String, pole: String): String? {
        val i = Regex("/$pole\\s*([(<])").find(d) ?: return null
        val start = i.range.last
        val bajty = ByteArrayOutputStream()
        if (d[start] == '<') {
            val hex = d.substring(start + 1).substringBefore('>').filter { it.isLetterOrDigit() }
            hex.chunked(2).forEach { bajty.write(it.padEnd(2, '0').toInt(16)) }
        } else {
            var k = start + 1; var glab = 1
            while (k < d.length) {
                val c = d[k]
                when {
                    c == '\\' && k + 1 < d.length -> {
                        val n = d[k + 1]
                        if (n in '0'..'7') {
                            var j = k + 1; var v = 0
                            while (j < d.length && j < k + 4 && d[j] in '0'..'7') { v = v * 8 + (d[j] - '0'); j++ }
                            bajty.write(v and 0xFF); k = j; continue
                        }
                        bajty.write(when (n) { 'n' -> 10; 'r' -> 13; 't' -> 9; 'b' -> 8; 'f' -> 12; else -> n.code and 0xFF })
                        k += 2; continue
                    }
                    c == '(' -> glab++
                    c == ')' -> { glab--; if (glab == 0) break }
                }
                bajty.write(c.code and 0xFF); k++
            }
        }
        val b = bajty.toByteArray()
        return if (b.size >= 2 && b[0] == 0xFE.toByte() && b[1] == 0xFF.toByte()) String(b, 2, b.size - 2, Charsets.UTF_16BE)
        else String(b, Charsets.ISO_8859_1)
    }

    private fun inflate(b: ByteArray): ByteArray? {
        val inf = Inflater()
        return try {
            inf.setInput(b)
            val out = ByteArrayOutputStream()
            val buf = ByteArray(64 * 1024)
            while (!inf.finished()) {
                val n = inf.inflate(buf)
                if (n == 0 && (inf.needsInput() || inf.needsDictionary())) break
                out.write(buf, 0, n)
                if (out.size() > MAX_PLIK) return null
            }
            out.toByteArray()
        } catch (e: Exception) { null } finally { inf.end() }
    }

    /** Głosy z opisu: (nazwa głosu, nazwa pliku MP3). */
    fun glosy(z: Map<String, ByteArray>): List<Pair<String, String>> = runCatching {
        val o = Json.parse(String(z[OPIS] ?: return emptyList(), Charsets.UTF_8)) as Map<*, *>
        (o["glosy"] as? List<*>).orEmpty().mapNotNull { g -> (g as? Map<*, *>)?.let { (it["nazwa"] as? String ?: "") to (it["plik"] as? String ?: return@mapNotNull null) } }
    }.getOrDefault(emptyList())
}
