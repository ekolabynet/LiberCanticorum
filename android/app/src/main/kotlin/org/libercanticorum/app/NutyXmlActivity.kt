// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.media.MediaPlayer
import android.os.Bundle
import android.util.Base64
import android.view.Gravity
import android.view.Menu
import android.view.MenuItem
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import com.google.android.material.button.MaterialButton
import org.json.JSONObject
import org.libercanticorum.core.MusicXml
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Ref
import org.libercanticorum.core.Szukaj
import java.io.File
import com.google.android.material.R as MR

/**
 * Nuty z MusicXML rysowane w aplikacji (Verovio w assets, bez internetu): wszystkie głosy albo melodia
 * z akordami i zwrotkami, transpozycja (pamiętana dla pieśni), polskie nazwy akordów (H, B), odsłuch MIDI.
 */
class NutyXmlActivity : BazaActivity() {
    private lateinit var web: WebView
    private lateinit var opisT: TextView
    private lateinit var grajB: MaterialButton
    private lateinit var widokB: MaterialButton
    private var xml = ""
    private var klucz = ""
    private var transpozycja = 0
    private var melodia = false
    private var skala = 45
    private var player: MediaPlayer? = null

    private val prefs by lazy { getSharedPreferences("nuty_xml", Context.MODE_PRIVATE) }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val tytul = intent.getStringExtra("tytul") ?: ""
        val nazwa = intent.getStringExtra("nazwa") ?: "nuty.musicxml"
        title = tytul.ifBlank { nazwa }
        supportActionBar?.subtitle = nazwa

        xml = try {
            val p = Paczka(File(intent.getStringExtra("paczka") ?: ""))
            val ref = Ref(intent.getStringExtra("plik") ?: "", intent.getStringExtra("sha") ?: "", intent.getLongExtra("rozmiar", 0))
            require(ref.rozmiar in 1..MusicXml.LIMIT) { "Plik MusicXML jest za duży albo pusty." }
            val f = p.use { Biblioteka(this).plik(it, ref, nazwa.substringAfterLast('.', "xml")) }
            MusicXml.tekst(f.readBytes())
        } catch (e: Exception) {
            toastFinish("Nie udało się otworzyć nut: ${e.message}")
            return
        }

        klucz = Szukaj.fold(tytul.ifBlank { nazwa })
        transpozycja = prefs.getInt("t:$klucz", 0)
        melodia = prefs.getBoolean("melodia", MusicXml.maAkordy(xml))
        skala = prefs.getInt("skala", 45)

