// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

import java.io.File
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/**
 * Występ ułożony albo zmieniony w telefonie zapisany jako zwykła paczka występu (.lcpak, rodzaj „wystep”):
 * pieśni (z plikami) skopiowane z paczek w telefonie i jeden zestaw z kolejnością, uwagami, tekstem dnia i
 * fragmentami. Dzięki temu w telefonie działa jak paczka z komputera (nuty, próba, plan), a program na komputerze
 * (0.65.4+) przy imporcie doda pieśni i występ.
 */
object WystepZapis {
    const val RODZAJ = "wystep"

    /** Pozycja: część, pieśń ([zrodlo] + numer) albo sam tekst; uwagi (aranzacja, wykonawca, tonacja, uwagi, zwroc)
     *  i dodatki (dzien, fragmenty, fragment) – jak w programie na komputerze. */
    class Poz(val czesc: String, val zrodlo: File?, val piesn: Int?, val uwagi: Map<String, Any?>, val dodatki: Map<String, Any?>,
              /** Dodatkowe aranżacje (paczka, pieśń, nazwa pliku nut) – dołączane do plików tej pieśni. */
              val aranzacje: List<Triple<File, Int, String>> = emptyList())

    fun zapisz(dest: File, program: String, dane: Map<String, Any?>, pozycje: List<Poz>, lokalny: Map<String, Any?>) {
        val tmp = File(dest.parentFile, dest.name + ".zapis")
        val paczki = HashMap<String, Paczka>()
        try {
            ZipOutputStream(tmp.outputStream().buffered()).use { z ->
                val nowe = LinkedHashMap<Pair<String, Int>, Int>()
                val piesni = ArrayList<Map<String, Any?>>()
                var n = 0
                fun kopiuj(p: Paczka, r: Any?, folder: String, nazwa: String): Map<String, Any?>? {
                    val o = r as? Map<*, *> ?: return null
                    val ref = Ref(o["plik"] as? String ?: return null, o["sha256"] as? String ?: return null, 0)
                    val dane0 = p.read(ref)
                    n++
                    val member = if (folder == "pliki") "pliki/%05d/%s".format(n, safeName(nazwa).replace('/', '_')) else "pochodne/%05d.%s".format(n, nazwa)
                    z.putNextEntry(ZipEntry(member)); z.write(dane0); z.closeEntry()
                    return mapOf("plik" to member, "sha256" to hex(MessageDigest.getInstance("SHA-256").digest(dane0)), "rozmiar" to dane0.size)
                }
                var style: Map<String, Any?>? = null
                val poz = pozycje.map { q ->
                    var idx: Int? = null
                    if (q.zrodlo != null && q.piesn != null) {
                        val p = paczki.getOrPut(q.zrodlo.absolutePath) { Paczka(q.zrodlo) }
                        if (style == null && p.style.isNotEmpty()) style = p.style
                        val key = (q.zrodlo.absolutePath + q.aranzacje.joinToString("") { "|" + it.first.name + it.second + it.third }) to q.piesn
                        fun zalaczniki(pp: Paczka, r: Map<String, Any?>, tylko: String?) = r["att"].list().mapNotNull { a0 ->
                            val a = (a0 as? Map<*, *>)?.obj() ?: return@mapNotNull null
                            val nazwa = a["nazwa"].text(300).ifBlank { "plik" }
                            if (tylko != null && nazwa != tylko) return@mapNotNull null
                            val glowny = kopiuj(pp, a, "pliki", nazwa) ?: return@mapNotNull null
                            val poch = a["pochodne"].obj().mapNotNull { (k, v) -> kopiuj(pp, v, "pochodne", k.filter { it.isLetterOrDigit() }.take(10))?.let { k to it } }.toMap()
                            a + glowny + (if (poch.isNotEmpty()) mapOf("pochodne" to poch) else emptyMap())
                        }
                        idx = nowe[key] ?: p.surowePiesni.getOrNull(q.piesn)?.let { r ->
                            val att = ArrayList(zalaczniki(p, r, null))
                            for ((pf, pi, nazwa) in q.aranzacje) runCatching {
                                val p2 = paczki.getOrPut(pf.absolutePath) { Paczka(pf) }
                                p2.surowePiesni.getOrNull(pi)?.let { r2 -> att += zalaczniki(p2, r2, nazwa) }
                            }
                            piesni += r + mapOf("att" to att.distinctBy { it["sha256"] ?: it })
                            (piesni.size - 1).also { nowe[key] = it }
                        }
                    }
                    if (idx == null && q.dodatki["fragment"] == null) return@map null
                    linkedMapOf<String, Any?>("czesc" to q.czesc, "piesn" to idx, "uwagi" to q.uwagi).apply { putAll(q.dodatki) }
                }.filterNotNull()
                val zestaw = LinkedHashMap<String, Any?>(dane).apply { put("pozycje", poz) }
                val manifest = linkedMapOf<String, Any?>(
                    "format" to Paczka.FORMAT, "wersja_formatu" to Paczka.FORMAT_VERSION, "program" to program,
                    "utworzono" to java.time.LocalDateTime.now().withNano(0).toString(), "rodzaj_paczki" to RODZAJ,
                    "lokalny" to lokalny, "piesni" to piesni, "zestawy" to listOf(zestaw),
                )
                style?.let { manifest["style_tekstu"] = it }
                z.putNextEntry(ZipEntry("manifest.json")); z.write(Json.pisz(manifest).toByteArray(Charsets.UTF_8)); z.closeEntry()
            }
        } catch (e: Exception) {
            tmp.delete(); throw e
        } finally {
            paczki.values.forEach { runCatching { it.close() } }
        }
        if (dest.exists() && !dest.delete()) { tmp.delete(); throw PaczkaException("Nie udało się zapisać występu.") }
        if (!tmp.renameTo(dest)) { tmp.delete(); throw PaczkaException("Nie udało się zapisać występu.") }
    }
}
