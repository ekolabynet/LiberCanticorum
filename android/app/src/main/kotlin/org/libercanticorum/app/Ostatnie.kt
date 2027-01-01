// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import org.json.JSONArray
import org.json.JSONObject
import org.libercanticorum.core.Paczka
import java.io.File

/** Ostatnio otwierane pieśni (do ekranu startowego) i ich miniatury (pierwsza strona nut PDF). */
object Ostatnie {
    data class Poz(val paczka: String, val piesn: Int, val tytul: String)
    private const val ILE = 15

    private fun sp(c: Context) = c.getSharedPreferences("start", Context.MODE_PRIVATE)

    fun dodaj(c: Context, paczka: File, piesn: Int, tytul: String) {
        val l = lista(c).filterNot { it.tytul == tytul }.toMutableList()
        l.add(0, Poz(paczka.absolutePath, piesn, tytul))
        val a = JSONArray()
        l.take(ILE).forEach { a.put(JSONObject().put("paczka", it.paczka).put("piesn", it.piesn).put("tytul", it.tytul)) }
        sp(c).edit().putString("ostatnie", a.toString()).putString("paczka", paczka.absolutePath).putInt("piesn", piesn).putString("tytul", tytul).apply()
    }

    fun lista(c: Context): List<Poz> = runCatching {
        val a = JSONArray(sp(c).getString("ostatnie", "[]"))
        (0 until a.length()).map { a.getJSONObject(it) }.map { Poz(it.getString("paczka"), it.getInt("piesn"), it.getString("tytul")) }
            .filter { File(it.paczka).exists() }
    }.getOrDefault(emptyList())

    /** Miniatura: pierwsza strona pierwszych nut PDF pieśni (zapamiętana w pamięci podręcznej); null – brak PDF. */
    fun miniatura(c: Context, plik: File, piesn: Int, szer: Int): Bitmap? = runCatching {
        Paczka(plik).use { p ->
            val (_, ref) = p.songs.getOrNull(piesn)?.nuty()?.firstOrNull() ?: return null
            val dir = File(c.cacheDir, "miniatury").apply { mkdirs() }
            val png = File(dir, ref.sha256.take(24) + "_$szer.png")
            if (png.exists()) return BitmapFactory.decodeFile(png.absolutePath)
            val pdf = Biblioteka(c).plik(p, ref, "pdf")
            ParcelFileDescriptor.open(pdf, ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
                PdfRenderer(fd).use { r ->
                    r.openPage(0).use { s ->
                        val h = (szer.toLong() * s.height / s.width.coerceAtLeast(1)).toInt().coerceIn(1, szer * 2)
                        Bitmap.createBitmap(szer, h, Bitmap.Config.ARGB_8888).also { b ->
                            b.eraseColor(Color.WHITE); s.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                            png.outputStream().use { o -> b.compress(Bitmap.CompressFormat.PNG, 90, o) }
                        }
                    }
                }
            }
        }
    }.getOrNull()
}
