// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import com.google.android.material.dialog.MaterialAlertDialogBuilder
import org.libercanticorum.core.Paczka
import java.io.File
import java.time.LocalDate

/** Dodawanie do występu (istniejącego z kalendarza albo nowego): pieśni z importu, występy z paczki. */
object DoWystepu {
    /** Wybór występu; wynik – występ w telefonie do zmiany (występ z paczki z komputera – jego kopia). */
    fun wybierz(a: BazaActivity, po: (MojeWystepy.Wyst) -> Unit) {
        val lista = runCatching { KalendarzActivity.wystepy(Biblioteka(a), a) }.getOrDefault(emptyList())
        val opcje = listOf("➕  Nowy występ") + lista.map { w -> w.nazwa + (w.opis.ifBlank { null }?.let { " · $it" } ?: "") }
        MaterialAlertDialogBuilder(a).setTitle("Do którego występu?")
            .setItems(opcje.toTypedArray()) { _, k ->
                if (k == 0) DaneWystepu.okno(a, "", DaneWystepu.Dane(LocalDate.now().toString(), "", ""), { n, d ->
                    po(MojeWystepy.nowy(n?.ifBlank { null } ?: "Występ ${d.data}", d.data).apply { godzina = d.godzina; miejsce = d.miejsce })
                })
                else {
                    val w = lista[k - 1]
                    runCatching {
                        Paczka(w.plik).use { p ->
                            (p.lokalny["id"] as? String)?.let { MojeWystepy.wczytaj(a, it) } ?: MojeWystepy.zZestawu(p, w.zestaw)
                        }
                    }.onSuccess(po).onFailure { e -> blad(a, e) }
                }
            }.setNegativeButton("Anuluj", null).show()
    }

    fun czesc(a: BazaActivity, dom: String?, po: (String) -> Unit) {
        MaterialAlertDialogBuilder(a).setTitle("Do której części?")
            .setItems(MojeWystepy.CZESCI.map { (if (it == dom) "● " else "") + it.ifBlank { "Utwory (wolna lista)" } }.toTypedArray()) { _, k -> po(MojeWystepy.CZESCI[k]) }
            .show()
    }

    /** Pieśń [idx] z paczki [plik] do występu: wybór występu i części, zapis, okno zmiany występu. */
    fun piesn(a: BazaActivity, plik: File, idx: Int, tytul: String) = wybierz(a) { w ->
        czesc(a, w.pozycje.lastOrNull()?.czesc) { cz ->
            val kol = MojeWystepy.CZESCI.indexOf(cz).let { if (it < 0) 999 else it }
            val gdzie = w.pozycje.indexOfFirst { (MojeWystepy.CZESCI.indexOf(it.czesc).let { k -> if (k < 0) 999 else k }) > kol }
            w.pozycje.add(if (gdzie < 0) w.pozycje.size else gdzie, MojeWystepy.Poz(cz, tytul, plik.name, idx))
            zapiszIOtworz(a, w)
        }
    }

    /** Występ [zi] z paczki [plik] – jego pozycje na koniec wybranego występu (albo jako nowy występ do zmian). */
    fun wystep(a: BazaActivity, plik: File, zi: Int) = wybierz(a) { w ->
        runCatching { Paczka(plik).use { p -> MojeWystepy.zZestawu(p, zi).pozycje } }
            .onSuccess { poz -> w.pozycje.addAll(poz); zapiszIOtworz(a, w) }.onFailure { e -> blad(a, e) }
    }

    private fun zapiszIOtworz(a: BazaActivity, w: MojeWystepy.Wyst) =
        runCatching { MojeWystepy.zapisz(a, w) }.onSuccess { EdycjaActivity.otworz(a, w.id) }.onFailure { e -> blad(a, e) }

    private fun blad(a: BazaActivity, e: Throwable) =
        MaterialAlertDialogBuilder(a).setTitle("Nie udało się").setMessage(e.message ?: e.toString()).setPositiveButton("OK", null).show()
}
