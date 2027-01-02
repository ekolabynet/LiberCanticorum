// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class PaczkaTest {
    private fun pack(manifest: String, files: Map<String, ByteArray>): File {
        val f = File.createTempFile("test", ".lcpak")
        f.deleteOnExit()
        ZipOutputStream(f.outputStream()).use { z ->
            z.putNextEntry(ZipEntry("manifest.json")); z.write(manifest.toByteArray()); z.closeEntry()
            files.forEach { (n, d) -> z.putNextEntry(ZipEntry(n)); z.write(d); z.closeEntry() }
        }
        return f
    }

    private fun ref(name: String, data: ByteArray) = """{"plik": "$name", "sha256": "${sha256(data)}", "rozmiar": ${data.size}}"""

    private val pdf = "%PDF-1.4 test".toByteArray()
    private val mid = "MThd".toByteArray()

    private fun goodManifest(extra: String = "") = """
        {"format": "liber-canticorum/piesni", "wersja_formatu": 1, "program": "Liber Canticorum 0.65.2",
         "piesni": [
           {"title": "Pieśń \u0105", "refren": "Ref {akcent: Alleluja} // dalej", "zwrotki_raw": "1. Raz\n\n2. Dwa",
            "config": {"numeruj": true},
            "att": [ dict_pdf, dict_mid,
                     {"nazwa": "../../zly.exe", "plik": "pliki/00003/zly.exe", "sha256": "${sha256(byteArrayOf(1))}", "rozmiar": 1},
                     {"nazwa": "brak.pdf", "plik": "pliki/nie-ma.pdf", "sha256": "${sha256(pdf)}", "rozmiar": 1} ]},
           {"title": "Melodia", "att": []}
         ],
         "zestawy": [{"nazwa": "Msza", "data": "2026-12-31", "rodzaj": "msza", "pozycje": [
            {"czesc": "Wejście", "piesn": null, "fragment": {"typ": "czytany", "tytul": "Wstęp", "tekst": "Witamy.\n\nAmen."}},
            {"czesc": "Wejście", "piesn": 0, "uwagi": {"tonacja": "G", "wykonawca": "schola"},
             "fragmenty": [{"typ": "muzycy", "tekst": "Organy solo"}]},
            {"czesc": "Psalm", "piesn": 1, "dzien": {"rodzaj": "psalm", "tytul": "Psalm (Ps 23)", "refren": "Pan jest",
              "zwrotki": "1. Raz a\nraz b\n\n2. Dwa"}},
            {"czesc": "X", "piesn": 99},
            {"czesc": "Y", "piesn": "0"}
         ]}] $extra}
    """.replace("dict_pdf", """{"nazwa": "nuty.pdf", ${ref("pliki/00001/nuty.pdf", pdf).trim('{', '}')}}""")
        .replace("dict_mid", """{"nazwa": "glosy.mid", ${ref("pliki/00002/glosy.mid", mid).trim('{', '}')}}""")

    private fun goodFiles() = mapOf("pliki/00001/nuty.pdf" to pdf, "pliki/00002/glosy.mid" to mid,
                                    "pliki/00003/zly.exe" to byteArrayOf(1))

    @Test
    fun czytaPaczkeIZestaw() {
        Paczka(pack(goodManifest(), goodFiles())).use { p ->
            assertEquals(2, p.songs.size)
            val s = p.songs[0]
            assertEquals("Pieśń ą", s.title)
            assertEquals(listOf("nuty.pdf", "glosy.mid"), s.zalaczniki.map { it.nazwa }, "bez .exe i bez pliku spoza paczki")
            assertEquals(1, s.nuty().size)
            assertEquals(1, s.midi().size)
            assertTrue(p.read(s.nuty()[0].second).contentEquals(pdf))
            val z = p.zestawy.single()
            assertEquals(3, z.pozycje.size, "pozycje z błędnym numerem pieśni pominięte")
            assertEquals(2, z.liczbaPiesni)
            assertEquals("tonacja: G · schola", z.pozycje[1].opis())
            val m0 = Wystep.materialy(p, z.pozycje[0]).single() as Material.Tekst
            assertEquals("📖 Wstęp", m0.tytul)
            assertEquals(2, m0.bloki.size)
            val m1 = Wystep.materialy(p, z.pozycje[1])
            assertTrue(m1[0] is Material.Nuty && (m1[1] as Material.Tekst).bloki.single().etykieta == "🎼 Uwaga dla muzyków")
            val m2 = Wystep.materialy(p, z.pozycje[2]).single() as Material.Tekst    // melodia bez nut + tekst dnia
            assertEquals("Psalm (Ps 23)", m2.tytul)
            assertEquals(listOf("", "Ref.", "1.", "2."), m2.bloki.map { it.etykieta })
            assertEquals(listOf("Raz a", "raz b"), m2.bloki[2].wiersze)
        }
    }

    @Test
    fun znacznikiStylow() {
        assertEquals("Ref Alleluja\ndalej", Teksty.plain("Ref {akcent: Alleluja} // dalej"))
        assertEquals("a {zle", Teksty.plain("a {zle"))
    }

    @Test
    fun zlaSumaKontrolna() {
        val files = goodFiles().toMutableMap().also { it["pliki/00001/nuty.pdf"] = "%PDF-podmieniony".toByteArray() }
        Paczka(pack(goodManifest(), files)).use { p ->
            assertFailsWith<PaczkaException> { p.read(p.songs[0].nuty()[0].second) }
            val dest = File.createTempFile("nuty", ".pdf").also { it.delete() }
            assertFailsWith<PaczkaException> { p.extract(p.songs[0].nuty()[0].second, dest) }
            assertTrue(!dest.exists(), "uszkodzony plik nie zostaje na dysku")
        }
    }

    @Test
    fun odrzucaObcePliki() {
        assertFailsWith<PaczkaException> { Paczka(pack("""{"format": "inny", "wersja_formatu": 1, "piesni": []}""", emptyMap())) }
        assertFailsWith<PaczkaException> { Paczka(pack("""{"format": "liber-canticorum/piesni", "wersja_formatu": 9, "piesni": []}""", emptyMap())) }
        assertFailsWith<PaczkaException> { Paczka(pack("{zepsuty", emptyMap())) }
        val notZip = File.createTempFile("zla", ".lcpak").also { it.writeText("to nie zip"); it.deleteOnExit() }
        assertFailsWith<PaczkaException> { Paczka(notZip) }
        assertFailsWith<JsonException> { Json.parse("[".repeat(100) + "]".repeat(100)) }
    }

    @Test
    fun paczkaBezZestawu() {
        Paczka(pack("""{"format": "liber-canticorum/piesni", "wersja_formatu": 1, "piesni": [{"title": "A"}]}""", emptyMap())).use { p ->
            assertTrue(p.zestawy.isEmpty())
            assertEquals(1, p.wszystkie().liczbaPiesni)
            val t = Wystep.materialy(p, p.wszystkie().pozycje[0])
            assertTrue(t.isEmpty(), "pieśń bez nut i bez tekstu – nic do pokazania")
            assertNull(p.songs[0].nuty().firstOrNull())
        }
    }
}

