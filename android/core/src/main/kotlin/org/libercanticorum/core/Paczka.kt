// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.io.Closeable
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import java.util.zip.ZipFile

/**
 * Paczka pieśni Liber Canticorum (.lcpak) – ta sama, którą zapisuje program na komputerze
 * („📱 Paczka na telefon” albo „📦 Paczka pieśni”).
 *
 * Bezpieczeństwo (jak w programie na komputerze, modul_paczka.py):
 *  - nic nie jest rozpakowywane pod nazwą z paczki – czytane są tylko pliki wymienione w manifeście,
 *  - każdy plik sprawdzany sumą SHA-256 i limitami rozmiaru (ochrona przed „bombą ZIP”),
 *  - rodzaj pliku ustala aplikacja po rozszerzeniu; programy i skrypty nie są przyjmowane.
 */
class PaczkaException(msg: String) : Exception(msg)

class Paczka(val file: File) : Closeable {
    companion object {
        const val FORMAT = "liber-canticorum/piesni"
        const val FORMAT_VERSION = 1
        const val MAX_MANIFEST = 64L * 1024 * 1024
        const val MAX_MEMBER = 1024L * 1024 * 1024
        const val MAX_TOTAL = 8L * 1024 * 1024 * 1024
        const val MAX_RATIO = 200
        const val MAX_SONGS = 20000
        const val MAX_POSITIONS = 2000
        val PDF = setOf("pdf")
        val MIDI = setOf("mid", "midi", "kar")
        val AUDIO = setOf("mp3", "ogg", "oga", "opus", "wav", "flac", "m4a", "aac")
        val SCORE_SOURCES = setOf("mscz", "mscx", "musicxml", "mxl", "xml")
        /** MusicXML – nuty z akordami i zwrotkami rysowane w aplikacji. */
        val MUSICXML = setOf("musicxml", "mxl", "xml")
        val ALLOWED = PDF + MIDI + AUDIO + SCORE_SOURCES + setOf("jpg", "jpeg", "png", "txt", "docx", "odt")
        private val SHA_RE = Regex("[0-9a-f]{64}")
    }

    private val zip: ZipFile = try {
        ZipFile(file)
    } catch (e: Exception) {
        throw PaczkaException("To nie jest paczka pieśni (uszkodzony albo inny plik).")
    }
    private val members = zip.entries().asSequence().associateBy { it.name }

    val program: String
    val created: String
    /** 'baza' – cała baza z komputera (w telefonie jedna, nowa zastępuje starą), 'wystep' – paczka na występ. */
    val rodzaj: String
    val songs: List<Piesn>
    val zestawy: List<Zestaw>
    val style: Map<String, Map<String, Any?>>
    /** Surowe wpisy z manifestu: pieśni i występy (do zapisu zmienionego występu w telefonie). */
    val surowePiesni: List<Map<String, Any?>>
    val suroweZestawy: List<Map<String, Any?>>
    /** Występ zmieniony albo ułożony w telefonie: {"id", "zrodlo"} (pusty – paczka z komputera). */
    val lokalny: Map<String, Any?>
    /** Teksty liturgii dnia zapisane w programie na komputerze: data (RRRR-MM-DD) → dzień. */
    val liturgia: Map<String, Liturgia.Teksty>

