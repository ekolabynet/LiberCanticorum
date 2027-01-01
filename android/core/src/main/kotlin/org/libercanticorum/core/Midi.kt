// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.io.ByteArrayOutputStream

/**
 * Plik MIDI do nauki głosów: odczyt, rozpoznanie głosów (S, A, T, B), a potem nowy plik z wybraną głośnością
 * każdego głosu, brzmieniem (General MIDI), tempem i metronomem. Każdy głos dostaje własny kanał – także gdy
 * w oryginale wszystkie głosy grają na jednym (np. MIDI z nut MusicXML).
 */
class Midi private constructor(val format: Int, val division: Int, private val tracks: List<List<Zd>>) {
    /** Zdarzenie: odstęp w taktach zegara i pełne bajty (ze statusem, bez skrótów „running status”). */
    class Zd(val delta: Long, val b: ByteArray)

    /** Głos = ścieżka i kanał z nutami. [rodzaj]: S, A, T, B albo „” (nierozpoznany). */
    data class Glos(val nr: Int, val sciezka: Int, val kanal: Int, val nazwa: String, val rodzaj: String, val srednia: Double, val nut: Int)

    /** Ustawienia odtwarzania: głośność 0…127 dla każdego głosu (wg [Glos.nr]), brzmienie GM (null – jak w pliku). */
    data class Ustaw(
        val glosnosc: Map<Int, Int> = emptyMap(),
        val brzmienie: Int? = null,
        val brzmienieMoje: Pair<Int, Int>? = null,    // (nr głosu, brzmienie) – „mój głos” innym instrumentem
        val tempo: Double = 1.0,
        val metronom: Boolean = false,
    )

    val glosy: List<Glos> = rozpoznaj()

    private fun rozpoznaj(): List<Glos> {
        data class Zbior(var suma: Long = 0, var n: Int = 0)
        val wynik = ArrayList<Glos>()
        tracks.forEachIndexed { ti, t ->
            val nazwaSc = t.firstOrNull { it.b.size > 2 && it.b[0] == 0xFF.toByte() && it.b[1] == 3.toByte() }
                ?.let { String(meta(it.b), Charsets.UTF_8).trim() } ?: ""
            val kanaly = LinkedHashMap<Int, Zbior>()
            for (e in t) {
                val s = e.b[0].toInt() and 0xFF
                if (s in 0x90..0x9F && e.b.size >= 3 && e.b[2] != 0.toByte()) {
                    val z = kanaly.getOrPut(s and 0x0F) { Zbior() }
                    z.suma += e.b[1]; z.n++
                }
            }
            for ((ch, z) in kanaly) {
                val nazwa = when {
                    nazwaSc.isNotBlank() && kanaly.size == 1 -> nazwaSc
                    nazwaSc.isNotBlank() -> "$nazwaSc (kanał ${ch + 1})"
                    ch == 9 -> "Perkusja"
                    else -> "Głos ${wynik.size + 1}"
                }
                wynik += Glos(wynik.size, ti, ch, nazwa, rodzajZNazwy(nazwa), z.suma.toDouble() / z.n, z.n)
            }
        }
        // bez nazw: 2–4 głosy (bez perkusji) od najwyższego – S, A, T, B
        val melodyczne = wynik.filter { it.kanal != 9 }
        if (melodyczne.none { it.rodzaj.isNotEmpty() } && melodyczne.size in 2..4) {
            val kolej = when (melodyczne.size) { 2 -> "SA"; 3 -> "SAB"; else -> "SATB" }
            melodyczne.sortedByDescending { it.srednia }.forEachIndexed { i, g ->
                wynik[g.nr] = g.copy(rodzaj = kolej[i].toString(), nazwa = if (g.nazwa.startsWith("Głos ")) NAZWY.getValue(kolej[i].toString()) else g.nazwa)
            }
        }
        return wynik
    }

