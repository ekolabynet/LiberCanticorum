// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import org.libercanticorum.core.Json
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Szukaj
import org.libercanticorum.core.WystepZapis
import org.libercanticorum.core.obj
import org.libercanticorum.core.text
import java.io.File
import java.util.UUID

/**
 * Występy ułożone albo zmienione w telefonie (np. na próbie, bez komputera). Zapis: opis w JSON (do dalszej
 * edycji) i gotowa paczka występu w bibliotece – w niej działa wszystko jak w paczce z komputera.
 */
object MojeWystepy {
    val CZESCI = listOf("Przed mszą", "Wejście", "Kyrie", "Gloria", "Psalm", "Alleluja", "Ofiarowanie", "Sanctus",
        "Agnus Dei", "Komunia", "Uwielbienie", "Wyjście", "Po mszy", "")          // "" – wolna lista (koncert, próba)
    val POLA = listOf("tonacja" to "Tonacja", "wykonawca" to "Wykonawca", "aranzacja" to "Aranżacja", "uwagi" to "Uwagi",
        "zwroc" to "Na co zwrócić uwagę")

    class Poz(var czesc: String, var tytul: String, var plik: String?, var piesn: Int?,
              val uwagi: MutableMap<String, Any?> = LinkedHashMap(), val dodatki: MutableMap<String, Any?> = LinkedHashMap(),
              /** Dodatkowe aranżacje z innych paczek: „plik|pieśń|nazwa pliku nut”. */
              val aranzacje: MutableList<String> = ArrayList())

    class Wyst(val id: String, var nazwa: String, var data: String, var godzina: String = "", var miejsce: String = "",
               var okres: String = "", var okazja: String = "", var rodzaj: String = "msza", var zrodlo: String = "",
               val pozycje: MutableList<Poz> = ArrayList())

    private fun katalog(c: Context) = File(c.filesDir, "moje-wystepy").apply { mkdirs() }
    fun paczka(c: Context, id: String) = File(Biblioteka(c).dir, "moj-wystep-$id.lcpak")

    fun nowy(nazwa: String, data: String) = Wyst(UUID.randomUUID().toString().take(12), nazwa, data)

    /** Kopia występu z paczki do zmiany (pieśni – odwołania do tej paczki). */
    fun zZestawu(p: Paczka, zi: Int): Wyst {
        val z = p.suroweZestawy[zi]
        val zest = p.zestawy[zi]
        val w = Wyst(UUID.randomUUID().toString().take(12), z["nazwa"].text(300).ifBlank { "Występ" }, z["data"].text(20),
            z["godzina"].text(10), z["miejsce"].text(300), z["okres"].text(100), z["okazja"].text(300),
            z["rodzaj"].text(20).ifBlank { "msza" }, zest.nazwa + "|" + zest.data)
        (z["pozycje"] as? List<*>).orEmpty().forEach { p0 ->
            val q = (p0 as? Map<*, *>)?.obj() ?: return@forEach
            val idx = (q["piesn"] as? Number)?.toInt()?.takeIf { it in p.songs.indices }
            val dod = LinkedHashMap<String, Any?>().apply { q.filterKeys { it in setOf("dzien", "fragmenty", "fragment") }.forEach { (k, v) -> put(k, v) } }
            w.pozycje += Poz(q["czesc"].text(100), idx?.let { p.songs[it].title } ?: "", if (idx != null) p.file.name else null, idx,
                LinkedHashMap(q["uwagi"].obj()), dod)
        }
        return w
    }