class SzukajTest {
    private fun s(i: Int, t: String, z: String = "") = Piesn(i, t, "", z, "", "", "", true, emptyList())

    @Test
    fun bezPolskichZnakow() {
        val ix = Szukaj.Indeks(listOf(s(0, "Zdrowaś bądź Maryja"), s(1, "Barka", "Pan kiedyś {akcent: stanął} nad brzegiem"),
                                      s(2, "Łódź"), s(3, "Maryjo, śliczna Pani")))
        assertEquals(listOf("Zdrowaś bądź Maryja"), ix.szukaj("zdrowas badz").map { it.title })
        assertEquals(listOf("Barka"), ix.szukaj("stanal brzegiem").map { it.title }, "po słowach, bez znaczników stylów")
        assertEquals(listOf("Łódź"), ix.szukaj("lodz").map { it.title })
        assertEquals(listOf("Maryjo, śliczna Pani", "Zdrowaś bądź Maryja"), ix.szukaj("mary").map { it.title }, "najpierw tytuł od zapytania")
        assertEquals(4, ix.szukaj("").size)
    }
}

class MojeTest {
    private fun plik(nazwa: String, dane: ByteArray): File =
        File.createTempFile("plik", "_" + nazwa).also { it.writeBytes(dane); it.deleteOnExit() }