        web = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.allowFileAccess = false          // assets działają mimo to (file:///android_asset)
            settings.allowContentAccess = false
            settings.blockNetworkLoads = true         // i tak bez uprawnienia do internetu
            settings.builtInZoomControls = true
            settings.displayZoomControls = false
            settings.setSupportMultipleWindows(false)
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true  // żadnych przejść
            }
            addJavascriptInterface(Most(), "LC")
            loadUrl("file:///android_asset/nuty/nuty.html")
        }

        opisT = tekst("", MR.style.TextAppearance_Material3_LabelMedium, MR.attr.colorOnSurfaceVariant).apply {
            gravity = Gravity.CENTER
            setPadding(dp(context, 8), 0, dp(context, 8), 0)
        }
        fun maly(t: String, akcja: (MaterialButton) -> Unit) = przycisk(t, "tekst", akcja).apply {
            minWidth = dp(context, 44); minimumWidth = dp(context, 44)
            setPadding(dp(context, 8), 0, dp(context, 8), 0)
        }
        widokB = maly("") { przelaczWidok() }
        grajB = maly("▶") { graj() }
        val pasek = LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(context, 4), dp(context, 2), dp(context, 4), dp(context, 2))
            addView(maly("♭ −") { zmienTranspozycje(-1) })
            addView(opisT)
            addView(maly("+ ♯") { zmienTranspozycje(1) })
            addView(widokB)
            addView(maly("A−") { zmienSkale(-6) })
            addView(maly("A+") { zmienSkale(6) })
            addView(grajB)
            addView(maly("🎚") { stop(); web.evaluateJavascript("midiGlosy()", null) }.apply { contentDescription = "Próba – nauka głosów" })
        }
        val dol = HorizontalScrollView(this).apply {
            isFillViewport = true
            setBackgroundColor(kolor(MR.attr.colorSurfaceContainer))
            addView(pasek)
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(web, LinearLayout.LayoutParams(-1, 0, 1f))
            addView(dol, LinearLayout.LayoutParams(-1, -2))
        })
        odswiezPasek()
    }

    /** Most do strony z nutami: dane i ustawienia w jedną stronę, wyniki w drugą. */
    inner class Most {
        @JavascriptInterface fun xml(): String = this@NutyXmlActivity.xml

        @JavascriptInterface fun opcje(): String = JSONObject()
            .put("transpozycja", transpozycja).put("melodia", melodia).put("skala", skala)
            .put("polskie", Ustawienia.polskieAkordy(this@NutyXmlActivity)).toString()

        @JavascriptInterface fun narysowano(strony: Int, akordy: Int, pieciolinie: Int) {}

        @JavascriptInterface fun blad(e: String) = runOnUiThread {
            Toast.makeText(this@NutyXmlActivity, "Nie udało się narysować nut ($e).", Toast.LENGTH_LONG).show()
        }

        @JavascriptInterface fun midi(b64: String) {
            val dane = runCatching { Base64.decode(b64, Base64.DEFAULT) }.getOrNull() ?: return
            val f = File(cacheDir, "nuty_xml.mid").apply { writeBytes(dane) }
            runOnUiThread { start(f) }
        }

        /** MIDI wszystkich głosów (z bieżącą transpozycją) – do okna Próba. */
        @JavascriptInterface fun glosy(b64: String) {
            val dane = runCatching { Base64.decode(b64, Base64.DEFAULT) }.getOrNull() ?: return
            val f = File(cacheDir, "nuty_xml_glosy.mid").apply { writeBytes(dane) }
            runOnUiThread {
                ProbaActivity.zPliku(this@NutyXmlActivity, f, intent.getStringExtra("nazwa") ?: "", intent.getStringExtra("tytul") ?: "")
            }
        }
    }

    private fun zmienTranspozycje(d: Int) {
        transpozycja = (transpozycja + d).coerceIn(-6, 6)
        prefs.edit().putInt("t:$klucz", transpozycja).apply()
        przerysuj()
    }

    private fun zmienSkale(d: Int) {
        skala = (skala + d).coerceIn(21, 87)
        prefs.edit().putInt("skala", skala).apply()
        przerysuj()
    }

    private fun przelaczWidok() {
        melodia = !melodia
        prefs.edit().putBoolean("melodia", melodia).apply()
        przerysuj()
    }

    private fun przerysuj() {
        stop()
        odswiezPasek()
        web.evaluateJavascript("rysuj()", null)
    }

    private fun odswiezPasek() {
        opisT.text = MusicXml.opis(transpozycja)
        widokB.text = if (melodia) "Melodia" else "Głosy"
        widokB.contentDescription = if (melodia) "Widok: melodia z akordami. Przełącz na wszystkie głosy." else "Widok: wszystkie głosy. Przełącz na melodię z akordami."
    }

    private fun graj() {
        if (player != null) { stop(); return }
        web.evaluateJavascript("midi()", null)
    }

    private fun start(f: File) {
        stop()
        try {
            player = MediaPlayer().apply {
                setDataSource(f.absolutePath)
                setOnCompletionListener { stop() }
                prepare()
                start()
            }
            grajB.text = "■"
        } catch (e: Exception) {
            stop()
            Toast.makeText(this, "Nie udało się odtworzyć: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    private fun stop() {
        player?.runCatching { stop(); release() }
        player = null
        if (::grajB.isInitialized) grajB.text = "▶"
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "Polskie nazwy akordów (H, B)").setCheckable(true).isChecked = Ustawienia.polskieAkordy(this)
        menu.add(0, 2, 0, "Bez transpozycji")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean = when (item.itemId) {
        1 -> { Ustawienia.setPolskieAkordy(this, !item.isChecked); item.isChecked = !item.isChecked; przerysuj(); true }
        2 -> { transpozycja = 0; prefs.edit().remove("t:$klucz").apply(); przerysuj(); true }
        else -> super.onOptionsItemSelected(item)
    }

    override fun onPause() {
        stop()
        super.onPause()
    }

    override fun onDestroy() {
        if (::web.isInitialized) web.destroy()
        super.onDestroy()
    }

    companion object {
        fun otworz(ctx: Context, paczka: Paczka, nazwa: String, ref: Ref, tytul: String) {
            ctx.startActivity(Intent(ctx, NutyXmlActivity::class.java)
                .putExtra("paczka", paczka.file.absolutePath).putExtra("nazwa", nazwa).putExtra("tytul", tytul)
                .putExtra("plik", ref.plik).putExtra("sha", ref.sha256).putExtra("rozmiar", ref.rozmiar))
        }
    }
}
