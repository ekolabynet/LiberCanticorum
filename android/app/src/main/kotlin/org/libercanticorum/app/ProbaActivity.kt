// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.widget.ImageView
import android.content.Context
import android.content.Intent
import android.media.MediaPlayer
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.Base64
import android.view.Gravity
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import androidx.drawerlayout.widget.DrawerLayout
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.slider.Slider
import org.json.JSONObject
import org.libercanticorum.core.Midi
import org.libercanticorum.core.MusicXml
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Ref
import org.libercanticorum.core.Szukaj
import java.io.File
import com.google.android.material.R as MR

/**
 * Nuty i próba w jednym oknie. Na środku nuty z MusicXML (z kursorem podczas odtwarzania) albo – dla samego
 * MIDI – duże przyciski głosów; na dole odtwarzacz. Z lewej panel Głosy (mój głos, tryby, dyrygent, głośność,
 * rozdzielanie i nazwy głosów), z prawej Ustawienia (transpozycja, widok, wielkość, brzmienie, tempo, metronom).
 */
class ProbaActivity : BazaActivity() {
    private var xmlTryb = false
    private var xml = ""
    private var klucz = ""
    private var web: WebView? = null
    private lateinit var szuflady: DrawerLayout
    private lateinit var panelGlosy: LinearLayout
    private lateinit var panelUst: LinearLayout
    private var glownaGlosy: LinearLayout? = null
    private var tempoT: TextView? = null

    private var baza: Midi? = null            // MIDI z pliku albo z nut
    private var midi: Midi? = null            // po ewentualnym rozdzieleniu głosów
    private val glosnosc = HashMap<Int, Int>()
    private val suwaki = HashMap<Int, Slider>()
    private var nazwy = HashMap<Int, String>()   // zmienione rodzaje głosów (S, A, T, B, „”) dla tej pieśni
    private var rozdziel: Boolean? = null

    // ustawienia
    private var moj = ""
    private var brzmienie = ""                // "" – jak w pliku, "z:N" – zestaw, "b:N" – jedno brzmienie
    private var brzmienieMoje = -1
    private var tempo = 1.0
    private var metronom = false
    private var transpozycja = 0
    private var melodia = false
    private var skala = 45

    // odtwarzanie
    private var player: MediaPlayer? = null
    private var pauza = false
    private var nrPliku = 0
    private var wznowOd: Long? = null          // po przeliczeniu MIDI z nut – zagraj od tego miejsca
    private lateinit var grajB: MaterialButton
    private lateinit var pasek: SeekBar
    private lateinit var czasT: TextView
    private var pasekDotykany = false
    private val h = Handler(Looper.getMainLooper())
    private val odswiez = Runnable { zastosuj() }
    private val tik = object : Runnable {
        override fun run() {
            val p = player ?: return
            runCatching {
                if (!pasekDotykany) { pasek.max = p.duration.coerceAtLeast(1); pasek.progress = p.currentPosition }
                czasT.text = "${mmss(p.currentPosition)} / ${mmss(p.duration)}"
                if (p.isPlaying) web?.evaluateJavascript("kursor(${(p.currentPosition * tempo).toLong()})", null)
            }
            h.postDelayed(this, 120)
        }
    }
    private val prefs by lazy { getSharedPreferences("proba", Context.MODE_PRIVATE) }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val tytul = intent.getStringExtra("tytul") ?: ""
        val nazwa = intent.getStringExtra("nazwa") ?: ""
        title = tytul.ifBlank { nazwa.ifBlank { "Nuty" } }
        supportActionBar?.subtitle = nazwa
        klucz = Szukaj.fold(tytul.ifBlank { nazwa })
        xmlTryb = intent.getStringExtra("typ") == "xml"

