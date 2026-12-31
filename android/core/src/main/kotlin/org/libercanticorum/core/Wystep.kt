// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

/**
 * Występ: zestaw rozpisany na kolejne „strony” do przewracania – nuty (PDF, strona po stronie)
 * i strony tekstowe (tekst dnia zaraz po nutach melodii, fragmenty tekstowe, pieśń bez nut – sam tekst).
 * Liczbę stron PDF zna dopiero Android (PdfRenderer), więc tu powstają „materiały” pozycji, a strony
 * rozpisuje aplikacja: [Material.Nuty] → tyle stron, ile ma PDF.
 */
sealed class Material {
    data class Nuty(val nazwa: String, val ref: Ref) : Material()
    data class Tekst(val tytul: String, val bloki: List<Blok>) : Material()
}

/** Akapit tekstu: etykieta (np. „Ref.”, „2.”, „🎼 Uwaga dla muzyków”) i wiersze. */
data class Blok(val etykieta: String, val wiersze: List<String>, val refren: Boolean = false)

object Wystep {
    /** Materiały jednej pozycji zestawu, w kolejności wyświetlania. */
    fun materialy(p: Paczka, poz: Pozycja): List<Material> {
        poz.fragment?.let { f -> return listOf(Material.Tekst(f.label(), Teksty.akapity(f.tekst))) }
        val s = p.songs.getOrNull(poz.piesn ?: return emptyList()) ?: return emptyList()
        val out = ArrayList<Material>()
        val nuty = s.nuty()
        nuty.forEach { (nazwa, ref) -> out.add(Material.Nuty(nazwa, ref)) }
        val dod = ArrayList<Blok>()
        poz.dzien?.let { dod += Teksty.tekstDnia(it, s.title) }
        poz.fragmenty.forEach { f -> dod += Teksty.akapity(f.tekst, f.label()) }
        if (nuty.isEmpty() && poz.dzien == null) dod.addAll(0, Teksty.piesn(s))       // bez nut – tekst pieśni
        if (dod.isNotEmpty()) out.add(Material.Tekst(poz.dzien?.tytul?.ifBlank { null } ?: s.title, dod))
        return out
    }

    /** Tytuł pozycji na liście i w pasku występu. */
    fun tytul(p: Paczka, poz: Pozycja): String =
        poz.fragment?.label() ?: p.songs.getOrNull(poz.piesn ?: -1)?.title ?: "?"
}

/** Teksty: znaczniki stylów z programu na komputerze ({akcent: …}, „//”) → czysty tekst w akapitach. */
object Teksty {
    private val MARK = Regex("""\{\s*([A-Za-z0-9ĄĆĘŁŃÓŚŹŻąćęłńóśźż_][A-Za-z0-9ĄĆĘŁŃÓŚŹŻąćęłńóśźż_ -]{0,23}?)\s*:\s?([^{}]*)\}""")
    private val BREAK = Regex("""[ \t]*//[ \t]*""")
    private val TITLE = Regex("""^\s*\[[^\]]*]\s*""")

    /** Tekst bez znaczników stylów; „//” → nowy wiersz. Style w osobnym wierszu (podtytuł, tłumaczenie) –
     *  na telefonie po prostu w tym samym wierszu (prosty tekst; pełne style – w kolejnym kroku). */
    fun plain(t: String): String = BREAK.replace(MARK.replace(t) { it.groupValues[2] }, "\n")

    fun akapity(t: String, etykieta: String = ""): List<Blok> {
        val paras = plain(t).trim().split(Regex("""\n\s*\n""")).map { it.trim() }.filter { it.isNotEmpty() }
        return paras.mapIndexed { i, para -> Blok(if (i == 0) etykieta else "", para.lines().map { it.trim() }.filter { it.isNotEmpty() }) }
    }

    fun tekstDnia(d: TekstDnia, melodia: String): List<Blok> {
        val out = ArrayList<Blok>()
        out += Blok("", listOf("do melodii: $melodia"))
        val ref = plain(d.refren).lines().map { it.trim() }.filter { it.isNotEmpty() }
        if (ref.isNotEmpty()) out += Blok("Ref.", ref, refren = true)
        plain(d.zwrotki).trim().split(Regex("""\n\s*\n""")).map { it.trim() }.filter { it.isNotEmpty() }.forEachIndexed { i, v ->
            val lines = v.lines().map { it.trim() }.filter { it.isNotEmpty() }.toMutableList()
            val m = Regex("""^(\d+)\.\s*(.*)$""").find(lines.first())
            val label = if (m != null) { lines[0] = m.groupValues[2]; "${m.groupValues[1]}." } else "${i + 1}."
            out += Blok(label, lines.filter { it.isNotEmpty() })
        }
        return out
    }

    /** Tekst pieśni (gdy nie ma nut): refren i zwrotki, bez tytułów części [..] i znaczników. */
    fun piesn(s: Piesn): List<Blok> {
        val out = ArrayList<Blok>()
        val ref = plain(s.refren).lines().map { TITLE.replace(it, "").trim() }.filter { it.isNotEmpty() && it != "*" }
        if (ref.isNotEmpty()) out += Blok("Ref.", ref, refren = true)
        plain(s.zwrotki).trim().split(Regex("""\n\s*\n""")).map { it.trim() }.filter { it.isNotEmpty() }.forEachIndexed { i, v ->
            val lines = v.lines().map { TITLE.replace(it, "").trim() }.filter { it.isNotEmpty() }.toMutableList()
            if (lines.isEmpty()) return@forEachIndexed
            val m = Regex("""^(\d+)\.\s*(.*)$""").find(lines.first())
            val label = when {
                m != null -> { lines[0] = m.groupValues[2]; "${m.groupValues[1]}." }
                s.numeruj -> "${i + 1}."
                else -> ""
            }
            out += Blok(label, lines.filter { it.isNotEmpty() })
        }
        return out
    }
}
