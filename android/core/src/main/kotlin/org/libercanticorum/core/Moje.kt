// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.io.File
import java.io.FileInputStream
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipOutputStream

/**
 * „Pobrane na telefonie”: pieśni i pliki dodane w telefonie (np. nuty pobrane z MuseScore) – zapisywane jako
 * zwykła paczka .lcpak (rodzaj „moje”). Dzięki temu telefon pokazuje je tak samo jak paczki z komputera,
 * a program na komputerze wczytuje je jak każdą paczkę (pieśń o tym samym tytule – do dołączenia w przeglądzie).
 */
object Moje {
    const val RODZAJ = "moje"

    /** Plik do zapisania w paczce: istniejący w starej paczce albo nowy z dysku. */
    sealed class Plik(val nazwa: String) {
        class Stary(nazwa: String, val ref: Ref, val opis: String) : Plik(nazwa)
        class Nowy(nazwa: String, val dane: File, val opis: String = "") : Plik(nazwa)
    }

    class PiesnZapis(val title: String, val zrodlo: String = "", val uwagi: String = "", val pliki: MutableList<Plik> = ArrayList())

    /** Stan paczki „moje” (albo pusta lista, gdy jej jeszcze nie ma). */
    fun odczytaj(p: Paczka?): MutableList<PiesnZapis> =
        p?.songs?.map { s ->
            PiesnZapis(s.title, s.zrodlo, s.uwagi, s.zalaczniki.map { Plik.Stary(it.nazwa, it.ref, it.opis) as Plik }.toMutableList())
        }?.toMutableList() ?: ArrayList()

    /**
     * Dodaje plik [dane] (nazwa [nazwa]) do pieśni o tytule [tytul] (bez wielkości liter i polskich znaków);
     * gdy takiej pieśni nie ma – tworzy ją. Zwraca numer pieśni w nowej paczce.
     */
    fun dodaj(moje: File, tytul: String, nazwa: String, dane: File, program: String, zrodlo: String = ""): Int {
        val stara = if (moje.exists()) Paczka(moje) else null
        try {
            val piesni = odczytaj(stara)
            val t = tytul.trim().ifEmpty { "Bez tytułu" }.take(300)
            var i = piesni.indexOfFirst { Szukaj.fold(it.title) == Szukaj.fold(t) }
            if (i < 0) {
                piesni.add(PiesnZapis(t, zrodlo))
                i = piesni.size - 1
            }
            piesni[i].pliki.add(Plik.Nowy(safeName(nazwa), dane))
            zapisz(moje, program, piesni, stara)
            return i
        } finally {
            stara?.close()
        }
    }

    /** Usuwa plik (albo całą pieśń, gdy [plik] < 0) z paczki „moje”. */
    fun usun(moje: File, piesn: Int, plik: Int, program: String) {
        val stara = Paczka(moje)
        try {
            val piesni = odczytaj(stara)
            if (piesn !in piesni.indices) return
            if (plik < 0) piesni.removeAt(piesn)
            else {
                if (plik in piesni[piesn].pliki.indices) piesni[piesn].pliki.removeAt(plik)
                if (piesni[piesn].pliki.isEmpty()) piesni.removeAt(piesn)
            }
            zapisz(moje, program, piesni, stara)
        } finally {
            stara.close()
        }
    }

    /** Zapis paczki (do pliku tymczasowego, potem podmiana – przy błędzie stara paczka zostaje). */
    fun zapisz(dest: File, program: String, piesni: List<PiesnZapis>, zrodlo: Paczka?) {
        val tmp = File(dest.parentFile, dest.name + ".zapis")
        val stary = zrodlo?.let { ZipFile(it.file) }
        try {
            ZipOutputStream(tmp.outputStream().buffered()).use { z ->
                val songs = StringBuilder()
                var n = 0
                piesni.forEachIndexed { si, s ->
                    val att = StringBuilder()
                    s.pliki.forEachIndexed { ai, f ->
                        n++
                        val member = "pliki/%05d/%s".format(n, safeName(f.nazwa).replace('/', '_'))
                        z.putNextEntry(ZipEntry(member))
                        val md = MessageDigest.getInstance("SHA-256")
                        var size = 0L
                        val inp = when (f) {
                            is Plik.Stary -> stary!!.getInputStream(stary.getEntry(f.ref.plik) ?: throw PaczkaException("Brak pliku ${f.ref.plik}"))
                            is Plik.Nowy -> FileInputStream(f.dane)
                        }
                        inp.use { s2 ->
                            val buf = ByteArray(64 * 1024)
                            while (true) {
                                val k = s2.read(buf)
                                if (k < 0) break
                                md.update(buf, 0, k)
                                z.write(buf, 0, k)
                                size += k
                            }
                        }
                        z.closeEntry()
                        val opis = when (f) { is Plik.Stary -> f.opis; is Plik.Nowy -> f.opis }
                        if (ai > 0) att.append(",")
                        att.append("{\"nazwa\": ${jsonStr(f.nazwa)}, \"opis\": ${jsonStr(opis)}, \"plik\": ${jsonStr(member)}, " +
                                   "\"sha256\": \"${hex(md.digest())}\", \"rozmiar\": $size}")
                    }
                    if (si > 0) songs.append(",\n")
                    songs.append("{\"title\": ${jsonStr(s.title)}, \"refren\": \"\", \"zwrotki_raw\": \"\", \"uwagi\": ${jsonStr(s.uwagi)}, " +
                                 "\"zrodlo\": ${jsonStr(s.zrodlo)}, \"tagi\": \"z telefonu\", \"config\": {}, \"att\": [$att]}")
                }
                val manifest = "{\"format\": \"${Paczka.FORMAT}\", \"wersja_formatu\": ${Paczka.FORMAT_VERSION}, " +
                    "\"program\": ${jsonStr(program)}, \"utworzono\": ${jsonStr(java.time.LocalDateTime.now().withNano(0).toString())}, " +
                    "\"rodzaj_paczki\": \"$RODZAJ\", \"piesni\": [\n$songs\n]}"
                z.putNextEntry(ZipEntry("manifest.json"))
                z.write(manifest.toByteArray(Charsets.UTF_8))
                z.closeEntry()
            }
        } catch (e: Exception) {
            tmp.delete()
            throw e
        } finally {
            stary?.close()
        }
        if (dest.exists() && !dest.delete()) { tmp.delete(); throw PaczkaException("Nie udało się zapisać paczki.") }
        if (!tmp.renameTo(dest)) { tmp.delete(); throw PaczkaException("Nie udało się zapisać paczki.") }
    }