        try {
            val dane = intent.getStringExtra("plik")?.let { File(it).takeIf { f -> f.parentFile == cacheDir }?.readBytes() }
                ?: Paczka(File(intent.getStringExtra("paczka") ?: "")).use { p ->
                    val ref = Ref(intent.getStringExtra("ref") ?: "", intent.getStringExtra("sha") ?: "", intent.getLongExtra("rozmiar", 0))
                    require(ref.rozmiar in 1..MusicXml.LIMIT) { "Plik jest za duży albo pusty." }
                    Biblioteka(this).plik(p, ref, nazwa.substringAfterLast('.', "bin")).readBytes()
                }
            if (xmlTryb) xml = MusicXml.tekst(dane) else baza = Midi.czytaj(dane)
        } catch (e: Exception) {
            toastFinish("Nie udało się otworzyć: ${e.message}"); return
        }

        moj = prefs.getString("moj", "") ?: ""
        brzmienie = prefs.getString("brzmienie_kod", "") ?: ""
        brzmienieMoje = prefs.getInt("brzmienie_moje", -1)
        metronom = prefs.getBoolean("metronom", false)
        transpozycja = prefs.getInt("t:$klucz", 0)
        melodia = if (xmlTryb) prefs.getBoolean("melodia", MusicXml.maAkordy(xml)) else false
        skala = prefs.getInt("skala", 45)
        nazwy = HashMap(runCatching { JSONObject(prefs.getString("nazwy:$klucz", "{}") ?: "{}").let { j -> j.keys().asSequence().associate { it.toInt() to j.getString(it) } } }.getOrDefault(emptyMap()))
        rozdziel = if (prefs.contains("roz:$klucz")) prefs.getBoolean("roz:$klucz", false) else null

