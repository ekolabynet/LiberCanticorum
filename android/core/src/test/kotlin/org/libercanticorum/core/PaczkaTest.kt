// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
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