    init {
        try {
            val info = members["manifest.json"]
                ?: throw PaczkaException("W pliku nie ma manifestu – to nie jest paczka pieśni Liber Canticorum.")
            if (info.size > MAX_MANIFEST) throw PaczkaException("Manifest paczki jest podejrzanie duży.")
            if (members.values.sumOf { maxOf(0L, it.size) } > MAX_TOTAL) throw PaczkaException("Paczka po rozpakowaniu byłaby za duża.")
            val m = try {
                Json.parse(zip.getInputStream(info).use { it.readBytes() }.toString(Charsets.UTF_8)).obj()
            } catch (e: JsonException) {
                throw PaczkaException("Manifest paczki jest uszkodzony: ${e.message}")
            }
            if (m["format"] != FORMAT) throw PaczkaException("To nie jest paczka pieśni Liber Canticorum.")
            val ver = m["wersja_formatu"].int() ?: throw PaczkaException("To nie jest paczka pieśni Liber Canticorum.")
            if (ver > FORMAT_VERSION) throw PaczkaException("Paczka pochodzi z nowszej wersji programu – zaktualizuj aplikację.")
            program = m["program"].text(100)
            created = m["utworzono"].text(40)
            rodzaj = m["rodzaj_paczki"].text(20)
            val raw = m["piesni"] as? List<*> ?: throw PaczkaException("Lista pieśni w paczce jest uszkodzona.")
            if (raw.size > MAX_SONGS) throw PaczkaException("Lista pieśni w paczce jest uszkodzona.")
            songs = raw.mapIndexedNotNull { idx, r -> (r as? Map<*, *>)?.let { song(it.obj(), idx) } }
            zestawy = m["zestawy"].list().mapNotNull { (it as? Map<*, *>)?.let { z -> zestaw(z.obj()) } }
            style = m["style_tekstu"].obj().mapValues { it.value.obj() }
            surowePiesni = raw.map { (it as? Map<*, *>)?.obj() ?: emptyMap() }
            suroweZestawy = m["zestawy"].list().mapNotNull { (it as? Map<*, *>)?.obj() }
            lokalny = m["lokalny"].obj()
            liturgia = m["liturgia"].obj().entries.take(400).mapNotNull { (d, v0) ->
                val v = v0.obj(); if (!Regex("\\d{4}-\\d{2}-\\d{2}").matches(d)) return@mapNotNull null
                val meta = v["meta"].obj()
                val sek = v["sekcje"].obj().map { (k, s0) -> val s = s0.obj()
                    Liturgia.Sekcja(k, s["naglowek"].text(100), s["sigla"].text(200), s["tekst"].text(20000), s["refren"].text(500), s["werset"].text(2000)) }
                    .filter { it.tekst.isNotBlank() }.sortedBy { Liturgia.KOLEJNOSC.indexOf(it.klucz).let { i -> if (i < 0) 99 else i } }
                d to Liturgia.Teksty(d, meta["dzien"].text(300), meta["kolor"].text(40), v["zrodlo"].text(100), sek)
            }.toMap()
        } catch (e: Exception) {
            zip.close()
            throw e
        }
    }

    /** Odwołanie do pliku w paczce – tylko istniejący plik (nie manifest), z poprawną sumą kontrolną. */
    private fun ref(r: Any?): Ref? {
        val o = r as? Map<*, *> ?: return null
        val name = o["plik"] as? String ?: return null
        val sha = o["sha256"] as? String ?: return null
        if (name == "manifest.json" || !SHA_RE.matches(sha)) return null
        val e = members[name] ?: return null
        return Ref(name, sha, e.size)
    }

    private fun song(r: Map<String, Any?>, idx: Int): Piesn {
        val att = r["att"].list().mapNotNull { a0 ->
            val a = a0.obj()
            val ref = ref(a) ?: return@mapNotNull null
            val name = safeName(a["nazwa"].text(300).ifBlank { ref.plik.substringAfterLast('/') })
            val ext = name.substringAfterLast('.', "").lowercase()
            if (ext !in ALLOWED) return@mapNotNull null
            val d = a["pochodne"].obj()
            Zalacznik(name, ext, a["opis"].text(500), ref, ref(d["pdf"]), ref(d["mid"]), ref(d["musicxml"]))
        }
        val cfg = r["config"].obj()
        return Piesn(
            index = idx,
            title = r["title"].text(300).trim().ifEmpty { "Bez tytułu" },
            refren = r["refren"].text(),
            zwrotki = r["zwrotki_raw"].text(),
            uwagi = r["uwagi"].text(5000),
            zrodlo = r["zrodlo"].text(500),
            tagi = r["tagi"].text(1000),
            kategoria = r["kategoria"].text(200).trim(),
            spiewnik = r["spiewnik"].text(300).trim(),
            numeruj = cfg["numeruj"] as? Boolean ?: true,
            zalaczniki = att,
        )
    }