        // środek: nuty albo przyciski głosów
        val srodek: View = if (xmlTryb) WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.blockNetworkLoads = true
            settings.builtInZoomControls = true
            settings.displayZoomControls = false
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true
            }
            addJavascriptInterface(Most(), "LC")
            loadUrl("file:///android_asset/nuty/nuty.html")
            web = this
        } else ScrollView(this).apply {
            val l = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
            addView(l)
            val pdf = pdfPiesni()
            if (pdf != null) nutyPdf(l, pdf)          // nuty PDF tej pieśni – na środku (bez kursora)
            else {
                glownaGlosy = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 16), dp(context, 16), dp(context, 16), dp(context, 16)) }
                l.addView(glownaGlosy)
            }
        }

        // dół: odtwarzacz
        fun ikona(t: String, opis: String, akcja: () -> Unit) = przycisk(t, "tekst") { akcja() }.apply {
            textSize = 22f; contentDescription = opis; minWidth = dp(context, 56); minimumWidth = dp(context, 56)
        }
        grajB = ikona("▶", "Graj / pauza") { grajPauza() }
        pasek = SeekBar(this).apply {
            contentDescription = "Miejsce w utworze"
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(s: SeekBar, v: Int, fromUser: Boolean) {}
                override fun onStartTrackingTouch(s: SeekBar) { pasekDotykany = true }
                override fun onStopTrackingTouch(s: SeekBar) { pasekDotykany = false; player?.seekTo(s.progress) }
            })
        }
        czasT = tekst("0:00", MR.style.TextAppearance_Material3_LabelMedium, MR.attr.colorOnSurfaceVariant)
        val dol = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(kolor(MR.attr.colorSurfaceContainer))
            setPadding(dp(context, 8), 0, dp(context, 8), dp(context, 4))
            addView(LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL; addView(pasek, LinearLayout.LayoutParams(0, -2, 1f)); addView(czasT) })
            addView(LinearLayout(context).apply {
                gravity = Gravity.CENTER
                addView(ikona("🎚", "Panel głosów") { szuflady.openDrawer(Gravity.START) })
                addView(ikona("⏮", "Na początek") { naPoczatek() })
                addView(grajB)
                addView(ikona("⏹", "Stop") { stop() })
                addView(ikona("⚙", "Ustawienia") { szuflady.openDrawer(Gravity.END) })
            })
        }
        val tresc = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(srodek, LinearLayout.LayoutParams(-1, 0, 1f))
            addView(dol, LinearLayout.LayoutParams(-1, -2))
        }

        // panele boczne
        val szer = (resources.displayMetrics.widthPixels * 0.86).toInt().coerceAtMost(dp(this, 380))
        fun panel(): Pair<ScrollView, LinearLayout> {
            val l = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 24)) }
            return ScrollView(this).apply { setBackgroundColor(kolor(MR.attr.colorSurfaceContainerLow)); addView(l) } to l
        }
        val (sg, lg) = panel(); panelGlosy = lg
        val (su, lu) = panel(); panelUst = lu
        szuflady = DrawerLayout(this).apply {
            addView(tresc, DrawerLayout.LayoutParams(-1, -1))
            addView(sg, DrawerLayout.LayoutParams(szer, -1, Gravity.START))
            addView(su, DrawerLayout.LayoutParams(szer, -1, Gravity.END))
        }
        setContentView(szuflady)
        budujUstawienia()
        if (!xmlTryb) przygotujGlosy()
        else panelGlosy.addView(tekst("Przygotowuję głosy z nut…", MR.style.TextAppearance_Material3_BodyMedium, MR.attr.colorOnSurfaceVariant))
    }

    // ---------- nuty PDF (próba z pliku MIDI) ----------

    /** Plik PDF z nutami tej pieśni (z paczki), jeśli jest. */
    private fun pdfPiesni(): File? {
        val idx = intent.getIntExtra("piesn", -1)
        if (idx < 0) return null
        return runCatching {
            Paczka(File(intent.getStringExtra("paczka") ?: "")).use { p ->
                p.songs.firstOrNull { it.index == idx }?.nuty()?.firstOrNull()?.let { (_, ref) -> Biblioteka(this).plik(p, ref, "pdf") }
            }
        }.getOrNull()
    }

    /** Strony PDF jedna pod drugą, na szerokość ekranu (w tle; najwyżej 12 stron). */
    private fun nutyPdf(l: LinearLayout, f: File) {
        val szer = resources.displayMetrics.widthPixels.coerceIn(480, 1600)
        Thread {
            runCatching {
                ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
                    PdfRenderer(fd).use { r ->
                        for (i in 0 until minOf(r.pageCount, 12)) {
                            val bmp = r.openPage(i).use { s ->
                                val w = szer; val hgt = (w.toLong() * s.height / s.width.coerceAtLeast(1)).toInt().coerceIn(1, w * 3)
                                Bitmap.createBitmap(w, hgt, Bitmap.Config.ARGB_8888).also { b ->
                                    b.eraseColor(Color.WHITE); s.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                                }
                            }
                            runOnUiThread {
                                if (!isDestroyed) l.addView(ImageView(this).apply {
                                    setImageBitmap(bmp); adjustViewBounds = true
                                    contentDescription = "Nuty, strona ${i + 1}"
                                }, LinearLayout.LayoutParams(-1, -2))
                            }
                        }
                    }
                }
            }.onFailure { e -> runOnUiThread { Toast.makeText(this, "Nie udało się pokazać nut PDF: ${e.message}", Toast.LENGTH_LONG).show() } }
        }.start()
    }

    // ---------- most do strony z nutami ----------

    inner class Most {
        @JavascriptInterface fun xml(): String = this@ProbaActivity.xml
        @JavascriptInterface fun opcje(): String = JSONObject()
            .put("transpozycja", transpozycja).put("melodia", melodia).put("skala", skala)
            .put("polskie", Ustawienia.polskieAkordy(this@ProbaActivity)).toString()
        @JavascriptInterface fun narysowano(strony: Int, akordy: Int, pieciolinie: Int) =
            runOnUiThread { web?.evaluateJavascript("midiGlosy()", null) }
        @JavascriptInterface fun blad(e: String) = runOnUiThread {
            Toast.makeText(this@ProbaActivity, "Nie udało się narysować nut ($e).", Toast.LENGTH_LONG).show()
        }
        @JavascriptInterface fun midi(b64: String) {}
        @JavascriptInterface fun glosy(b64: String) {
            val dane = runCatching { Base64.decode(b64, Base64.DEFAULT) }.getOrNull() ?: return
            val m = runCatching { Midi.czytaj(dane) }.getOrNull() ?: return
            runOnUiThread {
                baza = m
                przygotujGlosy()
                wznowOd?.let { od -> wznowOd = null; start(od) }
            }
        }
    }

    // ---------- głosy ----------

    private fun rodzaj(g: Midi.Glos) = nazwy[g.nr] ?: g.rodzaj
    private fun nazwa(g: Midi.Glos) = rodzaj(g).let { r -> if (r.isNotEmpty() && (nazwy.containsKey(g.nr) || g.nazwa.startsWith("Głos"))) Midi.NAZWY[r] ?: g.nazwa else g.nazwa }
    private fun etykieta(g: Midi.Glos): String {
        val e = rodzaj(g).ifEmpty { g.nazwa.take(8) }
        val takie = melodyczne().filter { rodzaj(it).ifEmpty { it.nazwa.take(8) } == e }
        return if (takie.size > 1) e + (takie.indexOf(g) + 1) else e        // dwa soprany: S1, S2
    }
    private fun kluczGlosu(g: Midi.Glos) = etykieta(g).takeIf { rodzaj(g).isNotEmpty() } ?: "#${g.nr}"
    private fun melodyczne() = midi?.glosy?.filter { it.kanal != 9 }.orEmpty()
    private fun mojGlos() = melodyczne().firstOrNull { kluczGlosu(it) == moj }

    /** Po wczytaniu MIDI albo zmianie rozdzielania: głosy, głośności, panel. */
    private fun przygotujGlosy() {
        val b = baza ?: return
        val dziel = rozdziel ?: b.doRozdzielenia()
        val nowe = if (dziel) runCatching { b.rozdzielone() }.getOrDefault(b) else b
        val zmianaUkladu = midi?.glosy?.map { it.nazwa } != nowe.glosy.map { it.nazwa }
        midi = nowe
        if (zmianaUkladu || glosnosc.isEmpty()) {
            glosnosc.clear()
            nowe.glosy.forEach { glosnosc[it.nr] = 100 }
            if (mojGlos() != null) trybMoj("glosniej")
        }
        budujGlosy()
    }

    private fun budujGlosy() {
        val m = midi ?: return
        val l = panelGlosy
        l.removeAllViews(); suwaki.clear()
        l.addView(naglowek("Głosy"))
        val b = baza
        if (b != null && (b.doRozdzielenia() || rozdziel == true)) l.addView(MaterialSwitch(this).apply {
            text = "Rozdziel głosy z pięciolinii (akordy → dwa głosy)"
            isChecked = rozdziel ?: b.doRozdzielenia()
            setOnCheckedChangeListener { _, c -> rozdziel = c; prefs.edit().putBoolean("roz:$klucz", c).apply(); glosnosc.clear(); przygotujGlosy(); zastosujZaraz() }
        })

        l.addView(naglowek("Mój głos"))
        val wiersz = LinearLayout(this)
        melodyczne().forEach { g ->
            val k = kluczGlosu(g)
            wiersz.addView(przycisk((if (k == moj) "✓ " else "") + etykieta(g), if (k == moj) "wypelniony" else "obrys") { wybierzMoj(k) }
                .apply { contentDescription = "Mój głos: ${nazwa(g)}" },
                LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(this@ProbaActivity, 4) })
        }
        l.addView(HorizontalScrollView(this).apply { addView(wiersz) })
        val tryby = GridLayout(this).apply { columnCount = 2 }
        listOf("Mój głośniej" to "glosniej", "Tylko mój" to "tylko", "Bez mojego" to "bez", "Wszystkie równo" to "wszystkie").forEach { (t, k) ->
            tryby.addView(przycisk(t, "tonalny") {
                if (k != "wszystkie" && mojGlos() == null) Toast.makeText(this, "Najpierw wybierz swój głos.", Toast.LENGTH_SHORT).show()
                else { trybMoj(k); pokazSuwaki(); zastosujZaraz() }
            }, komorka())
        }
        l.addView(tryby)

        l.addView(naglowek("Dyrygent – jeden głos"))
        l.addView(dyrygent(56))

        l.addView(naglowek("Głośność i nazwy głosów"))
        m.glosy.forEach { g ->
            l.addView(LinearLayout(this).apply {
                gravity = Gravity.CENTER_VERTICAL
                addView(tekst(nazwa(g), MR.style.TextAppearance_Material3_BodyMedium), LinearLayout.LayoutParams(0, -2, 1f))
                if (g.kanal != 9) addView(przycisk("Nazwa…", "tekst") { zmienNazwe(g) }.apply { contentDescription = "Zmień nazwę: ${nazwa(g)}" })
            })
            val s = Slider(this).apply {
                valueFrom = 0f; valueTo = 127f; stepSize = 1f; value = (glosnosc[g.nr] ?: 100).toFloat()
                contentDescription = "Głośność: ${nazwa(g)}"
                addOnChangeListener { _, v, fromUser -> if (fromUser) { glosnosc[g.nr] = v.toInt(); zastosujPozniej() } }
            }
            suwaki[g.nr] = s
            l.addView(s)
        }

        // bez nut – na środku duże przyciski głosów
        glownaGlosy?.let { gl ->
            gl.removeAllViews()
            gl.addView(tekst(m.glosy.joinToString(" · ") { nazwa(it) }, MR.style.TextAppearance_Material3_TitleMedium))
            gl.addView(tekst("Jeden głos – dotknij. Więcej: panel 🎚 z lewej, ustawienia ⚙ z prawej.",
                MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant).apply { setPadding(0, dp(context, 4), 0, dp(context, 12)) })
            gl.addView(dyrygent(96))
        }
    }

    private fun komorka() = GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED, 1f), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
        width = 0; setMargins(dp(this@ProbaActivity, 3), dp(this@ProbaActivity, 3), dp(this@ProbaActivity, 3), dp(this@ProbaActivity, 3))
    }

    private fun dyrygent(wys: Int): GridLayout {
        val g = GridLayout(this).apply { columnCount = 3 }
        (melodyczne().map { etykieta(it) to it.nr } + ("Wszystkie" to -1)).forEach { (t, nr) ->
            g.addView(przycisk(t, "wypelniony") {
                midi?.glosy?.forEach { v -> glosnosc[v.nr] = if (nr < 0 || v.nr == nr || v.kanal == 9) 100 else 0 }
                pokazSuwaki()
                if (player == null) graj() else zastosujZaraz()
            }.apply {
                textSize = 22f; minHeight = dp(this@ProbaActivity, wys)
                contentDescription = if (nr < 0) "Wszystkie głosy" else "Tylko ${midi?.glosy?.getOrNull(nr)?.let { nazwa(it) } ?: t}"
            }, komorka())
        }
        return g
    }

    private fun zmienNazwe(g: Midi.Glos) {
        val opcje = listOf("Sopran" to "S", "Alt" to "A", "Tenor" to "T", "Bas" to "B", "Inny (bez nazwy)" to "", "Jak w pliku" to null)
        MaterialAlertDialogBuilder(this).setTitle("Głos: ${nazwa(g)}")
            .setItems(opcje.map { it.first }.toTypedArray()) { _, i ->
                val r = opcje[i].second
                if (r == null) nazwy.remove(g.nr) else nazwy[g.nr] = r
                prefs.edit().putString("nazwy:$klucz", JSONObject(nazwy.mapKeys { it.key.toString() } as Map<*, *>).toString()).apply()
                budujGlosy(); zastosujZaraz()
            }.show()
    }

    private fun wybierzMoj(k: String) {
        moj = k
        prefs.edit().putString("moj", k).apply()
        trybMoj("glosniej")
        budujGlosy(); zastosujZaraz()
    }

    private fun trybMoj(tryb: String) {
        val m = mojGlos()?.nr
        midi?.glosy?.forEach { g ->
            glosnosc[g.nr] = when {
                g.kanal == 9 -> 100
                tryb == "wszystkie" || m == null -> 100
                tryb == "glosniej" -> if (g.nr == m) 127 else 45
                tryb == "tylko" -> if (g.nr == m) 110 else 0
                else -> if (g.nr == m) 0 else 100
            }
        }
    }

    private fun pokazSuwaki() = suwaki.forEach { (nr, s) -> s.value = (glosnosc[nr] ?: 100).toFloat() }

    // ---------- ustawienia (panel z prawej) ----------

    private fun budujUstawienia() {
        val l = panelUst
        l.removeAllViews()
        if (xmlTryb) {
            l.addView(naglowek("Transpozycja"))
            l.addView(LinearLayout(this).apply {
                gravity = Gravity.CENTER_VERTICAL
                addView(przycisk("♭ −", "tonalny") { zmienTranspozycje(-1) })
                addView(tekst(MusicXml.opis(transpozycja), MR.style.TextAppearance_Material3_BodyLarge).apply { gravity = Gravity.CENTER }, LinearLayout.LayoutParams(0, -2, 1f))
                addView(przycisk("+ ♯", "tonalny") { zmienTranspozycje(1) })
            })
            l.addView(naglowek("Nuty"))
            l.addView(MaterialSwitch(this).apply {
                text = "Sama melodia z akordami i zwrotkami"; isChecked = melodia
                setOnCheckedChangeListener { _, c -> melodia = c; prefs.edit().putBoolean("melodia", c).apply(); przerysuj() }
            })
            l.addView(MaterialSwitch(this).apply {
                text = "Polskie nazwy akordów (H, B)"; isChecked = Ustawienia.polskieAkordy(context)
                setOnCheckedChangeListener { _, c -> Ustawienia.setPolskieAkordy(context, c); przerysuj() }
            })
            l.addView(LinearLayout(this).apply {
                gravity = Gravity.CENTER_VERTICAL
                addView(tekst("Wielkość nut", MR.style.TextAppearance_Material3_BodyMedium), LinearLayout.LayoutParams(0, -2, 1f))
                addView(przycisk("A−", "tonalny") { skala = (skala - 6).coerceIn(21, 87); prefs.edit().putInt("skala", skala).apply(); przerysuj() })
                addView(przycisk("A+", "tonalny") { skala = (skala + 6).coerceIn(21, 87); prefs.edit().putInt("skala", skala).apply(); przerysuj() })
            })
        }
        l.addView(naglowek("Brzmienie"))
        l.addView(przycisk("🎼  " + opisBrzmienia(), "obrys") { wybierzBrzmienie() })
        l.addView(przycisk("🎤  Mój głos: " + if (brzmienieMoje < 0) "to samo" else nazwaBrzm(brzmienieMoje), "obrys") { wybierzBrzmienieMoje() })
        l.addView(tekst("Brzmienia wbudowane w telefon (General MIDI).", MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
        l.addView(naglowek("Tempo: ${(tempo * 100).toInt()}%").also { tempoT = it })
        l.addView(Slider(this).apply {
            valueFrom = 50f; valueTo = 150f; stepSize = 5f; value = (tempo * 100).toFloat()
            contentDescription = "Tempo w procentach"
            addOnChangeListener { _, v, fromUser -> if (fromUser) zmienTempo(v / 100.0) }
        })
        l.addView(MaterialSwitch(this).apply {
            text = "Metronom (perkusja)"; isChecked = metronom
            setOnCheckedChangeListener { _, c -> metronom = c; prefs.edit().putBoolean("metronom", c).apply(); zastosujZaraz() }
        })
    }

    private fun nazwaBrzm(p: Int) = Midi.BRZMIENIA.firstOrNull { it.second == p }?.first ?: "nr $p"
    private fun opisBrzmienia(): String = when {
        brzmienie.startsWith("z:") -> Midi.ZESTAWY.getOrNull(brzmienie.drop(2).toIntOrNull() ?: -1)?.first ?: "Jak w pliku"
        brzmienie.startsWith("b:") -> nazwaBrzm(brzmienie.drop(2).toIntOrNull() ?: 0)
        else -> "Jak w pliku"
    }

    private fun wybierzBrzmienie() {
        val lista = Midi.ZESTAWY.mapIndexed { i, z -> z.first to "z:$i" } +
            Midi.BRZMIENIA.map { (n, p) -> (if (p < 0) n else "$n (wszystkie głosy)") to (if (p < 0) "" else "b:$p") }
        MaterialAlertDialogBuilder(this).setTitle("Brzmienie")
            .setSingleChoiceItems(lista.map { it.first }.toTypedArray(), lista.indexOfFirst { it.second == brzmienie }.coerceAtLeast(0)) { d, i ->
                brzmienie = lista[i].second; prefs.edit().putString("brzmienie_kod", brzmienie).apply()
                d.dismiss(); budujUstawienia(); zastosujZaraz()
            }.setNegativeButton("Anuluj", null).show()
    }

    private fun wybierzBrzmienieMoje() {
        val lista = listOf("To samo" to -1) + Midi.BRZMIENIA.drop(1)
        MaterialAlertDialogBuilder(this).setTitle("Brzmienie mojego głosu")
            .setSingleChoiceItems(lista.map { it.first }.toTypedArray(), lista.indexOfFirst { it.second == brzmienieMoje }.coerceAtLeast(0)) { d, i ->
                brzmienieMoje = lista[i].second; prefs.edit().putInt("brzmienie_moje", brzmienieMoje).apply()
                d.dismiss(); budujUstawienia(); zastosujZaraz()
            }.setNegativeButton("Anuluj", null).show()
    }

    private fun zmienTranspozycje(d: Int) {
        transpozycja = (transpozycja + d).coerceIn(-6, 6)
        prefs.edit().putInt("t:$klucz", transpozycja).apply()
        budujUstawienia()
        przerysuj()
    }

    /** Nuty na nowo (transpozycja, widok, wielkość); MIDI głosów przychodzi potem samo (narysowano → midiGlosy). */
    private fun przerysuj() {
        val p = player
        wznowOd = if (p != null && p.isPlaying) runCatching { p.currentPosition.toLong() }.getOrNull() else null
        zwolnij()
        web?.evaluateJavascript("rysuj()", null)
    }

    private fun zmienTempo(t: Double) {
        val p = player
        val pos = p?.runCatching { currentPosition.toLong() }?.getOrNull()
        val stare = tempo
        tempo = t
        tempoT?.text = "Tempo: ${(tempo * 100).toInt()}%"
        if (p != null && pos != null) { h.removeCallbacks(odswiez); h.postDelayed({ zastosuj((pos * stare / tempo).toLong()) }, 300) }
    }

    // ---------- odtwarzanie ----------

    private fun ustaw(): Midi.Ustaw {
        val zestaw = if (brzmienie.startsWith("z:")) Midi.ZESTAWY.getOrNull(brzmienie.drop(2).toIntOrNull() ?: -1)?.second else null
        val naGlos = HashMap<Int, Int>()
        if (zestaw != null) melodyczne().forEach { g ->
            naGlos[g.nr] = when (rodzaj(g)) { "S" -> zestaw[0]; "A" -> zestaw[1]; "T" -> zestaw[2]; "B" -> zestaw[3]; else -> zestaw[0] }
        }
        return Midi.Ustaw(
            glosnosc = HashMap(glosnosc),
            brzmienie = if (brzmienie.startsWith("b:")) brzmienie.drop(2).toIntOrNull() else null,
            brzmieniaGlosow = naGlos,
            brzmienieMoje = mojGlos()?.let { g -> brzmienieMoje.takeIf { it >= 0 }?.let { g.nr to it } },
            tempo = tempo, metronom = metronom,
        )
    }

    private fun plik(): File? {
        val m = midi ?: return null
        nrPliku = 1 - nrPliku
        return File(cacheDir, "proba_$nrPliku.mid").apply { writeBytes(m.zapisz(ustaw())) }
    }

    private fun zastosujPozniej() { h.removeCallbacks(odswiez); h.postDelayed(odswiez, 350) }
    private fun zastosujZaraz() { h.removeCallbacks(odswiez); zastosuj() }

    /** Nowe ustawienia słychać od razu: jeśli gra – gra dalej od tego samego miejsca. */
    private fun zastosuj(od: Long? = null) {
        val p = player ?: return
        val pos = od ?: runCatching { p.currentPosition.toLong() }.getOrDefault(0L)
        if (pauza) { zwolnij(); wznowOd = null; pauzaOd = pos; return }
        start(pos)
    }

    private var pauzaOd = 0L

    private fun grajPauza() {
        val p = player
        when {
            p != null && p.isPlaying -> { p.pause(); pauza = true; grajB.text = "▶" }
            p != null && pauza -> { p.start(); pauza = false; grajB.text = "⏸" }
            else -> graj()
        }
    }

    private fun graj() {
        if (midi == null) { Toast.makeText(this, "Głosy jeszcze się przygotowują…", Toast.LENGTH_SHORT).show(); return }
        start(pauzaOd.also { pauzaOd = 0 })
    }

    private fun start(odMs: Long) {
        zwolnij()
        val f = plik() ?: return
        try {
            player = MediaPlayer().apply {
                setDataSource(f.absolutePath)
                setOnCompletionListener { stop() }
                prepare()
                if (odMs > 0) seekTo(odMs.toInt())
                start()
            }
            pauza = false; pauzaOd = 0
            grajB.text = "⏸"
            h.removeCallbacks(tik); h.post(tik)
        } catch (e: Exception) {
            stop()
            Toast.makeText(this, "Nie udało się odtworzyć: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    private fun naPoczatek() {
        val p = player
        if (p != null) { p.seekTo(0); web?.evaluateJavascript("kursor(0)", null) } else pauzaOd = 0
        web?.evaluateJavascript("window.scrollTo(0,0)", null)
    }

    /** Zwalnia odtwarzacz (bez zmiany przycisków). */
    private fun zwolnij() {
        player?.runCatching { stop(); release() }
        player = null
        h.removeCallbacks(tik)
    }

    private fun stop() {
        zwolnij()
        pauza = false; pauzaOd = 0
        if (::grajB.isInitialized) grajB.text = "▶"
        web?.evaluateJavascript("kursor(-1)", null)
    }

    private fun mmss(ms: Int) = "%d:%02d".format(ms / 60000, ms / 1000 % 60)

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menu.add(0, 1, 0, "Głosy").setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
        menu.add(0, 2, 1, "Ustawienia").setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean = when (item.itemId) {
        1 -> { szuflady.openDrawer(Gravity.START); true }
        2 -> { szuflady.openDrawer(Gravity.END); true }
        else -> super.onOptionsItemSelected(item)
    }

    override fun onPause() {
        player?.let { if (it.isPlaying) { it.pause(); pauza = true; grajB.text = "▶" } }
        super.onPause()
    }

    override fun onDestroy() {
        h.removeCallbacksAndMessages(null)
        zwolnij()
        web?.destroy()
        super.onDestroy()
    }

    companion object {
        /** Nuty z MusicXML (z odtwarzaniem, głosami i kursorem). */
        fun nuty(ctx: Context, p: Paczka, nazwa: String, ref: Ref, tytul: String) = ctx.startActivity(
            Intent(ctx, ProbaActivity::class.java).putExtra("typ", "xml").putExtra("paczka", p.file.absolutePath).putExtra("ref", ref.plik)
                .putExtra("sha", ref.sha256).putExtra("rozmiar", ref.rozmiar).putExtra("nazwa", nazwa).putExtra("tytul", tytul))

        /** Próba z samego pliku MIDI. */
        fun zPaczki(ctx: Context, p: Paczka, ref: Ref, nazwa: String, tytul: String, piesn: Int = -1) = ctx.startActivity(
            Intent(ctx, ProbaActivity::class.java).putExtra("typ", "midi").putExtra("paczka", p.file.absolutePath).putExtra("ref", ref.plik)
                .putExtra("sha", ref.sha256).putExtra("rozmiar", ref.rozmiar).putExtra("nazwa", nazwa).putExtra("tytul", tytul)
                .putExtra("piesn", piesn))
    }
}
