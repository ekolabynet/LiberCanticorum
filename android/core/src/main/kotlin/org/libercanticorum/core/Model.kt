// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

/** Plik w paczce: nazwa w ZIP, suma SHA-256, rozmiar. */
data class Ref(val plik: String, val sha256: String, val rozmiar: Long)

/** Załącznik pieśni; pdf / mid – podgląd przeliczony przez MuseScore na komputerze (dla .mscz, .musicxml). */
data class Zalacznik(
    val nazwa: String,
    val ext: String,
    val opis: String,
    val ref: Ref,
    val pdf: Ref?,
    val mid: Ref?,
    /** MusicXML przeliczony z pliku MuseScore na komputerze – nuty z akordami w aplikacji. */
    val xml: Ref? = null,
)

data class Piesn(
    val index: Int,
    val title: String,
    val refren: String,
    val zwrotki: String,
    val uwagi: String,
    val zrodlo: String,
    val tagi: String,
    val numeruj: Boolean,
    val zalaczniki: List<Zalacznik>,
    /** Kategoria (np. Adwent, Maryjne, Części stałe Mszy) i śpiewnik pochodzenia – z programu na komputerze. */
    val kategoria: String = "",
    val spiewnik: String = "",
) {
    /** Nuty do wyświetlenia: pliki PDF; gdy ich nie ma – podgląd PDF z plików MuseScore / MusicXML. */
    fun nuty(): List<Pair<String, Ref>> {
        val pdf = zalaczniki.filter { it.ext in Paczka.PDF }.map { it.nazwa to it.ref }
        if (pdf.isNotEmpty()) return pdf
        return zalaczniki.filter { it.ext in Paczka.SCORE_SOURCES && it.pdf != null }.map { it.nazwa to it.pdf!! }
    }

    /** MIDI do nauki głosów: plik MIDI albo MIDI przeliczone z MuseScore. */
    fun midi(): List<Pair<String, Ref>> =
        zalaczniki.filter { it.ext in Paczka.MIDI }.map { it.nazwa to it.ref } +
            zalaczniki.filter { it.ext in Paczka.SCORE_SOURCES && it.mid != null }.map { it.nazwa to it.mid!! }

    fun nagrania(): List<Pair<String, Ref>> = zalaczniki.filter { it.ext in Paczka.AUDIO }.map { it.nazwa to it.ref }

    /** Pliki MusicXML – nuty z akordami, zwrotkami i transpozycją rysowane w aplikacji. */
    fun musicxml(): List<Pair<String, Ref>> =
        zalaczniki.filter { it.ext in Paczka.MUSICXML }.map { it.nazwa to it.ref } +
            zalaczniki.filter { it.ext !in Paczka.MUSICXML && it.xml != null }.map { it.nazwa to it.xml!! }
}

/** Tekst dnia do standardowej melodii (antyfona, psalm, aklamacja) – z programu na komputerze. */
data class TekstDnia(
    val rodzaj: String,
    val tytul: String,
    val sigla: String,
    val dzien: String,
    val refren: String,
    val zwrotki: String,
)

/** Fragment tekstowy: tekst czytany, uwaga dla muzyków, ogłoszenie, tekst do nauki. */
data class Fragment(val typ: String, val tytul: String, val tekst: String) {
    fun label(): String {
        val (ikona, nazwa) = when (typ) {
            "muzycy" -> "🎼" to "Uwaga dla muzyków"
            "ogloszenie" -> "📢" to "Ogłoszenie"
            "nauka" -> "🎓" to "Tekst do nauki"
            else -> "📖" to "Tekst czytany"
        }
        return "$ikona ${tytul.ifBlank { nazwa }}"
    }
}

/** Pozycja zestawu: pieśń (z uwagami, tekstem dnia, fragmentami przy niej) albo sam fragment tekstowy. */
data class Pozycja(
    val czesc: String,
    val piesn: Int?,
    val uwagi: Map<String, String>,
    val dzien: TekstDnia?,
    val fragmenty: List<Fragment>,
    val fragment: Fragment?,
) {
    /** Krótka linijka pod tytułem: aranżacja, tonacja, wykonawca, uwagi. */
    fun opis(): String = listOfNotNull(
        uwagi["aranzacja"]?.let { "aranżacja: $it" },
        uwagi["tonacja"]?.let { "tonacja: $it" },
        uwagi["wykonawca"],
        uwagi["uwagi"],
        uwagi["zwroc"]?.let { "⚠ $it" },
    ).joinToString(" · ")
}

data class Zestaw(
    val nazwa: String, val data: String, val rodzaj: String, val pozycje: List<Pozycja>,
    /** Dane występu z programu 0.65.4+ (starsze paczki – puste). */
    val godzina: String = "", val miejsce: String = "", val okres: String = "", val okazja: String = "",
) {
    val liczbaPiesni: Int get() = pozycje.count { it.piesn != null }
}