    fun jsonStr(s: String): String {
        val sb = StringBuilder("\"")
        for (c in s) when {
            c == '"' -> sb.append("\\\"")
            c == '\\' -> sb.append("\\\\")
            c == '\n' -> sb.append("\\n")
            c == '\r' -> sb.append("\\r")
            c == '\t' -> sb.append("\\t")
            c < ' ' -> sb.append("\\u%04x".format(c.code))
            else -> sb.append(c)
        }
        return sb.append('"').toString()
    }
}

/** Rozpoznanie rodzaju pliku po zawartości (a nie tylko po nazwie) – co przyszło do aplikacji. */
object Rozpoznaj {
    /** "lcpak", "pdf", "mid", "mp3", "ogg", "wav", "flac", "m4a", "mscz", "mxl", "musicxml" albo null (nieznany). */
    fun rodzaj(f: File, nazwa: String): String? {
        val head = ByteArray(512)
        val n = f.inputStream().use { it.read(head) }.coerceAtLeast(0)
        fun starts(s: String) = n >= s.length && String(head, 0, s.length, Charsets.ISO_8859_1) == s
        val ext = nazwa.substringAfterLast('.', "").lowercase()
        return when {
            starts("PK") -> try {
                ZipFile(f).use { z ->
                    val names = z.entries().asSequence().map { it.name }.toList()
                    when {
                        "manifest.json" in names -> "lcpak"
                        names.any { it.endsWith(".mscx") } -> "mscz"
                        "META-INF/container.xml" in names -> "mxl"
                        else -> null
                    }
                }
            } catch (e: Exception) { null }
            starts("%PDF") -> "pdf"
            starts("MThd") -> "mid"
            starts("ID3") || (n > 1 && (head[0].toInt() and 0xFF) == 0xFF && (head[1].toInt() and 0xE0) == 0xE0) -> "mp3"
            starts("OggS") -> "ogg"
            starts("RIFF") -> "wav"
            starts("fLaC") -> "flac"
            n > 8 && String(head, 4, 4, Charsets.ISO_8859_1) == "ftyp" -> "m4a"
            else -> {
                val t = String(head, 0, n, Charsets.UTF_8)
                if (t.contains("<score-partwise") || t.contains("<score-timewise") || (ext in setOf("musicxml", "xml") && t.contains("MusicXML"))) "musicxml"
                else if (t.contains("<museScore")) "mscx"
                else null
            }
        }
    }

    /** Nazwa pliku z poprawnym rozszerzeniem (gdy przyszła bez niego albo z innym). */
    fun nazwa(nazwa: String, rodzaj: String): String {
        val base = safeName(nazwa, "plik")
        val ext = base.substringAfterLast('.', "").lowercase()
        val ok = when (rodzaj) { "mid" -> ext in setOf("mid", "midi", "kar"); "musicxml" -> ext in setOf("musicxml", "xml"); else -> ext == rodzaj }
        return if (ok) base else base.substringBeforeLast('.').ifBlank { "plik" } + "." + rodzaj
    }

    /** Tytuł pieśni z nazwy pliku: bez rozszerzenia, podkreśleń i dopisków typu „(1)”. */
    fun tytul(nazwa: String): String =
        safeName(nazwa).substringBeforeLast('.').replace('_', ' ').replace(Regex("""\s*\(\d+\)$"""), "").trim().ifBlank { "Bez tytułu" }
}