    @Test
    fun dodajeIUsuwa() {
        val dir = java.nio.file.Files.createTempDirectory("moje").toFile()
        val moje = File(dir, "moje.lcpak")
        val pdf = "%PDF-1.4 nuty".toByteArray()
        val mid = "MThd....".toByteArray()
        assertEquals(0, Moje.dodaj(moje, "Zdrowaś bądź Maryja", "zdrowas.pdf", plik("a.pdf", pdf), "test"))
        assertEquals(0, Moje.dodaj(moje, "zdrowas badz maryja", "glosy.mid", plik("b.mid", mid), "test"), "ta sama pieśń mimo pisowni")
        assertEquals(1, Moje.dodaj(moje, "Barka \"nowa\"", "barka.pdf", plik("c.pdf", pdf), "test"))
        Paczka(moje).use { p ->
            assertEquals("moje", p.rodzaj)
            assertEquals(listOf("Zdrowaś bądź Maryja", "Barka \"nowa\""), p.songs.map { it.title })
            assertEquals(listOf("zdrowas.pdf", "glosy.mid"), p.songs[0].zalaczniki.map { it.nazwa })
            assertTrue(p.read(p.songs[0].nuty()[0].second).contentEquals(pdf))
            assertTrue(p.read(p.songs[0].midi()[0].second).contentEquals(mid))
        }
        Moje.usun(moje, 0, 0, "test")
        Paczka(moje).use { p -> assertEquals(listOf("glosy.mid"), p.songs[0].zalaczniki.map { it.nazwa }) }
        Moje.usun(moje, 0, 0, "test")                     // ostatni plik – pieśń znika
        Paczka(moje).use { p -> assertEquals(listOf("Barka \"nowa\""), p.songs.map { it.title }) }
        assertTrue(!File(dir, "moje.lcpak.zapis").exists())
    }

    @Test
    fun rozpoznajePliki() {
        assertEquals("pdf", Rozpoznaj.rodzaj(plik("x", "%PDF-1.7".toByteArray()), "nuty"))
        assertEquals("mid", Rozpoznaj.rodzaj(plik("x", "MThd\u0000\u0000".toByteArray()), "a.bin"))
        assertEquals("mp3", Rozpoznaj.rodzaj(plik("x", "ID3\u0003".toByteArray()), "a"))
        assertEquals("musicxml", Rozpoznaj.rodzaj(plik("x", "<?xml version=\"1.0\"?><score-partwise>".toByteArray()), "a.xml"))
        assertNull(Rozpoznaj.rodzaj(plik("x", "MZ program".toByteArray()), "zly.exe"))
        val zip = File.createTempFile("mscz", ".mscz").also { it.deleteOnExit() }
        java.util.zip.ZipOutputStream(zip.outputStream()).use { z -> z.putNextEntry(java.util.zip.ZipEntry("Ave.mscx")); z.write("<museScore/>".toByteArray()); z.closeEntry() }
        assertEquals("mscz", Rozpoznaj.rodzaj(zip, "Ave.mscz"))
        assertEquals("Ave Maria.pdf", Rozpoznaj.nazwa("Ave Maria", "pdf"))
        assertEquals("Ave.mid", Rozpoznaj.nazwa("Ave.txt", "mid"))
        assertEquals("Ave.midi", Rozpoznaj.nazwa("Ave.midi", "mid"))
        assertEquals("Ave Maria", Rozpoznaj.tytul("Ave_Maria (1).pdf"))
    }
}

class MusicXmlTest {
    private val xml = """<?xml version="1.0"?><score-partwise version="3.1"><part-list/><part id="P1"><measure number="1"><harmony><root><root-step>G</root-step></root><kind>major</kind></harmony></measure></part></score-partwise>"""

    @Test fun czytaZwyklyISkompresowany() {
        kotlin.test.assertEquals(xml, MusicXml.tekst(xml.toByteArray()))
        val bo = java.io.ByteArrayOutputStream()
        java.util.zip.ZipOutputStream(bo).use { z ->
            z.putNextEntry(java.util.zip.ZipEntry("META-INF/container.xml"))
            z.write("""<container><rootfiles><rootfile full-path="a/nuty.xml"/></rootfiles></container>""".toByteArray())
            z.putNextEntry(java.util.zip.ZipEntry("a/inne.xml")); z.write("<x/>".toByteArray())
            z.putNextEntry(java.util.zip.ZipEntry("a/nuty.xml")); z.write(xml.toByteArray())
        }
        kotlin.test.assertEquals(xml, MusicXml.tekst(bo.toByteArray()))
        kotlin.test.assertTrue(MusicXml.maAkordy(xml))
        kotlin.test.assertFailsWith<IllegalArgumentException> { MusicXml.tekst("<html/>".toByteArray()) }
    }
}