    /** Nowy plik MIDI z ustawieniami [u]. */
    fun zapisz(u: Ustaw): ByteArray {
        // nowy kanał dla każdego głosu (perkusja zostaje na 10.)
        val wolne = (0..15).filter { it != 9 }
        val kanal = HashMap<Pair<Int, Int>, Int>()
        var k = 0
        for (g in glosy) kanal[g.sciezka to g.kanal] = if (g.kanal == 9) 9 else wolne[k++ % wolne.size]
        val glosKanalu = glosy.associateBy { kanal.getValue(it.sciezka to it.kanal) }

        var maTempo = false
        val nowe = tracks.mapIndexed { ti, t ->
            val out = ArrayList<Zd>()
            val start = ArrayList<Zd>()
            for ((para, nk) in kanal) if (para.first == ti) {
                val g = glosKanalu.getValue(nk)
                val vol = (u.glosnosc[g.nr] ?: 100).coerceIn(0, 127)
                val prog = if (u.brzmienieMoje?.first == g.nr) u.brzmienieMoje.second else u.brzmienie
                if (prog != null && nk != 9) start += Zd(0, byteArrayOf((0xC0 or nk).toByte(), prog.coerceIn(0, 127).toByte()))
                start += Zd(0, byteArrayOf((0xB0 or nk).toByte(), 7, vol.toByte()))
            }
            var zaleglosc = 0L                 // odstęp pominiętych zdarzeń przechodzi na następne
            var wstawiono = false
            for (e in t) {
                val st = e.b[0].toInt() and 0xFF
                val koniecSc = st == 0xFF && e.b.size > 1 && e.b[1] == 0x2F.toByte()
                if (!wstawiono && (st < 0xF0 || koniecSc)) { out += start; wstawiono = true }   // po nazwie ścieżki, przed nutami
                val d = e.delta + zaleglosc
                zaleglosc = 0
                val r = dodaj(out, e, d, u, kanal, ti)
                if (r == null) zaleglosc = d else maTempo = maTempo || r
            }
            if (!wstawiono) out += start
            out as List<Zd>
        }.toMutableList()

        if (!maTempo && nowe.isNotEmpty()) {
            val us = (500000 / u.tempo).toInt().coerceIn(1, 0xFFFFFF)
            nowe[0] = listOf(Zd(0, byteArrayOf(0xFF.toByte(), 0x51, 3, (us shr 16).toByte(), (us shr 8).toByte(), us.toByte()))) + nowe[0]
        }
        if (u.metronom && division > 0) nowe.add(metronom())

        val bo = ByteArrayOutputStream()
        bo.write("MThd".toByteArray()); int32(bo, 6); int16(bo, if (nowe.size > 1) 1 else format); int16(bo, nowe.size); int16(bo, division)
        for (t in nowe) {
            val tb = ByteArrayOutputStream()
            var koniec = false
            for (e in t) { vlq(tb, e.delta); tb.write(e.b); if (e.b[0] == 0xFF.toByte() && e.b[1] == 0x2F.toByte()) koniec = true }
            if (!koniec) { vlq(tb, 0); tb.write(byteArrayOf(0xFF.toByte(), 0x2F, 0)) }
            bo.write("MTrk".toByteArray()); int32(bo, tb.size()); bo.write(tb.toByteArray())
        }
        return bo.toByteArray()
    }

