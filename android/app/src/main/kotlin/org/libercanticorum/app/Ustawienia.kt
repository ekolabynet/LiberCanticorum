// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import android.os.Bundle
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.RadioGroup
import android.widget.ScrollView
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.radiobutton.MaterialRadioButton
import com.google.android.material.R as MR

/** Ustawienia aplikacji (pamięć prywatna). */
object Ustawienia {
    private fun sp(c: Context) = c.getSharedPreferences("ustawienia", Context.MODE_PRIVATE)

    /** Klawisze głośności przewracają strony (pedały „aparatowe” wysyłają właśnie je). */
    fun glosnosc(c: Context) = sp(c).getBoolean("glosnosc", true)
    fun setGlosnosc(c: Context, v: Boolean) = sp(c).edit().putBoolean("glosnosc", v).apply()

    /** Dopasowanie nut: "szerokosc" (przewijanie w pionie) albo "strona" (cała strona na ekranie). */
    fun dopasowanie(c: Context) = sp(c).getString("dopasowanie", "szerokosc") ?: "szerokosc"
    fun setDopasowanie(c: Context, v: String) = sp(c).edit().putString("dopasowanie", v).apply()

    /** Pasek przycisków na ekranie nut widoczny od początku. */
    fun pasek(c: Context) = sp(c).getBoolean("pasek", true)
    fun setPasek(c: Context, v: Boolean) = sp(c).edit().putBoolean("pasek", v).apply()

    /** Kolory z tapety telefonu (Material You, Android 12+) zamiast kolorów Liber Canticorum. */
    fun koloryTapety(c: Context) = sp(c).getBoolean("kolory_tapety", false)
    fun setKoloryTapety(c: Context, v: Boolean) = sp(c).edit().putBoolean("kolory_tapety", v).apply()

    /** Pieśń, której nut szukano w MuseScore (przez 2 godziny) – pobrany plik proponujemy dołączyć do niej. */
    fun celMuseScore(c: Context): String? {
        val t = sp(c).getString("ms_cel", null) ?: return null
        return if (System.currentTimeMillis() - sp(c).getLong("ms_czas", 0) < 2 * 3600_000L) t else null
    }
    fun setCelMuseScore(c: Context, t: String?) =
        sp(c).edit().putString("ms_cel", t).putLong("ms_czas", System.currentTimeMillis()).apply()

    /** Wielkość tekstu (plan, teksty) w sp. */
    /** Akordy w nutach MusicXML po polsku: H zamiast B, B zamiast B♭. */
    fun polskieAkordy(c: Context) = sp(c).getBoolean("polskie_akordy", true)
    fun setPolskieAkordy(c: Context, v: Boolean) = sp(c).edit().putBoolean("polskie_akordy", v).apply()

    fun tekst(c: Context) = sp(c).getFloat("tekst", 20f)
    fun setTekst(c: Context, v: Float) = sp(c).edit().putFloat("tekst", v.coerceIn(12f, 40f)).apply()
}

/** Okno ustawień. */
class UstawieniaActivity : BazaActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "Ustawienia"
        val l = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(context, 20), dp(context, 8), dp(context, 20), dp(context, 32))
        }
        fun naglowek(t: String) = l.addView(this.naglowek(t))
        fun opis(t: String) = l.addView(tekst(t, MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant).apply {
            setPadding(0, 0, 0, dp(context, 8))
        })
        fun przelacznik(t: String, v: Boolean, zmiana: (Boolean) -> Unit) = l.addView(MaterialSwitch(this).apply {
            text = t
            setTextAppearance(MR.style.TextAppearance_Material3_BodyLarge)
            isChecked = v
            setOnCheckedChangeListener { _, x -> zmiana(x) }
        }, LinearLayout.LayoutParams(-1, -2))

        naglowek("Nuty na występie")
        val rg = RadioGroup(this)
        val rSz = MaterialRadioButton(this).apply { text = "Dopasuj do szerokości (przewijanie w pionie) – telefon"; id = 1 }
        val rSt = MaterialRadioButton(this).apply { text = "Cała strona na ekranie – tablet"; id = 2 }
        rg.addView(rSz)
        rg.addView(rSt)
        rg.check(if (Ustawienia.dopasowanie(this) == "strona") 2 else 1)
        rg.setOnCheckedChangeListener { _, id -> Ustawienia.setDopasowanie(this, if (id == 2) "strona" else "szerokosc") }
        l.addView(rg)
        opis("W trakcie występu: dwuklik na nutach albo przycisk 🔍 przełącza dopasowanie; dwa palce – powiększenie.")

        przelacznik("Pokazuj pasek przycisków od początku", Ustawienia.pasek(this)) { Ustawienia.setPasek(this, it) }
        opis("Pasek chowa i pokazuje dotknięcie środka ekranu.")

        naglowek("Pedał i klawisze")
        przelacznik("Klawisze głośności przewracają strony", Ustawienia.glosnosc(this)) { Ustawienia.setGlosnosc(this, it) }
        opis("Pedał Bluetooth działa jak klawiatura. Dalej: strzałka w prawo lub w dół, Page Down, spacja, Enter, " +
             "„następny utwór”, głośność ciszej. Wstecz: strzałka w lewo lub w górę, Page Up, „poprzedni utwór”, " +
             "głośność głośniej. Uprawnienia Bluetooth nie są potrzebne – pedał paruje się w ustawieniach telefonu.")

        naglowek("Wygląd")
        przelacznik("Kolory z tapety telefonu (Material You)", Ustawienia.koloryTapety(this)) {
            Ustawienia.setKoloryTapety(this, it)
            recreate()
        }
        opis("Android 12 i nowsze. Bez tego – kolory Liber Canticorum. Wersja ciemna włącza się razem z ciemnym motywem telefonu.")

        naglowek("Prywatność")
        opis("Aplikacja nie ma żadnych uprawnień (internet, pliki, kontakty, Bluetooth). Widzi tylko paczki, które sam " +
             "otworzysz. Paczki są w pamięci aplikacji i nie trafiają do kopii zapasowej w chmurze.")
        setContentView(ScrollView(this).apply { addView(l, ViewGroup.LayoutParams(-1, -2)) })
    }
}