class MidiTest {
    /** MIDI z nut MusicXML (Verovio): ścieżki „Sopran” i „Alt”, oba głosy na kanale 1. */
    private val zVerovio = java.util.Base64.getDecoder().decode("TVRoZAAAAAYAAQADAHhNVHJrAAAACwD/UQMHoSAA/y8ATVRyawAAAF8A/wMGU29wcmFuAP9ZAgMAAP9YBAQCGAgA/wUDUGFuAJBFWneQRQAB/wUEamVzdACQR1p3kEcAAf8FBmJsaXNrbwCQSVqBb5BJAAH/BQRuYXMuAJBFWoNfkEUAAP8vAE1UcmsAAAA0AP8DA0FsdAD/WQIDAAD/WAQEAhgIAJBAWoFvkEAAAZBEWoFvkEQAAZBAWoNfkEAAAP8vAA==")

    private fun plik(format0: Boolean, nazwy: List<String>, wysokosci: List<Int>): ByteArray {
        fun vlq(n: Int): ByteArray { var v = n; val o = ArrayList<Byte>(); o.add((v and 0x7f).toByte()); v = v shr 7
            while (v > 0) { o.add(0, ((v and 0x7f) or 0x80).toByte()); v = v shr 7 }; return o.toByteArray() }
        fun sciezka(ev: ByteArray): ByteArray {
            val e = ev + byteArrayOf(0, 0xFF.toByte(), 0x2F, 0)
            return "MTrk".toByteArray() + java.nio.ByteBuffer.allocate(4).putInt(e.size).array() + e
        }
        fun nuty(ch: Int, n: Int, nazwa: String): ByteArray {
            var e = if (nazwa.isEmpty()) byteArrayOf() else byteArrayOf(0, 0xFF.toByte(), 3) + vlq(nazwa.length) + nazwa.toByteArray()
            e += byteArrayOf(0, (0xC0 or ch).toByte(), 5, 0, (0xB0 or ch).toByte(), 7, 50)
            repeat(4) { e += byteArrayOf(0, (0x90 or ch).toByte(), n.toByte(), 90) + vlq(480) + byteArrayOf((0x80 or ch).toByte(), n.toByte(), 0) }
            return e
        }
        val head = { f: Int, n: Int -> "MThd".toByteArray() + byteArrayOf(0, 0, 0, 6, 0, f.toByte(), 0, n.toByte(), 1, 0xE0.toByte()) }
        return if (format0) head(0, 1) + sciezka(wysokosci.indices.map { nuty(it, wysokosci[it], "") }.reduce { a, b -> a + b })
        else head(1, wysokosci.size) + wysokosci.indices.map { sciezka(nuty(0, wysokosci[it], nazwy.getOrElse(it) { "" })) }.reduce { a, b -> a + b }
    }

    private fun zdarzenia(d: ByteArray): List<Pair<Int, List<Int>>> {
        // (ścieżka, bajty zdarzenia) – prosty odczyt bez „running status” (nasz zapis go nie używa)
        val out = ArrayList<Pair<Int, List<Int>>>(); var p = 14; var t = 0
        while (p + 8 <= d.size) {
            val len = java.nio.ByteBuffer.wrap(d, p + 4, 4).int; var q = p + 8; val k = q + len
            while (q < k) {
                while (d[q].toInt() and 0x80 != 0) q++; q++
                val s = d[q].toInt() and 0xFF
                val n = when { s == 0xFF -> 3 + (d[q + 2].toInt() and 0xFF); s and 0xF0 == 0xC0 || s and 0xF0 == 0xD0 -> 2; else -> 3 }
                out += t to (0 until n).map { d[q + it].toInt() and 0xFF }; q += n
            }
            p = k; t++
        }
        return out
    }

    @Test fun glosyZVerovio() {
        val m = Midi.czytaj(zVerovio)
        assertEquals(listOf("S", "A"), m.glosy.map { it.rodzaj })
        assertEquals(listOf(0, 0), m.glosy.map { it.kanal })
        val alt = m.glosy.first { it.rodzaj == "A" }.nr
        val ev = zdarzenia(m.zapisz(Midi.Ustaw(glosnosc = mapOf(alt to 0), brzmienie = 52, tempo = 0.5)))
        val nutyKanaly = ev.filter { it.second[0] in 0x90..0x9F }.map { it.first to (it.second[0] and 0x0F) }.toSet()
        assertEquals(2, nutyKanaly.map { it.second }.toSet().size, "każdy głos na własnym kanale: $nutyKanaly")
        val vol = ev.filter { it.second[0] and 0xF0 == 0xB0 && it.second[1] == 7 }.associate { (it.second[0] and 0x0F) to it.second[2] }
        val kanalAltu = nutyKanaly.first { it.first == m.glosy[alt].sciezka }.second
        assertEquals(0, vol[kanalAltu]); assertEquals(100, vol.entries.first { it.key != kanalAltu }.value)
        assertTrue(ev.filter { it.second[0] and 0xF0 == 0xC0 }.all { it.second[1] == 52 })
        val tempo = ev.first { it.second[0] == 0xFF && it.second[1] == 0x51 }.second
        assertEquals(1_000_000, (tempo[3] shl 16) or (tempo[4] shl 8) or tempo[5])      // 500000 µs × 2 (wolniej)
        assertEquals(m.glosy.size, Midi.czytaj(m.zapisz(Midi.Ustaw())).glosy.size)
    }