    /** Dopisuje zdarzenie po zmianach; null – pominięte, true – to było tempo. */
    private fun dodaj(out: MutableList<Zd>, e: Zd, d: Long, u: Ustaw, kanal: Map<Pair<Int, Int>, Int>, ti: Int): Boolean? {
        val s = e.b[0].toInt() and 0xFF
        if (s == 0xFF && e.b.size >= 6 && e.b[1] == 0x51.toByte()) {
            val us = ((e.b[3].toInt() and 0xFF) shl 16) or ((e.b[4].toInt() and 0xFF) shl 8) or (e.b[5].toInt() and 0xFF)
            val n = (us / u.tempo).toInt().coerceIn(1, 0xFFFFFF)
            out += Zd(d, byteArrayOf(0xFF.toByte(), 0x51, 3, (n shr 16).toByte(), (n shr 8).toByte(), n.toByte()))
            return true
        }
        if (s < 0x80 || s >= 0xF0) { out += Zd(d, e.b); return false }
        val ch = s and 0x0F
        val typ = s and 0xF0
        val nk = kanal[ti to ch] ?: ch
        val b = e.b.copyOf().also { it[0] = (typ or nk).toByte() }
        if (typ == 0xB0 && b.size >= 3 && b[1].toInt() == 7) return null                          // głośność – nasza
        if (u.brzmienie != null && nk != 9 && (typ == 0xC0 || (typ == 0xB0 && (b[1].toInt() == 0 || b[1].toInt() == 32)))) return null
        out += Zd(d, b)
        return false
    }

    private fun metronom(): List<Zd> {
        // metrum (z pierwszego oznaczenia; domyślnie 4/4) i długość utworu
        var licznik = 4; var mianownik = 2
        val ts = tracks.asSequence().flatten().firstOrNull { it.b.size >= 5 && it.b[0] == 0xFF.toByte() && it.b[1] == 0x58.toByte() }
        if (ts != null) { licznik = (ts.b[3].toInt() and 0xFF).coerceIn(1, 32); mianownik = (ts.b[4].toInt() and 0xFF).coerceIn(0, 6) }
        val koniec = tracks.maxOfOrNull { t -> t.sumOf { it.delta } } ?: 0L
        val miara = (division * 4L shr mianownik).coerceAtLeast(1)
        val krotko = (miara / 4).coerceAtLeast(1)
        val out = ArrayList<Zd>()
        out += Zd(0, byteArrayOf(0xFF.toByte(), 0x03, 8) + "Metronom".toByteArray())
        var t = 0L; var poprz = 0L; var nr = 0
        while (t < koniec) {
            val nuta: Byte = if (nr % licznik == 0) 76 else 77
            val sila: Byte = if (nr % licznik == 0) 110 else 75
            out += Zd(t - poprz, byteArrayOf(0x99.toByte(), nuta, sila))
            out += Zd(krotko, byteArrayOf(0x89.toByte(), nuta, 0))
            poprz = t + krotko
            t += miara; nr++
        }
        return out
    }

