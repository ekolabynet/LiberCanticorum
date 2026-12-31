// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.ContentResolver
import android.content.Context
import android.net.Uri
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.PaczkaException
import org.libercanticorum.core.Ref
import org.libercanticorum.core.hex
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest

/**
 * Biblioteka w pamięci aplikacji (prywatnej – inne aplikacje jej nie widzą):
 *  files/paczki/<sha256>.lcpak – wczytane paczki (cała baza z komputera: jedna, nowa zastępuje starą),
 *  cache/pliki/<sha256>.<ext>  – nuty i nagrania wyjęte z paczek (sprawdzone sumą kontrolną; system może je usunąć).
 */
class Biblioteka(ctx: Context) {
    companion object {
        const val MAX_IMPORT = 8L * 1024 * 1024 * 1024
    }

    val dir = File(ctx.filesDir, "paczki").apply { mkdirs() }
    private val cache = File(ctx.cacheDir, "pliki").apply { mkdirs() }

    fun paczki(): List<File> =
        dir.listFiles { f -> f.isFile && f.name.endsWith(".lcpak") }?.sortedByDescending { it.lastModified() } ?: emptyList()

    /** Kopiuje paczkę z [uri] do biblioteki i sprawdza ją; zwraca plik paczki i opis, co się stało. */
    fun importuj(cr: ContentResolver, uri: Uri): Pair<File, String> {
        val tmp = File(dir, "wczytywana.part")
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
        val rodzaj = try {
            Paczka(tmp).use { it.rodzaj }
        } catch (e: Exception) {
            tmp.delete()
            throw e
        }
        val dest = File(dir, hex(md.digest()) + ".lcpak")
        var opis = "Wczytano paczkę."
        if (rodzaj == "baza") {                       // cała baza z komputera – poprzednia kopia bazy znika
            val stare = paczki().filter { f -> f != dest && runCatching { Paczka(f).use { it.rodzaj } }.getOrNull() == "baza" }
            stare.forEach { it.delete() }
            opis = if (stare.isNotEmpty()) "Wczytano bazę – zastąpiła poprzednią." else "Wczytano całą bazę."
        }
        if (dest.exists()) dest.delete()
        if (!tmp.renameTo(dest)) { tmp.delete(); throw PaczkaException("Nie udało się zapisać paczki.") }
        dest.setLastModified(System.currentTimeMillis())
        return dest to opis
    }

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