    @Test fun bezNazwWgWysokosciIFormat0() {
        val m = Midi.czytaj(plik(false, emptyList(), listOf(48, 72, 55, 64)))
        assertEquals(listOf("B", "S", "T", "A"), m.glosy.map { it.rodzaj })
        val f0 = Midi.czytaj(plik(true, emptyList(), listOf(72, 64, 55, 48)))
        assertEquals(listOf("S", "A", "T", "B"), f0.glosy.map { it.rodzaj })
        assertEquals(listOf("Sopran", "Alt", "Tenor", "Bas"), f0.glosy.map { it.nazwa })
        // stare ustawienia (program 5, głośność 50) znikają – zostają nasze
        val ev = zdarzenia(f0.zapisz(Midi.Ustaw(glosnosc = mapOf(0 to 127, 1 to 30), brzmienie = 19)))
        assertTrue(ev.none { it.second[0] and 0xF0 == 0xC0 && it.second[1] == 5 })
        assertTrue(ev.none { it.second[0] and 0xF0 == 0xB0 && it.second[1] == 7 && it.second[2] == 50 })
    }

    @Test fun nazwyIMetronom() {
        val m = Midi.czytaj(plik(false, listOf("Soprano", "Alto", "Tenore", "Basso"), listOf(72, 64, 55, 48)))
        assertEquals(listOf("S", "A", "T", "B"), m.glosy.map { it.rodzaj })
        val z = m.zapisz(Midi.Ustaw(metronom = true))
        val ev = zdarzenia(z)
        val klik = ev.filter { it.second[0] == 0x99 }
        assertEquals(4, klik.size)                               // 4 ćwierćnuty = 4 uderzenia, pierwsze akcentowane
        assertEquals(76, klik[0].second[1]); assertEquals(77, klik[1].second[1])
        assertEquals(5, Midi.czytaj(z).glosy.size)               // 4 głosy + perkusja
        assertEquals(listOf("S", "A", "T", "B", ""), Midi.czytaj(z).glosy.map { it.rodzaj })
        assertFailsWith<IllegalArgumentException> { Midi.czytaj("nie midi – za krótkie i złe".toByteArray()) }
    }
}

class RozdzielTest {
    /** Dwie pięciolinie: górna S+A, dolna T+B (akordy), na końcu unisono w górnej. */
    private fun dwiePieciolinie(): ByteArray {
        fun sc(ev: ByteArray): ByteArray { val e = ev + byteArrayOf(0, 0xFF.toByte(), 0x2F, 0)
            return "MTrk".toByteArray() + java.nio.ByteBuffer.allocate(4).putInt(e.size).array() + e }
        fun akordy(nazwa: String, pary: List<List<Int>>): ByteArray {
            var e = byteArrayOf(0, 0xFF.toByte(), 3, nazwa.length.toByte()) + nazwa.toByteArray()
            for (p in pary) {
                p.forEach { n -> e += byteArrayOf(0, 0x90.toByte(), n.toByte(), 80) }
                p.forEachIndexed { i, n -> e += byteArrayOf(if (i == 0) 0x83.toByte() else 0, if (i == 0) 0x60 else 0x80.toByte(), n.toByte(), 0).let { if (i == 0) byteArrayOf(0x83.toByte(), 0x60, 0x80.toByte(), n.toByte(), 0) else byteArrayOf(0, 0x80.toByte(), n.toByte(), 0) } }
            }
            return e
        }
        return "MThd".toByteArray() + byteArrayOf(0, 0, 0, 6, 0, 1, 0, 2, 1, 0xE0.toByte()) +
            sc(akordy("Piano", listOf(listOf(72, 64), listOf(74, 65), listOf(67)))) +
            sc(akordy("Piano", listOf(listOf(55, 48), listOf(57, 50), listOf(55, 43))))
    }

