// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.app.Activity
import android.app.DatePickerDialog
import android.app.TimePickerDialog
import android.content.Context
import android.text.InputType
import android.widget.EditText
import android.widget.LinearLayout
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import org.json.JSONObject
import org.libercanticorum.core.Zestaw
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

/**
 * Data, godzina i miejsce występu: z paczki, a gdy ich brakuje (albo trzeba poprawić) – dopisane w telefonie.
 * Dopisane dane są zapamiętane w telefonie dla tego występu (paczka zostaje bez zmian).
 */
object DaneWystepu {
    data class Dane(val data: String, val godzina: String, val miejsce: String)

    private fun sp(c: Context) = c.getSharedPreferences("wystepy", Context.MODE_PRIVATE)
    private fun klucz(z: Zestaw) = z.nazwa + "|" + z.data

    fun dla(c: Context, z: Zestaw): Dane {
        val j = sp(c).getString(klucz(z), null)?.let { runCatching { JSONObject(it) }.getOrNull() }
        fun pole(n: String, zPaczki: String) = j?.optString(n).orEmpty().ifBlank { zPaczki }
        return Dane(pole("data", z.data), pole("godzina", z.godzina), pole("miejsce", z.miejsce))
    }

    fun brakuje(d: Dane) = d.data.isBlank() || d.godzina.isBlank() || d.miejsce.isBlank()

    fun opis(d: Dane): String {
        val dzien = runCatching {
            LocalDate.parse(d.data).format(DateTimeFormatter.ofPattern("EEEE, d MMMM yyyy", Locale.forLanguageTag("pl")))
        }.getOrDefault(d.data)
        return listOf(dzien, d.godzina.let { if (it.isNotBlank()) "godz. $it" else "" }, d.miejsce).filter { it.isNotBlank() }.joinToString(" · ")
    }

    /** Okno: data (kalendarz), godzina (zegar), miejsce; po zapisaniu – [po]. */
    fun edytuj(a: Activity, z: Zestaw, po: () -> Unit) =
        okno(a, null, dla(a, z), { _, d ->
            sp(a).edit().putString(klucz(z), JSONObject().put("data", d.data).put("godzina", d.godzina).put("miejsce", d.miejsce).toString()).apply()
            po()
        }) { sp(a).edit().remove(klucz(z)).apply(); po() }

    /** Okno danych występu: (nazwa – gdy nie null), data, godzina, miejsce. */
    fun okno(a: Activity, nazwa: String?, d: Dane, zapisz: (String?, Dane) -> Unit, jakWPaczce: (() -> Unit)? = null) {
        fun pole(podp: String, wart: String) = EditText(a).apply { hint = podp; setText(wart); setSingleLine() }
        val nazwaP = nazwa?.let { pole("Nazwa (np. Msza – niedziela, Koncert kolęd)", it).apply { inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES } }
        val data = pole("Data (dotknij – kalendarz)", d.data).apply {
            isFocusable = false
            setOnClickListener {
                val t = runCatching { LocalDate.parse(text.toString()) }.getOrDefault(LocalDate.now())
                DatePickerDialog(a, { _, y, m, dd -> setText(LocalDate.of(y, m + 1, dd).toString()) }, t.year, t.monthValue - 1, t.dayOfMonth).show()
            }
        }
        val godz = pole("Godzina (dotknij – zegar)", d.godzina).apply {
            isFocusable = false
            setOnClickListener {
                val p = text.toString().split(":").mapNotNull { it.toIntOrNull() }
                TimePickerDialog(a, { _, hh, mm -> setText("%02d:%02d".format(hh, mm)) }, p.getOrElse(0) { 10 }, p.getOrElse(1) { 0 }, true).show()
            }
        }
        val miejsce = pole("Miejsce (kościół, sala…)", d.miejsce).apply { inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES }
        val l = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(a, 24), dp(a, 8), dp(a, 24), 0)
            nazwaP?.let { addView(it) }
            addView(data); addView(godz); addView(miejsce)
        }
        val b = MaterialAlertDialogBuilder(a).setTitle("Dane występu").setView(l)
            .setPositiveButton("Zapisz") { _, _ ->
                zapisz(nazwaP?.text?.toString()?.trim(), Dane(data.text.toString().trim(), godz.text.toString().trim(), miejsce.text.toString().trim()))
            }
            .setNegativeButton("Anuluj", null)
        if (jakWPaczce != null) b.setNeutralButton("Jak w paczce") { _, _ -> jakWPaczce() }
        b.show()
    }
}