    fun wczytaj(c: Context, id: String): Wyst? = runCatching {
        val j = JSONObject(File(katalog(c), "$id.json").readText())
        val w = Wyst(j.getString("id"), j.optString("nazwa"), j.optString("data"), j.optString("godzina"), j.optString("miejsce"),
            j.optString("okres"), j.optString("okazja"), j.optString("rodzaj", "msza"), j.optString("zrodlo"))
        val a = j.optJSONArray("pozycje") ?: JSONArray()
        for (i in 0 until a.length()) {
            val q = a.getJSONObject(i)
            w.pozycje += Poz(q.optString("czesc"), q.optString("tytul"), q.optString("plik").ifBlank { null },
                if (q.has("piesn") && !q.isNull("piesn")) q.getInt("piesn") else null,
                LinkedHashMap((org.libercanticorum.core.Json.parse(q.optJSONObject("uwagi")?.toString() ?: "{}") as? Map<*, *>)?.obj() ?: emptyMap()),
                LinkedHashMap((org.libercanticorum.core.Json.parse(q.optJSONObject("dodatki")?.toString() ?: "{}") as? Map<*, *>)?.obj() ?: emptyMap()),
                q.optJSONArray("aranzacje")?.let { a2 -> (0 until a2.length()).map { a2.getString(it) }.toMutableList() } ?: ArrayList())
        }
        w
    }.getOrNull()

    /** Zapis opisu i paczki występu (pieśni odszukane po pliku albo – gdy paczka się zmieniła – po tytule). */
    fun zapisz(c: Context, w: Wyst) {
        val j = linkedMapOf<String, Any?>("id" to w.id, "nazwa" to w.nazwa, "data" to w.data, "godzina" to w.godzina,
            "miejsce" to w.miejsce, "okres" to w.okres, "okazja" to w.okazja, "rodzaj" to w.rodzaj, "zrodlo" to w.zrodlo,
            "pozycje" to w.pozycje.map { q -> linkedMapOf("czesc" to q.czesc, "tytul" to q.tytul, "plik" to q.plik, "piesn" to q.piesn,
                "uwagi" to q.uwagi, "dodatki" to q.dodatki, "aranzacje" to q.aranzacje) })
        File(katalog(c), "${w.id}.json").writeText(Json.pisz(j))
        val bib = Biblioteka(c)
        val pozycje = w.pozycje.map { q ->
            val (f, idx) = odszukaj(bib, q)
            val extra = q.aranzacje.mapNotNull { id ->
                val cz = id.split('|'); if (cz.size < 3) return@mapNotNull null
                val pf = File(bib.dir, cz[0]).takeIf { it.exists() } ?: return@mapNotNull null
                Triple(pf, cz[1].toIntOrNull() ?: return@mapNotNull null, cz.drop(2).joinToString("|"))
            }
            WystepZapis.Poz(q.czesc, f, idx, q.uwagi.filterValues { it != null && it.toString().isNotBlank() }, q.dodatki, extra)
        }
        val dane = linkedMapOf<String, Any?>("nazwa" to w.nazwa, "data" to w.data, "rodzaj" to w.rodzaj, "godzina" to w.godzina,
            "miejsce" to w.miejsce, "okres" to w.okres, "okazja" to w.okazja)
        WystepZapis.zapisz(paczka(c, w.id), "Liber Canticorum Android", dane, pozycje, mapOf("id" to w.id, "zrodlo" to w.zrodlo))
    }

    private fun odszukaj(bib: Biblioteka, q: Poz): Pair<File?, Int?> {
        if (q.piesn == null && q.tytul.isBlank()) return null to null
        val f = q.plik?.let { File(bib.dir, it) }
        if (f != null && f.exists() && q.piesn != null) {
            val ok = runCatching { Paczka(f).use { p -> p.songs.getOrNull(q.piesn!!)?.title == q.tytul } }.getOrDefault(false)
            if (ok) return f to q.piesn
        }
        val kandydaci = listOfNotNull(bib.baza(), bib.moje.takeIf { it.exists() }) + bib.paczki()
        for (k in kandydaci.distinct()) {
            if (k.name.startsWith("moj-wystep-")) continue
            val i = runCatching { Paczka(k).use { p -> p.songs.indexOfFirst { Szukaj.fold(it.title) == Szukaj.fold(q.tytul) } } }.getOrDefault(-1)
            if (i >= 0) { q.plik = k.name; q.piesn = i; return k to i }
        }
        return null to null
    }

    fun usun(c: Context, id: String) {
        File(katalog(c), "$id.json").delete()
        paczka(c, id).delete()
    }
}