    @Test fun rozdzielaNaSATB() {
        val m = Midi.czytaj(dwiePieciolinie())
        assertEquals(2, m.glosy.size)
        assertTrue(m.doRozdzielenia())
        val r = m.rozdzielone()
        assertEquals(listOf("Sopran", "Alt", "Tenor", "Bas"), r.glosy.map { it.nazwa })
        assertEquals(listOf("S", "A", "T", "B"), r.glosy.map { it.rodzaj })
        assertEquals(listOf(3, 3, 3, 3), r.glosy.map { it.nut })          // unisono (G) w obu głosach górnej pięciolinii
        assertFalse(r.doRozdzielenia())
        // zapis i ponowny odczyt, zestaw brzmień na głos
        val z = Midi.czytaj(r.zapisz(Midi.Ustaw(brzmieniaGlosow = mapOf(0 to 73, 1 to 73, 2 to 57, 3 to 43))))
        assertEquals(4, z.glosy.size)
    }
}

class AkompaniamentTest {
    @Test fun organyNieSaDzielone() {
        assertEquals("K", Midi.rodzajZNazwy("Organy"))
        assertEquals("K", Midi.rodzajZNazwy("Piano"))
        assertEquals("K", Midi.rodzajZNazwy("Akompaniament (Organy)"))
        assertEquals("A", Midi.rodzajZNazwy("Alto"))
        // ścieżka „Organ” z trójdźwiękami + dwa głosy śpiewane – bez rozdzielania
        fun sc(ev: ByteArray): ByteArray { val e = ev + byteArrayOf(0, 0xFF.toByte(), 0x2F, 0)
            return "MTrk".toByteArray() + java.nio.ByteBuffer.allocate(4).putInt(e.size).array() + e }
        fun akordy(nazwa: String, ch: Int, grupy: List<List<Int>>): ByteArray {
            var e = byteArrayOf(0, 0xFF.toByte(), 3, nazwa.length.toByte()) + nazwa.toByteArray()
            for (g in grupy) {
                g.forEach { n -> e += byteArrayOf(0, (0x90 or ch).toByte(), n.toByte(), 80) }
                g.forEachIndexed { i, n -> e += (if (i == 0) byteArrayOf(0x83.toByte(), 0x60) else byteArrayOf(0)) + byteArrayOf((0x80 or ch).toByte(), n.toByte(), 0) }
            }
            return e
        }
        val plik = "MThd".toByteArray() + byteArrayOf(0, 0, 0, 6, 0, 1, 0, 2, 1, 0xE0.toByte()) +
            sc(akordy("Organ", 0, listOf(listOf(55, 59, 62), listOf(60, 64, 67), listOf(62, 66, 69)))) +
            sc(akordy("Soprano", 1, listOf(listOf(71), listOf(72), listOf(74))))
        val m = Midi.czytaj(plik)
        assertEquals(listOf("K", "S"), m.glosy.map { it.rodzaj })
        assertFalse(m.doRozdzielenia())
        assertEquals(2, m.rozdzielone().glosy.size)
    }
}

class MiaryTest {
    @Test fun poczatkiTaktow() {
        // 4 ćwierćnuty (480 taktów zegara), 4/4, tempo domyślne 120 – jeden takt = 2000 ms; dwa takty
        val ev = ArrayList<Byte>()
        repeat(8) { ev.addAll(listOf(0, 0x90.toByte(), 60, 80, 0x83.toByte(), 0x60, 0x80.toByte(), 60, 0)) }
        ev.addAll(listOf(0, 0xFF.toByte(), 0x2F, 0))
        val tr = "MTrk".toByteArray() + java.nio.ByteBuffer.allocate(4).putInt(ev.size).array() + ev.toByteArray()
        val m = Midi.czytaj("MThd".toByteArray() + byteArrayOf(0, 0, 0, 6, 0, 0, 0, 1, 1, 0xE0.toByte()) + tr)
        assertEquals(listOf(0L, 2000L), m.miaryMs())
    }
}