    companion object {
        const val LIMIT = 8 * 1024 * 1024
        val NAZWY = mapOf("S" to "Sopran", "A" to "Alt", "T" to "Tenor", "B" to "Bas")

        /** Brzmienia General MIDI (numer programu od 0) – wbudowane w telefon. */
        val BRZMIENIA = listOf(
            "Jak w pliku" to -1, "Chór „aaa”" to 52, "Chór „ooo”" to 53, "Organy kościelne" to 19, "Fisharmonia" to 20,
            "Fortepian" to 0, "Smyczki" to 48, "Skrzypce" to 40, "Wiolonczela" to 42, "Flet" to 73, "Obój" to 68,
            "Klarnet" to 71, "Waltornia" to 60, "Trąbka" to 56, "Tuba" to 58,
        )

        fun rodzajZNazwy(n: String): String {
            val f = Szukaj.fold(n).trim()
            return when {
                Regex("^(s|s\\d|sopr|sopran|soprano|soprani|cantus|discant)").containsMatchIn(f) -> "S"
                Regex("^(a|a\\d|alt|alto|alti|contralto)\\b").containsMatchIn(f) -> "A"
                Regex("^(t|t\\d|ten|tenor|tenore|tenori)\\b").containsMatchIn(f) -> "T"
                Regex("^(b|b\\d|bas|bass|basso|bassi|baryton|bariton)\\b").containsMatchIn(f) -> "B"
                else -> ""
            }
        }

        fun czytaj(dane: ByteArray): Midi {
            require(dane.size in 14..LIMIT) { "To nie jest plik MIDI albo jest za duży." }
            val r = Czytnik(dane)
            require(r.tekst(4) == "MThd") { "To nie jest plik MIDI." }
            val hl = r.int32()
            val format = r.int16(); val n = r.int16(); val division = r.int16().let { if (it >= 0x8000) it - 0x10000 else it }
            r.pos += (hl - 6).coerceAtLeast(0)
            val tracks = ArrayList<List<Zd>>()
            var zdarzen = 0
            while (r.pos + 8 <= dane.size && tracks.size < n.coerceAtMost(64)) {
                val id = r.tekst(4); val len = r.int32()
                require(len >= 0 && r.pos + len <= dane.size) { "Uszkodzony plik MIDI." }
                if (id != "MTrk") { r.pos += len; continue }
                val koniec = r.pos + len
                val t = ArrayList<Zd>()
                var status = 0
                while (r.pos < koniec) {
                    val delta = r.vlq()
                    var s = r.u8()
                    if (s < 0x80) { require(status != 0) { "Uszkodzony plik MIDI." }; s = status; r.pos-- }
                    val b: ByteArray = when {
                        s == 0xFF -> { val typ = r.u8(); val l = r.vlq().toInt(); byteArrayOf(0xFF.toByte(), typ.toByte()) + vlqB(l.toLong()) + r.bajty(l) }
                        s == 0xF0 || s == 0xF7 -> { val l = r.vlq().toInt(); byteArrayOf(s.toByte()) + vlqB(l.toLong()) + r.bajty(l) }
                        else -> { status = s; val l = if (s and 0xF0 == 0xC0 || s and 0xF0 == 0xD0) 1 else 2; byteArrayOf(s.toByte()) + r.bajty(l) }
                    }
                    t += Zd(delta, b)
                    require(++zdarzen <= 1_000_000) { "Plik MIDI jest za duży." }
                }
                r.pos = koniec
                tracks += t
            }
            require(tracks.isNotEmpty()) { "W pliku MIDI nie ma ścieżek." }
            return Midi(format, division, tracks)
        }

        private fun meta(b: ByteArray): ByteArray {
            var p = 2; var l = 0
            while (p < b.size) { val c = b[p++].toInt() and 0xFF; l = (l shl 7) or (c and 0x7F); if (c < 0x80) break }
            return b.copyOfRange(p, minOf(b.size, p + l))
        }

        private fun vlqB(v: Long): ByteArray = ByteArrayOutputStream().also { vlq(it, v) }.toByteArray()
        private fun vlq(o: ByteArrayOutputStream, v0: Long) {
            var v = v0.coerceIn(0, 0x0FFFFFFF); val st = ArrayList<Int>()
            st += (v and 0x7F).toInt(); v = v shr 7
            while (v > 0) { st += ((v and 0x7F) or 0x80).toInt(); v = v shr 7 }
            for (i in st.indices.reversed()) o.write(st[i])
        }
        private fun int32(o: ByteArrayOutputStream, v: Int) { o.write(v ushr 24); o.write(v ushr 16 and 0xFF); o.write(v ushr 8 and 0xFF); o.write(v and 0xFF) }
        private fun int16(o: ByteArrayOutputStream, v: Int) { o.write(v ushr 8 and 0xFF); o.write(v and 0xFF) }
    }

    private class Czytnik(val d: ByteArray) {
        var pos = 0
        fun u8(): Int { require(pos < d.size) { "Uszkodzony plik MIDI." }; return d[pos++].toInt() and 0xFF }
        fun int16() = (u8() shl 8) or u8()
        fun int32() = (u8() shl 24) or (u8() shl 16) or (u8() shl 8) or u8()
        fun tekst(n: Int) = String(bajty(n), Charsets.ISO_8859_1)
        fun bajty(n: Int): ByteArray { require(n >= 0 && pos + n <= d.size) { "Uszkodzony plik MIDI." }; return d.copyOfRange(pos, pos + n).also { pos += n } }
        fun vlq(): Long { var v = 0L; repeat(4) { val c = u8(); v = (v shl 7) or (c and 0x7F).toLong(); if (c < 0x80) return v }; return v }
    }
}