    private fun zestaw(z: Map<String, Any?>): Zestaw? {
        val pos = z["pozycje"].list().take(MAX_POSITIONS).mapNotNull { p0 ->
            val p = p0.obj()
            val piesn = p["piesn"].int()?.takeIf { it in songs.indices }
            val frag = p["fragment"].obj().takeIf { it.isNotEmpty() }?.let { fragment(it) }
            if (piesn == null && frag == null) return@mapNotNull null
            Pozycja(
                czesc = p["czesc"].text(100),
                piesn = piesn,
                uwagi = p["uwagi"].obj().mapNotNull { (k, v) -> (v as? String)?.let { k.take(40) to it.take(5000) } }.toMap(),
                dzien = p["dzien"].obj().takeIf { it.isNotEmpty() }?.let { d ->
                    TekstDnia(d["rodzaj"].text(40), d["tytul"].text(400), d["sigla"].text(100), d["dzien"].text(200),
                              d["refren"].text(20000), d["zwrotki"].text(200000))
                }?.takeIf { it.refren.isNotBlank() || it.zwrotki.isNotBlank() },
                fragmenty = p["fragmenty"].list().mapNotNull { f -> fragment(f.obj()) },
                fragment = frag,
            )
        }
        return if (pos.isEmpty()) null else Zestaw(z["nazwa"].text(300).ifBlank { "Zestaw" }, z["data"].text(20), z["rodzaj"].text(20), pos,
            godzina = z["godzina"].text(10), miejsce = z["miejsce"].text(300), okres = z["okres"].text(100), okazja = z["okazja"].text(300))
    }

    private fun fragment(f: Map<String, Any?>): Fragment? {
        val t = f["tekst"].text(200000)
        if (t.isBlank()) return null
        return Fragment(f["typ"].text(20).ifBlank { "czytany" }, f["tytul"].text(300), t)
    }

    /** Bajty pliku (do kilkudziesięciu MB) – sprawdzone sumą kontrolną. */
    fun read(ref: Ref): ByteArray {
        val e = check(ref)
        val data = zip.getInputStream(e).use { it.readBytes() }
        if (sha256(data) != ref.sha256) throw PaczkaException("Plik ${ref.plik} w paczce jest uszkodzony (zła suma kontrolna).")
        return data
    }

    /** Zapis pliku z paczki do [dest] (strumieniowo, z sumą kontrolną); przy błędzie plik nie powstaje. */
    fun extract(ref: Ref, dest: File) {
        val e = check(ref)
        val tmp = File(dest.parentFile, dest.name + ".part")
        val md = MessageDigest.getInstance("SHA-256")
        var total = 0L
        zip.getInputStream(e).use { inp ->
            FileOutputStream(tmp).use { out ->
                val buf = ByteArray(64 * 1024)
                while (true) {
                    val n = inp.read(buf)
                    if (n < 0) break
                    total += n
                    if (total > MAX_MEMBER) { tmp.delete(); throw PaczkaException("Plik ${ref.plik} jest za duży.") }
                    md.update(buf, 0, n)
                    out.write(buf, 0, n)
                }
            }
        }
        if (hex(md.digest()) != ref.sha256) {
            tmp.delete()
            throw PaczkaException("Plik ${ref.plik} w paczce jest uszkodzony (zła suma kontrolna).")
        }
        if (!tmp.renameTo(dest)) { tmp.delete(); throw PaczkaException("Nie udało się zapisać pliku ${dest.name}.") }
    }

    private fun check(ref: Ref): java.util.zip.ZipEntry {
        val e = members[ref.plik] ?: throw PaczkaException("Brak pliku ${ref.plik} w paczce.")
        if (e.size > MAX_MEMBER || (e.size > 10L * 1024 * 1024 && e.compressedSize > 0 && e.size > MAX_RATIO * e.compressedSize))
            throw PaczkaException("Plik ${ref.plik} w paczce jest podejrzany (rozmiar).")
        return e
    }

    /** „Wszystkie pieśni” – zestaw z całej paczki (paczka bez zestawu, np. zwykła paczka pieśni). */
    fun wszystkie(): Zestaw = Zestaw("Wszystkie pieśni", "", "", songs.map { Pozycja("", it.index, emptyMap(), null, emptyList(), null) })

    override fun close() = zip.close()
}

fun sha256(data: ByteArray): String = hex(MessageDigest.getInstance("SHA-256").digest(data))
fun hex(b: ByteArray): String = b.joinToString("") { "%02x".format(it) }

/** Nazwa pliku do wyświetlenia: bez ścieżek i znaków sterujących. */
fun safeName(name: String, default: String = "plik"): String {
    val n = name.replace('\\', '/').substringAfterLast('/').filter { it >= ' ' && it != '\u007f' }.trim().trimStart('.')
    return n.take(150).ifBlank { default }
}