class AkordyTest {
    @Test fun nazwyITranspozycja() {
        assertEquals("G", Akordy.nazwa(Akordy.rozpoznaj(listOf(43, 59, 62, 67))!!))
        assertEquals("D7", Akordy.nazwa(Akordy.rozpoznaj(listOf(38, 60, 66, 69))!!))
        assertEquals("Am", Akordy.nazwa(Akordy.rozpoznaj(listOf(45, 60, 64, 69))!!))
        assertEquals("C/E", Akordy.nazwa(Akordy.rozpoznaj(listOf(40, 60, 67, 72))!!))
        val g = Akordy.rozpoznaj(listOf(43, 59, 62))!!
        assertEquals("H", Akordy.nazwa(g, 4))                  // G + 4 półtony = H (po polsku)
        assertEquals("B", Akordy.nazwa(g, 3))                  // B♭ po polsku to B
        assertEquals("Bb", Akordy.nazwa(g, 3, polskie = false))
        assertNull(Akordy.rozpoznaj(listOf(60, 72)))
    }

    @Test fun zMidiCzteroglosu() {
        // 4 głosy (osobne ścieżki), 4/4: G | C | D | G – po jednym akordzie na takt (całe nuty)
        fun sc(nazwa: String, wys: List<Int>): ByteArray {
            var e = byteArrayOf(0, 0xFF.toByte(), 3, nazwa.length.toByte()) + nazwa.toByteArray()
            for (w in wys) e += byteArrayOf(0, 0x90.toByte(), w.toByte(), 80, 0x8F.toByte(), 0x00, 0x80.toByte(), w.toByte(), 0)   // 1920 = cała nuta
            e += byteArrayOf(0, 0xFF.toByte(), 0x2F, 0)
            return "MTrk".toByteArray() + java.nio.ByteBuffer.allocate(4).putInt(e.size).array() + e
        }
        val plik = "MThd".toByteArray() + byteArrayOf(0, 0, 0, 6, 0, 1, 0, 4, 1, 0xE0.toByte()) +
            sc("S", listOf(71, 72, 74, 71)) + sc("A", listOf(67, 67, 66, 67)) + sc("T", listOf(62, 64, 57, 62)) + sc("B", listOf(43, 48, 50, 43))
        val ak = Akordy.zMidi(Midi.czytaj(plik))
        assertEquals(listOf("G", "C", "D", "G"), ak.map { t -> t.joinToString(" ") { Akordy.nazwa(it.second) } })
        // transpozycja w zapisie MIDI
        val z = Midi.czytaj(Midi.czytaj(plik).zapisz(Midi.Ustaw(transpozycja = 2)))
        assertEquals(listOf("A", "D", "E", "A"), Akordy.zMidi(z).map { t -> t.joinToString(" ") { Akordy.nazwa(it.second) } })
    }
}

class KategorieTest {
    private fun p(k: String, s: String = "") = Piesn(0, "Tytuł", "", "", "", "", "", true, emptyList(), k, s)

    @Test fun drzewoKategorii() {
        assertEquals(listOf(listOf("Okresy liturgiczne", "Adwent"), listOf("Śpiewniki", "Siedlecki")),
            Kategorie.sciezki(p("Adwent", "Siedlecki"), "kategorie", emptyList()))
        assertEquals(listOf(listOf("Części stałe", "Części stałe Mszy")), Kategorie.sciezki(p("Części stałe Mszy"), "kategorie", emptyList()))
        assertEquals(listOf(listOf("Pieśni", "Maryjne")), Kategorie.sciezki(p("Maryjne"), "kategorie", emptyList()))
        assertEquals(listOf(listOf("Pieśni", "Bez kategorii")), Kategorie.sciezki(p(""), "kategorie", emptyList()))
        assertEquals(listOf(listOf("A"), listOf("B")).size, Kategorie.sciezki(p("", "A; B"), "spiewnik", emptyList()).size)
        assertTrue(Kategorie.porzadek(listOf("Okresy liturgiczne", "Adwent")) < Kategorie.porzadek(listOf("Okresy liturgiczne", "Wielki Post")))
        assertTrue(Kategorie.porzadek(listOf("Części stałe", "x")) < Kategorie.porzadek(listOf("Pieśni", "Maryjne")))
    }
}

