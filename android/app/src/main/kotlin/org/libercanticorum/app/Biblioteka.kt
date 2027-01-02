// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import android.widget.Toast
import androidx.core.content.FileProvider
import org.libercanticorum.core.Moje
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.PaczkaException
import org.libercanticorum.core.Ref
import org.libercanticorum.core.Rozpoznaj
import org.libercanticorum.core.hex
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest

/**
 * Biblioteka w pamięci aplikacji (prywatnej – inne aplikacje jej nie widzą):
 *  files/paczki/<sha256>.lcpak – wczytane paczki (cała baza z komputera: jedna, nowa zastępuje starą),
 *  files/paczki/moje.lcpak     – „Pobrane na telefonie” (pliki dodane w telefonie, np. nuty z MuseScore),
 *  cache/pliki/<sha256>.<ext>  – nuty i nagrania wyjęte z paczek (sprawdzone sumą kontrolną; system może je usunąć).
 */
class Biblioteka(private val ctx: Context) {
    companion object {
        const val MAX_IMPORT = 8L * 1024 * 1024 * 1024
        val ZNANE = setOf("pdf", "mid", "mp3", "ogg", "wav", "flac", "m4a", "mscz", "mscx", "mxl", "musicxml")
    }

    /** Co przyszło z zewnątrz: paczka (już w bibliotece) albo pojedynczy plik do dołączenia do pieśni. */
    sealed class Wynik {
        class Pakiet(val plik: File, val opis: String) : Wynik()
        class Plik(val tmp: File, val nazwa: String, val rodzaj: String) : Wynik()
    }

