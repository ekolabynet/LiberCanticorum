// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.app.Activity
import android.content.Context
import android.os.Bundle
import android.text.TextUtils
import android.view.ContextThemeWrapper
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.color.DynamicColors
import com.google.android.material.color.MaterialColors
import com.google.android.material.R as MR

/**
 * Wspólne dla okien: motyw Material 3 (kolory Liber Canticorum albo z tapety telefonu – Material You),
 * strzałka „wstecz” na pasku aplikacji.
 */
open class BazaActivity : AppCompatActivity() {
    open val wstecz = true

    override fun onCreate(savedInstanceState: Bundle?) {
        if (Ustawienia.koloryTapety(this)) DynamicColors.applyToActivityIfAvailable(this)
        super.onCreate(savedInstanceState)
        if (wstecz) supportActionBar?.setDisplayHomeAsUpEnabled(true)
    }

    override fun onSupportNavigateUp(): Boolean {
        finish()
        return true
    }
}

fun Activity.toastFinish(msg: String?) {
    android.widget.Toast.makeText(this, msg ?: "Błąd", android.widget.Toast.LENGTH_LONG).show()
    finish()
}

/** Kolor z motywu (np. MR.attr.colorPrimary). */
fun Context.kolor(attr: Int, view: View? = null): Int =
    if (view != null) MaterialColors.getColor(view, attr) else MaterialColors.getColor(this, attr, "Liber Canticorum")

fun dp(c: Context, v: Int): Int = (v * c.resources.displayMetrics.density).toInt()

/** Tekst w stylu Material 3 (TextAppearance_Material3_…). */
fun Context.tekst(t: CharSequence, styl: Int, kolorAttr: Int = MR.attr.colorOnSurface): TextView = TextView(this).apply {
    setTextAppearance(styl)
    text = t
    setTextColor(kolor(kolorAttr))
}

/** Nagłówek sekcji (etykieta w kolorze głównym). */
fun Context.naglowek(t: String): TextView = tekst(t, MR.style.TextAppearance_Material3_LabelLarge, MR.attr.colorPrimary).apply {
    setPadding(dp(context, 4), dp(context, 20), dp(context, 4), dp(context, 6))
}

/** Przycisk Material 3: wypełniony (główna czynność), tonalny, obrysowany albo tekstowy. */
fun Context.przycisk(t: String, rodzaj: String = "wypelniony", akcja: (MaterialButton) -> Unit): MaterialButton {
    val ctx = when (rodzaj) {
        "tonalny" -> ContextThemeWrapper(this, R.style.Przycisk_Tonalny)
        "obrys" -> ContextThemeWrapper(this, R.style.Przycisk_Obrys)
        "tekst" -> ContextThemeWrapper(this, R.style.Przycisk_Tekst)
        else -> this
    }
    return MaterialButton(ctx).apply {
        text = t
        isAllCaps = false
        setOnClickListener { akcja(this) }
    }
}

/**
 * Karta listy: tytuł, opis, opcjonalnie nadtytuł (część Mszy) – Material 3 (MaterialCardView, wypełniona).
 * naglowek = true → wiersz nagłówka bez karty (np. nazwa paczki albo części).
 */
fun Activity.karta(tytul: String, opis: String, naglowek: Boolean = false, kursywa: Boolean = false): View {
    if (naglowek) return naglowek(tytul).apply {
        setPadding(dp(context, 20), dp(context, 18), dp(context, 20), dp(context, 4))
    }
    val card = MaterialCardView(this, null, MR.attr.materialCardViewFilledStyle)
    val l = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 12))
    }
    l.addView(tekst(tytul, MR.style.TextAppearance_Material3_TitleMedium).apply {
        if (kursywa) setTypeface(typeface, android.graphics.Typeface.ITALIC)
    })
    if (opis.isNotBlank()) l.addView(tekst(opis, MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant).apply {
        maxLines = 3
        ellipsize = TextUtils.TruncateAt.END
    })
    card.addView(l)
    val box = android.widget.FrameLayout(this).apply {
        setPadding(dp(context, 12), dp(context, 4), dp(context, 12), dp(context, 4))
        addView(card, ViewGroup.LayoutParams(-1, -2))
    }
    return box
}

/** Lista bez linii podziału (karty mają własne odstępy). */
fun Activity.lista(): android.widget.ListView = android.widget.ListView(this).apply {
    divider = null
    dividerHeight = 0
    setPadding(0, dp(context, 6), 0, dp(context, 24))
    clipToPadding = false
}