class LiturgiaTest {
    @Test fun okresy() {
        assertEquals(java.time.LocalDate.of(2027, 3, 28), Liturgia.wielkanoc(2027))
        assertEquals(java.time.LocalDate.of(2026, 11, 29), Liturgia.poczatekAdwentu(2026))
        assertEquals("Okres Narodzenia Pańskiego", Liturgia.dzien(java.time.LocalDate.of(2027, 1, 2)).okres)
        assertEquals("Boże Narodzenie", Liturgia.dzien(java.time.LocalDate.of(2027, 1, 2)).kategoria)
        assertEquals("Okres zwykły", Liturgia.dzien(java.time.LocalDate.of(2027, 1, 20)).okres)
        assertEquals("Wielki Post", Liturgia.dzien(java.time.LocalDate.of(2027, 2, 10)).okres)       // Środa Popielcowa 2027
        assertEquals("Triduum Paschalne", Liturgia.dzien(java.time.LocalDate.of(2027, 3, 26)).okres)
        assertEquals("Okres wielkanocny", Liturgia.dzien(java.time.LocalDate.of(2027, 5, 16)).okres)  // Zesłanie Ducha Św.
        assertEquals("Adwent", Liturgia.dzien(java.time.LocalDate.of(2026, 12, 6)).okres)
        assertEquals("B", Liturgia.dzien(java.time.LocalDate.of(2027, 1, 2)).rokNiedzielny)          // rok liturgiczny 2027 – B (jak w programie)
    }
}

class GlosAkordyTest {
    @Test fun sciezkaAkordow() {
        val ev = ArrayList<Byte>()
        repeat(4) { ev.addAll(listOf(0, 0x90.toByte(), 67, 80, 0x83.toByte(), 0x60, 0x80.toByte(), 67, 0)) }
        ev.addAll(listOf(0, 0xFF.toByte(), 0x2F, 0))
        val tr = "MTrk".toByteArray() + java.nio.ByteBuffer.allocate(4).putInt(ev.size).array() + ev.toByteArray()
        val m = Midi.czytaj("MThd".toByteArray() + byteArrayOf(0, 0, 0, 6, 0, 0, 0, 1, 1, 0xE0.toByte()) + tr)
        val z = m.zAkordami(listOf(Triple(0L, 1000L, listOf(43, 55, 59, 62)), Triple(1000L, 2000L, listOf(36, 48, 52, 55))))
        val r = Midi.czytaj(z.zapisz(Midi.Ustaw()))
        assertEquals(2, r.glosy.size)
        assertEquals("Akordy", r.glosy.last().nazwa)
        assertEquals("K", r.glosy.last().rodzaj)
        assertEquals(8, r.glosy.last().nut)
        assertEquals(listOf("G", "C"), Akordy.zMidi(Midi.czytaj(z.zapisz(Midi.Ustaw()))).flatten().map { Akordy.nazwa(it.second) }.take(2))
    }
}

class UkladTest {
    @Test fun ukladGlosow() {
        val cztery = java.io.File("/tmp/vrv/test/rozdzielony4.musicxml").takeIf { it.exists() }?.readText()
        val dwa = java.io.File("/tmp/vrv/test/czteroglos.musicxml").takeIf { it.exists() }?.readText()
        if (cztery != null) assertEquals("rozdzielone", MusicXml.uklad(cztery))
        if (dwa != null) assertEquals("polaczone", MusicXml.uklad(dwa))
        assertEquals("jeden", MusicXml.uklad("""<score-partwise><part id="P1"><measure><note><pitch><step>C</step><octave>4</octave></pitch><voice>1</voice></note></measure></part></score-partwise>"""))
    }
}

class MusicPdfTest {
    @Test fun zalaczniki() {
        val m = java.io.File("/tmp/mpdf/music.pdf").takeIf { it.exists() }?.readBytes()
        if (m != null) {
            val z = MusicPdf.zalaczniki(m)
            assertEquals(listOf("calosc.mp3", "glos-Alt.mp3", "glos-Sopran.mp3", "music-pdf.json", "nuty.mid", "nuty.mxl"), z.keys.sorted())
            assertEquals("ID3s", String(z["glos-Sopran.mp3"]!!))
            assertEquals(listOf("Sopran" to "glos-Sopran.mp3", "Alt" to "glos-Alt.mp3"), MusicPdf.glosy(z))
            assertTrue(MusicPdf.jest(m))
            assertTrue(MusicXml.tekst(z["nuty.mxl"]!!).contains("score-partwise"))
        }
        val f = java.io.File("/tmp/mpdf/flate.pdf").takeIf { it.exists() }?.readBytes()
        if (f != null) assertEquals("<score-partwise>flate</score-partwise>".repeat(50), String(MusicPdf.zalaczniki(f)["nuty.mxl"]!!))
        assertTrue(MusicPdf.zalaczniki("%PDF-1.4 nic".toByteArray()).isEmpty())
        assertTrue(MusicPdf.zalaczniki(ByteArray(3)).isEmpty())
    }
}