    val dir = File(ctx.filesDir, "paczki").apply { mkdirs() }
    val moje = File(dir, "moje.lcpak")
    private val cache = File(ctx.cacheDir, "pliki").apply { mkdirs() }
    private val program get() = "Liber Canticorum Android " + runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName }.getOrDefault("")

    fun paczki(): List<File> =
        dir.listFiles { f -> f.isFile && f.name.endsWith(".lcpak") }?.sortedByDescending { it.lastModified() } ?: emptyList()

    fun rodzaj(f: File): String? = runCatching { Paczka(f).use { it.rodzaj } }.getOrNull()

    /** Paczka z całą bazą (do wyszukiwania), a gdy jej nie ma – najnowsza paczka inna niż „moje”. */
    fun baza(): File? = paczki().firstOrNull { rodzaj(it) == "baza" } ?: paczki().firstOrNull { it != moje }

    /** Kopiuje plik z [uri] do aplikacji i rozpoznaje go po zawartości. */
    fun importuj(cr: ContentResolver, uri: Uri): Wynik {
        val nazwa = runCatching {
            cr.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0) else null
            }
        }.getOrNull() ?: uri.lastPathSegment?.substringAfterLast('/') ?: "plik"
        val tmp = File(dir, "wczytywany.part")
        val md = MessageDigest.getInstance("SHA-256")
        var total = 0L
        val inp = cr.openInputStream(uri) ?: throw PaczkaException("Nie można otworzyć pliku.")
        inp.use { s ->
            FileOutputStream(tmp).use { out ->
                val buf = ByteArray(256 * 1024)
                while (true) {
                    val n = s.read(buf)
                    if (n < 0) break
                    total += n
                    if (total > MAX_IMPORT) { tmp.delete(); throw PaczkaException("Plik jest za duży.") }
                    md.update(buf, 0, n)
                    out.write(buf, 0, n)
                }
            }
        }
        val rodzaj = Rozpoznaj.rodzaj(tmp, nazwa)
        if (rodzaj == null) {
            tmp.delete()
            throw PaczkaException("Nieznany rodzaj pliku „$nazwa”. Aplikacja przyjmuje paczki Liber Canticorum (.lcpak), " +
                "nuty (PDF, MuseScore, MusicXML), MIDI i nagrania (MP3, OGG, WAV, FLAC, M4A).")
        }
        if (rodzaj != "lcpak") {
            val f = File(dir, "plik.part")
            f.delete()
            tmp.renameTo(f)
            return Wynik.Plik(f, Rozpoznaj.nazwa(nazwa, rodzaj), rodzaj)
        }
        val rp = try {
            Paczka(tmp).use { it.rodzaj }
        } catch (e: Exception) {
            tmp.delete()
            throw e
        }
        val dest = if (rp == Moje.RODZAJ) File(dir, "z-telefonu-" + hex(md.digest()).take(16) + ".lcpak")
                   else File(dir, hex(md.digest()) + ".lcpak")
        var opis = "Wczytano paczkę."
        if (rp == "baza") {                           // cała baza z komputera – poprzednia kopia bazy znika
            val stare = paczki().filter { f -> f != dest && rodzaj(f) == "baza" }
            stare.forEach { it.delete() }
            opis = if (stare.isNotEmpty()) "Wczytano bazę – zastąpiła poprzednią." else "Wczytano całą bazę."
        }
        if (dest.exists()) dest.delete()
        if (!tmp.renameTo(dest)) { tmp.delete(); throw PaczkaException("Nie udało się zapisać paczki.") }
        dest.setLastModified(System.currentTimeMillis())
        // kontrola: co jest w paczce (pieśni, występy, z jakiego programu) – od razu widać, czego brakuje
        runCatching {
            Paczka(dest).use { p ->
                opis += "\n\nPieśni: ${p.songs.size}, występów: ${p.zestawy.size}." +
                    (if (p.program.isNotBlank()) "\nUtworzona w: ${p.program}." else "")
                if (p.zestawy.isEmpty() && rp != Moje.RODZAJ)
                    opis += "\n\nTa paczka nie ma występów. Występ z kolejnością pieśni zapiszesz na komputerze przyciskiem " +
                        "„📱 Paczka na telefon” w widoku zestawu, a wszystkie zapisane występy – „📱 Cała baza na telefon” " +
                        "(menu Plik, program 0.65.2 lub nowszy). Zwykły eksport paczki pieśni nie zawiera występów."
            }
        }
        return Wynik.Pakiet(dest, opis)
    }

    /** Dołącza pobrany plik do pieśni [tytul] w „Pobranych na telefonie”. */
    fun dolacz(w: Wynik.Plik, tytul: String, zrodlo: String = ""): Int {
        try {
            val i = Moje.dodaj(moje, tytul, w.nazwa, w.tmp, program, zrodlo)
            runCatching { zMusicPdf(w.tmp, w.nazwa, tytul) }
            return i
        } finally {
            w.tmp.delete()
        }
    }

    /**
     * Music PDF: nuty MusicXML, MIDI i nagrania MP3 (całość i głosy) z jego środka – osobne pliki pieśni [tytul]
     * w Pobranych (aranżacja z głosami, odsłuch). Zwykły PDF – nic się nie dzieje. Zwraca liczbę dodanych plików.
     */
    fun zMusicPdf(pdf: File, nazwa: String, tytul: String): Int {
        if (!nazwa.lowercase().endsWith(".pdf") || pdf.length() !in 16..(100L * 1024 * 1024)) return 0
        val z = org.libercanticorum.core.MusicPdf.zalaczniki(pdf.readBytes())
        if (z.isEmpty()) return 0
        val glosy = org.libercanticorum.core.MusicPdf.glosy(z).associate { (n, p) -> p to n }
        val stem = nazwa.substringBeforeLast('.').removeSuffix(" (Music PDF)")
        var n = 0
        for ((k, dane) in z) {
            val ext = k.substringAfterLast('.', "").lowercase()
            val cel = when {
                ext == "mxl" || ext == "musicxml" -> "$stem.mxl".takeIf { ext == "mxl" } ?: "$stem.musicxml"
                ext == "mid" || ext == "midi" -> "$stem.mid"
                ext == "mp3" -> "$stem – " + (glosy[k] ?: if (k == "calosc.mp3") "całość" else k.substringBeforeLast('.')) + ".mp3"
                else -> continue
            }
            val t = File(cache, "musicpdf-" + System.nanoTime() + "." + ext)
            try { t.writeBytes(dane); Moje.dodaj(moje, tytul, cel, t, program, "Music PDF"); n++ } finally { t.delete() }
        }
        return n
    }

    fun usunZMoich(piesn: Int, plik: Int) = Moje.usun(moje, piesn, plik, program)

    /** Plik z paczki do wyświetlenia (PDF) albo odtworzenia – raz wyjęty, potem z pamięci podręcznej. */
    fun plik(p: Paczka, ref: Ref, ext: String): File {
        val f = File(cache, "${ref.sha256}.${ext.filter { it.isLetterOrDigit() }.take(8)}")
        if (!f.exists() || f.length() != ref.rozmiar) {
            f.delete()
            p.extract(ref, f)
        }
        return f
    }

    fun usun(f: File) {
        if (f.parentFile == dir) f.delete()
    }
}

/** Typ pliku dla innych aplikacji. */
fun typPliku(nazwa: String): String = when (nazwa.substringAfterLast('.', "").lowercase()) {
    "pdf" -> "application/pdf"
    "mid", "midi", "kar" -> "audio/midi"
    "mp3" -> "audio/mpeg"
    "ogg", "oga", "opus" -> "audio/ogg"
    "wav" -> "audio/x-wav"
    "flac" -> "audio/flac"
    "m4a", "aac" -> "audio/mp4"
    "mscz" -> "application/x-musescore"
    "mscx" -> "application/x-musescore+xml"
    "musicxml", "xml" -> "application/vnd.recordare.musicxml+xml"
    "mxl" -> "application/vnd.recordare.musicxml"
    else -> "*/*"
}

/** Otwiera plik z paczki w innej aplikacji (MuseScore, czytnik PDF, odtwarzacz) – tylko na czas otwarcia. */
fun Activity.otworzW(p: Paczka, ref: Ref, nazwa: String) {
    try {
        val f = Biblioteka(this).plik(p, ref, nazwa.substringAfterLast('.', "bin"))
        val uri = FileProvider.getUriForFile(this, "$packageName.pliki", f)
        val i = Intent(Intent.ACTION_VIEW).setDataAndType(uri, typPliku(nazwa)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(i, "Otwórz „$nazwa” w…"))
    } catch (e: ActivityNotFoundException) {
        Toast.makeText(this, "Brak aplikacji, która otworzy ten plik.", Toast.LENGTH_LONG).show()
    } catch (e: Exception) {
        Toast.makeText(this, "Nie można otworzyć: ${e.message}", Toast.LENGTH_LONG).show()
    }
}

/** Wysyła „Pobrane na telefonie” jako paczkę do komputera (mail, komunikator, Dysk Google…). */
fun Activity.wyslijMoje() {
    val bib = Biblioteka(this)
    if (!bib.moje.exists()) {
        Toast.makeText(this, "Nie ma jeszcze pobranych plików.", Toast.LENGTH_LONG).show()
        return
    }
    val dir = File(cacheDir, "wyslij").apply { mkdirs() }
    dir.listFiles()?.forEach { it.delete() }
    val f = File(dir, "Liber Canticorum – z telefonu ${java.time.LocalDate.now()}.lcpak")
    bib.moje.copyTo(f, overwrite = true)
    val uri = FileProvider.getUriForFile(this, "$packageName.pliki", f)
    val i = Intent(Intent.ACTION_SEND).setType("application/octet-stream").putExtra(Intent.EXTRA_STREAM, uri)
        .putExtra(Intent.EXTRA_SUBJECT, "Liber Canticorum – pliki z telefonu").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    startActivity(Intent.createChooser(i, "Wyślij do komputera"))
}
