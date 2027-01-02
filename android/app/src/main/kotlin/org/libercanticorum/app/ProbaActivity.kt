// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.widget.ImageView
import android.content.Context
import android.content.res.ColorStateList
import androidx.core.graphics.ColorUtils
import com.google.android.material.button.MaterialButtonToggleGroup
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
    /** Klucz pliku nut (suma kontrolna): nazwy i podział głosów zapamiętane dla tego pliku, nie dla tytułu. */
    private var kluczPliku = ""
    private var web: WebView? = null
    private lateinit var szuflady: DrawerLayout
    private lateinit var panelGlosy: LinearLayout
    private lateinit var panelUst: LinearLayout
    private var glownaGlosy: LinearLayout? = null
    private var tempoT: TextView? = null
    // zakładka „Utwór” i pełny ekran
    private var utworWidoczny = false
    private var utworView: View? = null
    private lateinit var srodekView: View
    private lateinit var gora: View
    private lateinit var pasekTrybuView: View
    private lateinit var dolView: View
    private var pelny = false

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
    private var tryb = "chorzysta"            // organista, chorzysta, dyrygent – trzy rozłączne widoki
    private var widok = "calosc"              // linia (melodia ze zwrotkami i akordami) albo calosc
    private var akordyAuto = true
    private var ui = 1f                       // wielkość przycisków (0,8–1,5)
    private lateinit var pasekTrybu: LinearLayout
    private var dyrAktywny = -1               // dyrygent: który głos sam (−1 – SATB)
    private var miary: List<Long> = emptyList()      // początki taktów (ms, tempo z pliku)
    private var repetycje: List<Long> = emptyList()  // początki fragmentów powtarzanych
    private var petla = false
    private var skokN = 4
    private lateinit var skoki: LinearLayout
    private var akordyT: TextView? = null            // organista, samo MIDI: akordy takt po takcie
    private val zakladki = ArrayList<MaterialButton>()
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
        supportActionBar?.subtitle = if (intent.getIntExtra("zz", -1) >= 0)
            "${intent.getIntExtra("zpoz", 0) + 1}/${intent.getIntExtra("zile", 0)}" + intent.getStringExtra("zczesc")?.ifBlank { null }?.let { " · $it" }.orEmpty()
        else nazwa
        klucz = Szukaj.fold(tytul.ifBlank { nazwa })
        kluczPliku = (intent.getStringExtra("sha") ?: "").ifBlank { (intent.getStringExtra("paczka") ?: "") + "/" + (intent.getStringExtra("ref") ?: nazwa) }
        xmlTryb = intent.getStringExtra("typ") == "xml"

        try {
            val dane = intent.getStringExtra("plik")?.let { File(it).takeIf { f -> f.parentFile == cacheDir }?.readBytes() }
                ?: Paczka(File(intent.getStringExtra("paczka") ?: "")).use { p ->
                    val ref = Ref(intent.getStringExtra("ref") ?: "", intent.getStringExtra("sha") ?: "", intent.getLongExtra("rozmiar", 0))
                    require(ref.rozmiar in 1..MusicXml.LIMIT) { "Plik jest za duży albo pusty." }
                    Biblioteka(this).plik(p, ref, nazwa.substringAfterLast('.', "bin")).readBytes()
                }
            if (xmlTryb) xml = MusicXml.tekst(dane) else baza = Midi.czytaj(dane)
            if (xmlTryb) intent.getStringExtra("sha")?.takeIf { it.isNotBlank() && Aranzacje.ukladZPamieci(this, null, Ref("", it, 0)) == "?" }?.let { sha ->
                val tekstXml = xml
                Thread { runCatching { Aranzacje.zapamietajUklad(this, sha, MusicXml.uklad(tekstXml)) } }.start()
            }
        } catch (e: Exception) {
            toastFinish("Nie udało się otworzyć: ${e.message}"); return
        }

        intent.getStringExtra("paczka")?.let { p -> intent.getIntExtra("piesn", -1).takeIf { it >= 0 }?.let { Ostatnie.dodaj(this, File(p), it, tytul.ifBlank { nazwa }) } }
        moj = prefs.getString("moj", "") ?: ""
        brzmienie = prefs.getString("brzmienie_kod", "b:0") ?: "b:0"      // domyślnie fortepian
        brzmienieMoje = prefs.getInt("brzmienie_moje", -1)
        metronom = prefs.getBoolean("metronom", false)
        transpozycja = prefs.getInt("t:$klucz", 0)
        tryb = prefs.getString("tryb", "chorzysta") ?: "chorzysta"
        widok = prefs.getString("widok:$tryb", if (tryb == "organista") "linia" else "calosc") ?: "calosc"
        akordyAuto = prefs.getBoolean("akordy_auto", true)
        ui = prefs.getFloat("ui", 1f).coerceIn(0.8f, 1.5f)
        petla = prefs.getBoolean("petla", false)
        skokN = prefs.getInt("skok", 4).coerceIn(1, 16)
        skala = prefs.getInt("skala", 45)
        nazwy = HashMap(runCatching { JSONObject(prefs.getString("nazwy:$kluczPliku", "{}") ?: "{}").let { j -> j.keys().asSequence().associate { it.toInt() to j.getString(it) } } }.getOrDefault(emptyMap()))
        rozdziel = if (prefs.contains("roz:$kluczPliku")) prefs.getBoolean("roz:$kluczPliku", false) else null
        if (xmlTryb) runCatching {
            val p = intent.getStringExtra("paczka") ?: return@runCatching
            Aranzacje.uzyta(this, Aranzacje.A(File(p), intent.getIntExtra("piesn", -1), tytul, nazwa,
                Ref(intent.getStringExtra("ref") ?: "", intent.getStringExtra("sha") ?: "", 0), "", ""))
        }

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
            akordyT = TextView(context).apply {
                typeface = android.graphics.Typeface.MONOSPACE; textSize = 16f * ui; setTextIsSelectable(true)
                setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 12))
                setTextColor(kolor(MR.attr.colorOnSurface)); visibility = View.GONE
            }
            l.addView(akordyT)
            val pdf = pdfPiesni()
            if (pdf != null) nutyPdf(l, pdf)          // nuty PDF tej pieśni – na środku (bez kursora); okrągły przycisk PDF w rogu
            else {
                glownaGlosy = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 16), dp(context, 16), dp(context, 16), dp(context, 16)) }
                l.addView(glownaGlosy)
            }
        }

        // dół: odtwarzacz
        fun ikona(ik: Int, opis: String, akcja: () -> Unit) = przycisk("", "tekst") { akcja() }.apply {
            contentDescription = opis; minWidth = dp(context, (56 * ui).toInt()); minimumWidth = minWidth
            setIconResource(ik); iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START; iconPadding = 0
            iconSize = dp(context, (24 * ui).toInt()); iconTint = ColorStateList.valueOf(kolor(MR.attr.colorOnSurface))
        }
        grajB = ikona(R.drawable.fa_play, "Graj / pauza") { grajPauza() }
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
            skoki = LinearLayout(context).apply { gravity = Gravity.CENTER }
            addView(HorizontalScrollView(context).apply { isFillViewport = true; addView(skoki) }, LinearLayout.LayoutParams(-1, -2))
            addView(LinearLayout(context).apply {
                gravity = Gravity.CENTER
                addView(ikona(R.drawable.fa_sliders, "Panel głosów") { szuflady.openDrawer(Gravity.START) })
                addView(ikona(R.drawable.fa_backward_step, "Na początek") { naPoczatek() })
                addView(grajB)
                addView(ikona(R.drawable.fa_stop, "Stop") { stop() })
                addView(ikona(R.drawable.fa_gear, "Ustawienia") { szuflady.openDrawer(Gravity.END) })
            })
        }
        // góra: trzy widoki w jednym oknie
        val widoki = listOf("utwor" to "📄 Utwór", "organista" to "🎹 Organista", "chorzysta" to "🎤 Chórzysta", "dyrygent" to "🎼 Dyrygent")
        val przelacznik = MaterialButtonToggleGroup(this).apply {
            isSingleSelection = true; isSelectionRequired = true
            setPadding(dp(context, 8), dp(context, 4), dp(context, 8), dp(context, 4))
            widoki.forEachIndexed { i, (k, t) ->
                val b = przycisk(t, "obrys") {}.apply { id = 1000 + i; textSize = 12f * ui; tag = k; isAllCaps = false; setPadding(dp(context, 2), 0, dp(context, 2), 0) }
                zakladki += b
                addView(b, LinearLayout.LayoutParams(0, -2, 1f))
            }
            check(1000 + widoki.indexOfFirst { it.first == tryb }.coerceAtLeast(0))
            addOnButtonCheckedListener { _, id, zaznaczony ->
                if (zaznaczony) { val k = widoki[id - 1000].first; if (k == "utwor") pokazUtwor(true) else { pokazUtwor(false); zmienTryb(k) } }
                kolorujZakladki()
            }
        }
        pasekTrybu = LinearLayout(this).apply { gravity = Gravity.CENTER; setPadding(dp(context, 8), dp(context, 6), dp(context, 8), dp(context, 6)) }
        srodekView = srodek; gora = przelacznik; dolView = dol
        pasekTrybuView = HorizontalScrollView(this).apply { isFillViewport = true; setBackgroundColor(kolor(MR.attr.colorSurfaceContainerLow)); addView(pasekTrybu) }
        val ramka = FrameLayout(this).apply { addView(srodek, FrameLayout.LayoutParams(-1, -1)) }
        if (pdfRef != null) ramka.addView(okragly("", "Nuty PDF w przeglądarce PDF – przewijanie i powiększanie", ikona = R.drawable.fa_file_pdf) { pdfWInnej() },
            FrameLayout.LayoutParams(-2, -2, Gravity.END or Gravity.BOTTOM).apply { setMargins(0, 0, dp(this@ProbaActivity, 14), dp(this@ProbaActivity, 14)) })
        val tresc = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(przelacznik, LinearLayout.LayoutParams(-1, -2))
            addView(ramka, LinearLayout.LayoutParams(-1, 0, 1f))
            addView(pasekTrybuView, LinearLayout.LayoutParams(-1, -2))
            addView(dol, LinearLayout.LayoutParams(-1, -2))
        }
        // nuty PDF (bez strony WWW): podwójne dotknięcie – pełny ekran, przesunięcia – jak w nutach MusicXML
        if (srodek is ScrollView) {
            val gesty = android.view.GestureDetector(this, object : android.view.GestureDetector.SimpleOnGestureListener() {
                override fun onDoubleTap(e: android.view.MotionEvent): Boolean { przelaczPelny(); return true }
                override fun onFling(e1: android.view.MotionEvent?, e2: android.view.MotionEvent, vx: Float, vy: Float): Boolean {
                    val a = e1 ?: return false
                    val dx = e2.x - a.x; val dy = e2.y - a.y
                    if (kotlin.math.abs(dx) > dp(this@ProbaActivity, 90) && kotlin.math.abs(dx) > 2.2f * kotlin.math.abs(dy)) { gest(if (dx < 0) "lewo" else "prawo"); return true }
                    return false
                }
            })
            srodek.setOnTouchListener { _, e -> gesty.onTouchEvent(e); false }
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
        kolorujZakladki()
        if (przeniesPelny) { przeniesPelny = false; szuflady.post { przelaczPelny(true) } }
        budujUstawienia()
        budujPasek()
        budujSkoki()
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
                p.songs.firstOrNull { it.index == idx }?.nuty()?.firstOrNull()?.let { nr -> pdfRef = nr; Biblioteka(this).plik(p, nr.second, "pdf") }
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
            .put("transpozycja", transpozycja).put("widok", widok).put("akordy", akordyAuto && tryb == "organista").put("skala", skala)
            .put("polskie", Ustawienia.polskieAkordy(this@ProbaActivity)).toString()
        @JavascriptInterface fun narysowano(strony: Int, akordy: Int, pieciolinie: Int) =
            runOnUiThread { web?.evaluateJavascript("midiGlosy(); takty()", null) }
        @JavascriptInterface fun takty(json: String) {
            val j = runCatching { JSONObject(json) }.getOrNull() ?: return
            fun lista(n: String) = j.optJSONArray(n)?.let { a -> (0 until a.length()).map { a.getLong(it) } } ?: emptyList()
            val m = lista("miary"); val r = lista("repetycje")
            runOnUiThread { miary = m; repetycje = r; budujSkoki() }
        }
        @JavascriptInterface fun blad(e: String) = runOnUiThread {
            Toast.makeText(this@ProbaActivity, "Nie udało się narysować nut ($e).", Toast.LENGTH_LONG).show()
        }
        @JavascriptInterface fun midi(b64: String) {}
        @JavascriptInterface fun gest(g: String) = runOnUiThread { this@ProbaActivity.gest(g) }
        /** Symbole akordów jako głos „Akordy”: [{od, do, nuty}] w ms – dołączane do MIDI głosów. */
        @Volatile var akordy: List<Triple<Long, Long, List<Int>>> = emptyList()
        @JavascriptInterface fun akordy(json: String) {
            akordy = runCatching {
                val a = org.json.JSONArray(json)
                (0 until a.length()).map { a.getJSONObject(it) }.map { o ->
                    val n = o.getJSONArray("nuty"); Triple(o.getLong("od"), o.getLong("do"), (0 until n.length()).map { n.getInt(it) })
                }
            }.getOrDefault(emptyList())
        }
        @JavascriptInterface fun glosy(b64: String) {
            val dane = runCatching { Base64.decode(b64, Base64.DEFAULT) }.getOrNull() ?: return
            val m = runCatching { Midi.czytaj(dane).zAkordami(akordy) }.getOrNull() ?: return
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
        if (!xmlTryb) { miary = runCatching { b.miaryMs() }.getOrDefault(emptyList()); budujSkoki(); odswiezAkordy() }
        val zmianaUkladu = midi?.glosy?.map { it.nazwa } != nowe.glosy.map { it.nazwa }
        midi = nowe
        if (zmianaUkladu || glosnosc.isEmpty()) {
            glosnosc.clear()
            nowe.glosy.forEach { glosnosc[it.nr] = 100 }
            if (tryb == "chorzysta" && mojGlos() != null) trybMoj("glosniej")
        }
        budujGlosy()
    }

    private fun budujGlosy() {
        val m = midi ?: return
        val l = panelGlosy
        l.removeAllViews(); suwaki.clear()
        l.addView(naglowek(when (tryb) { "organista" -> "Głosy – organista"; "dyrygent" -> "Głosy – dyrygent"; else -> "Głosy – chórzysta" }))
        if (tryb == "chorzysta") {
            l.addView(naglowek("Mój głos"))
            val wiersz = LinearLayout(this)
            melodyczne().filter { rodzaj(it) != "K" }.forEach { g ->
                val k = kluczGlosu(g)
                wiersz.addView(okragly(etykieta(g), "Mój głos: ${nazwa(g)}", k == moj, nazwa(g).lowercase()) { wybierzMoj(k) })
            }
            l.addView(HorizontalScrollView(this).apply { addView(wiersz) })
        }
        val b = baza
        if (b != null && (b.doRozdzielenia() || rozdziel == true)) l.addView(MaterialSwitch(this).apply {
            text = "Rozdziel dwa głosy z jednej pięciolinii (dwudźwięki → dwa głosy)"
            isChecked = rozdziel ?: b.doRozdzielenia()
            setOnCheckedChangeListener { _, c -> rozdziel = c; prefs.edit().putBoolean("roz:$kluczPliku", c).apply(); glosnosc.clear(); przygotujGlosy(); zastosujZaraz() }
        })
        l.addView(naglowek("Głośność i nazwy głosów"))
        m.glosy.forEach { g ->
            l.addView(LinearLayout(this).apply {
                gravity = Gravity.CENTER_VERTICAL
                addView(tekst(nazwa(g), MR.style.TextAppearance_Material3_BodyMedium), LinearLayout.LayoutParams(0, -2, 1f))
                if (g.kanal != 9) addView(przycisk("Nazwa…", "tekst") { zmienNazwe(g) }.apply { contentDescription = "Zmień nazwę: ${nazwa(g)}" })
            })
            val sl = Slider(this).apply {
                valueFrom = 0f; valueTo = 127f; stepSize = 1f; value = (glosnosc[g.nr] ?: 100).toFloat()
                contentDescription = "Głośność: ${nazwa(g)}"
                addOnChangeListener { _, v, fromUser -> if (fromUser) { glosnosc[g.nr] = v.toInt(); zastosujPozniej() } }
            }
            suwaki[g.nr] = sl
            l.addView(sl)
        }
        glownaGlosy?.let { gl ->            // bez nut – na środku nazwy głosów
            gl.removeAllViews()
            gl.addView(tekst(m.glosy.joinToString(" · ") { nazwa(it) }, MR.style.TextAppearance_Material3_TitleMedium))
            gl.addView(tekst("Przyciski widoku są na dole, nad odtwarzaczem. Więcej: 🎚 z lewej, ⚙ z prawej.",
                MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant).apply { setPadding(0, dp(context, 4), 0, 0) })
        }
        budujPasek()
    }

    // ---------- trzy widoki: kolory, okrągłe przyciski, pasek nad odtwarzaczem ----------

    private fun kolorTrybu(t: String = tryb): Int = when (t) {
        "utwor" -> 0xFF455A64.toInt()          // grafit
        "organista" -> 0xFF7B5C1E.toInt()      // złoto-brąz
        "dyrygent" -> 0xFF7A2E3A.toInt()       // bordo
        else -> 0xFF1F5E5B.toInt()             // morski
    }

    /** Zakładka widoku w kolorze jego przycisków: wybrana – wypełniona, pozostałe – obrys i napis w tym kolorze. */
    private fun kolorujZakladki() = zakladki.forEach { b ->
        val k = kolorTrybu(b.tag as String)
        val wybrana = if (utworWidoczny) b.tag == "utwor" else b.tag == tryb
        b.backgroundTintList = ColorStateList.valueOf(if (wybrana) k else 0x00000000)
        b.strokeColor = ColorStateList.valueOf(k)
        b.setTextColor(if (wybrana) 0xFFFFFFFF.toInt() else k)
    }

    /** Okrągły przycisk w kolorze widoku (symbol) z małym podpisem pod spodem; aktywny – pełny kolor. */
    private fun okragly(t: String, opis: String, aktywny: Boolean = true, podpis: String = "", ikona: Int? = null, akcja: () -> Unit): View {
        val d = dp(this, (58 * ui).toInt())
        val b = MaterialButton(this).apply {
            text = t; contentDescription = opis + if (podpis.isNotBlank()) " ($podpis)" else ""
            isAllCaps = false
            textSize = (if (t.length > 3) 13f else 20f) * ui
            insetTop = 0; insetBottom = 0; minWidth = 0; minHeight = 0; minimumWidth = 0; minimumHeight = 0
            setPadding(0, 0, 0, 0)
            cornerRadius = d / 2
            backgroundTintList = ColorStateList.valueOf(if (aktywny) kolorTrybu() else ColorUtils.setAlphaComponent(kolorTrybu(), 0x66))
            setTextColor(0xFFFFFFFF.toInt())
            if (ikona != null) {
                setIconResource(ikona); iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START; iconPadding = 0
                iconSize = dp(context, (24 * ui).toInt()); iconTint = ColorStateList.valueOf(0xFFFFFFFF.toInt())
            }
            setOnClickListener { akcja() }
        }
        return LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            addView(b, LinearLayout.LayoutParams(d, d))
            if (podpis.isNotBlank()) addView(TextView(context).apply {
                text = podpis; textSize = 10f * ui; gravity = Gravity.CENTER; maxLines = 2
                setTextColor(kolor(MR.attr.colorOnSurfaceVariant))
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            }, LinearLayout.LayoutParams(d + dp(context, 12), -2))
            layoutParams = LinearLayout.LayoutParams(-2, -2).apply { marginStart = dp(this@ProbaActivity, 2); marginEnd = dp(this@ProbaActivity, 2) }
        }
    }

    private fun etykietaPodpis(t: String) = tekst(t, MR.style.TextAppearance_Material3_LabelMedium, MR.attr.colorOnSurfaceVariant).apply {
        setPadding(dp(context, 4), 0, dp(context, 8), 0)
    }

    private fun budujPasek() {
        if (!::pasekTrybu.isInitialized) return
        val l = pasekTrybu
        l.removeAllViews()
        when (tryb) {
            "organista" -> {
                l.addView(okragly("", "Transpozycja w dół o pół tonu", podpis = "niżej", ikona = R.drawable.fa_arrow_down) { zmienTranspozycje(-1) })
                l.addView(okragly(if (transpozycja == 0) "0" else (if (transpozycja > 0) "+" else "") + transpozycja,
                    "Transpozycja – dotknij, aby wrócić do tonacji z nut", transpozycja != 0, "tonacja") {
                    if (transpozycja != 0) zmienTranspozycje(-transpozycja)
                })
                l.addView(okragly("", "Transpozycja w górę o pół tonu", podpis = "wyżej", ikona = R.drawable.fa_arrow_up) { zmienTranspozycje(1) })
                if (xmlTryb) {
                    l.addView(okragly("1", "Jedna linia: melodia ze zwrotkami", widok == "linia", "1 linia") { if (widok != "linia") ustawWidok("linia") })
                    l.addView(okragly("≡", "Całe nuty, wszystkie głosy", widok != "linia", "całość") { if (widok == "linia") ustawWidok("calosc") })
                }
                l.addView(okragly("C⁷", "Akordy ułożone z czterogłosu, gdy nut nie mają akordów", akordyAuto, "akordy") {
                    akordyAuto = !akordyAuto; prefs.edit().putBoolean("akordy_auto", akordyAuto).apply(); budujPasek(); budujUstawienia(); przerysuj(); odswiezAkordy()
                })
            }
            "chorzysta" -> {
                val mg = mojGlos()
                l.addView(okragly("", "Mój głos – wybierz", mg != null, "mój głos" + (mg?.let { ": " + etykieta(it) } ?: ""), R.drawable.fa_user) { szuflady.openDrawer(Gravity.START) })
                listOf(Triple(R.drawable.fa_volume_high, "glosniej", "mój głośniej"), Triple(R.drawable.fa_bullseye, "tylko", "tylko mój"),
                       Triple(R.drawable.fa_volume_xmark, "bez", "bez mojego"), Triple(R.drawable.fa_users, "wszystkie", "SATB")).forEach { (ik, k, podp) ->
                    l.addView(okragly("", podp, true, podp, ik) {
                        if (k != "wszystkie" && mg == null) { Toast.makeText(this, "Najpierw wybierz swój głos (panel 🎚).", Toast.LENGTH_SHORT).show(); szuflady.openDrawer(Gravity.START) }
                        else { trybMoj(k); pokazSuwaki(); if (player == null) graj() else zastosujZaraz() }
                    })
                }
                przyciskiPieciolinii(l)
            }
            else -> {                               // dyrygent: jeden głos albo SATB
                val podp = mapOf("S" to "sopran", "A" to "alt", "T" to "tenor", "B" to "bas", "K" to "akordy")
                (melodyczne().map { Triple(if (rodzaj(it) == "K") "Ak" else etykieta(it), it.nr, podp[rodzaj(it)] ?: nazwa(it).take(10).lowercase()) } +
                    Triple("SATB", -1, "wszystkie")).forEach { (t, nr, pd) ->
                    l.addView(okragly(t, if (nr < 0) "Wszystkie głosy" else "Tylko ${midi?.glosy?.getOrNull(nr)?.let { nazwa(it) } ?: t}", dyrAktywny == nr, pd) {
                        dyrAktywny = nr
                        midi?.glosy?.forEach { v -> glosnosc[v.nr] = if (nr < 0 || v.nr == nr || v.kanal == 9) 100 else 0 }
                        pokazSuwaki(); budujPasek()
                        if (player == null) graj() else zastosujZaraz()
                    })
                }
                przyciskiPieciolinii(l)
            }
        }
    }

    /** Chórzysta i dyrygent: pięciolinie złączone (2 głosy na pięciolinii) albo rozłączone (1 głos). */
    private fun przyciskiPieciolinii(l: LinearLayout) {
        if (!xmlTryb) return
        l.addView(View(this), LinearLayout.LayoutParams(dp(this, 10), 1))
        l.addView(okragly("2", "Pięciolinie złączone: dwa głosy na pięciolinii", widok == "zlaczone", "złączone") {
            ustawWidok(if (widok == "zlaczone") "calosc" else "zlaczone")
        })
        l.addView(okragly("1", "Pięciolinie rozłączone: jeden głos na pięciolinii", widok == "rozdzielone", "rozłączone") {
            ustawWidok(if (widok == "rozdzielone") "calosc" else "rozdzielone")
        })
    }

    /** Organista, samo MIDI: akordy takt po takcie (z transpozycją), po 4 takty w wierszu. */
    private var akordyMidi: List<List<Pair<Int, org.libercanticorum.core.Akordy.Akord>>>? = null
    private fun odswiezAkordy() {
        val t = akordyT ?: return
        val pokaz = tryb == "organista" && akordyAuto && !xmlTryb
        t.visibility = if (pokaz) View.VISIBLE else View.GONE
        if (!pokaz) return
        val b = baza ?: return
        val ak = akordyMidi ?: runCatching { org.libercanticorum.core.Akordy.zMidi(b) }.getOrDefault(emptyList()).also { akordyMidi = it }
        if (ak.isEmpty()) { t.text = "Nie udało się ułożyć akordów z tego pliku MIDI."; return }
        val pl = Ustawienia.polskieAkordy(this)
        val takty = ak.map { tk -> if (tk.isEmpty()) "%" else tk.joinToString(" ") { org.libercanticorum.core.Akordy.nazwa(it.second, transpozycja, pl) } }
        // wiersze po 4 takty; ten sam wiersz powtórzony zaraz po sobie – raz, z dopiskiem „| x2”
        val wiersze = takty.chunked(4).map { w -> w.joinToString(" │ ") { it.padEnd(7) } }
        val zwiniete = ArrayList<String>()
        var i = 0
        while (i < wiersze.size) {
            var n = 1
            while (i + n < wiersze.size && wiersze[i + n] == wiersze[i]) n++
            zwiniete += "%3d │ ".format(i * 4 + 1) + wiersze[i] + if (n > 1) " | x$n" else ""
            i += n
        }
        t.text = "Akordy z głosów MIDI" + (if (transpozycja != 0) " (transpozycja ${MusicXml.opis(transpozycja)})" else "") + ":\n" + zwiniete.joinToString("\n")
    }

    private fun zmienTryb(t: String) {
        if (t == tryb) return
        tryb = t
        prefs.edit().putString("tryb", t).apply()
        val nowyWidok = prefs.getString("widok:$t", if (t == "organista") "linia" else "calosc") ?: "calosc"
        dyrAktywny = -1
        glosnosc.keys.toList().forEach { glosnosc[it] = 100 }
        if (t == "chorzysta" && mojGlos() != null) trybMoj("glosniej")
        budujGlosy(); budujUstawienia(); odswiezAkordy(); kolorujZakladki()
        if (xmlTryb) { widok = nowyWidok; przerysuj() } else zastosujZaraz()
    }

    private fun ustawWidok(w: String) {
        widok = w
        prefs.edit().putString("widok:$tryb", w).apply()
        budujPasek(); budujUstawienia(); przerysuj()
    }

    private fun zmienNazwe(g: Midi.Glos) {
        val opcje = listOf("Sopran" to "S", "Alt" to "A", "Tenor" to "T", "Bas" to "B", "Akordy (organy, fortepian)" to "K", "Inny (bez nazwy)" to "", "Jak w pliku" to null)
        MaterialAlertDialogBuilder(this).setTitle("Głos: ${nazwa(g)}")
            .setItems(opcje.map { it.first }.toTypedArray()) { _, i ->
                val r = opcje[i].second
                if (r == null) nazwy.remove(g.nr) else nazwy[g.nr] = r
                zapiszNazwy()
                budujGlosy(); zastosujZaraz()
            }.show()
    }

    private fun zapiszNazwy() =
        prefs.edit().putString("nazwy:$kluczPliku", JSONObject(nazwy.mapKeys { it.key.toString() } as Map<*, *>).toString()).apply()

    /** Zapomina nazwy i podział głosów tego pliku – głosy rozpoznane od nowa (SATB wg kluczy, „Akordy” na końcu). */
    private fun rozpoznajOdNowa() {
        prefs.edit().remove("nazwy:$kluczPliku").remove("roz:$kluczPliku").apply()
        Toast.makeText(this, "Głosy rozpoznane od nowa.", Toast.LENGTH_SHORT).show()
        recreate()
    }

    /** Nazwanie po kolei każdego głosu (S, A, T, B, Akordy…). */
    private fun nazwijPoKolei(i: Int = 0) {
        val lista = melodyczne()
        if (lista.isEmpty()) { Toast.makeText(this, "Głosy jeszcze się wczytują.", Toast.LENGTH_SHORT).show(); return }
        val g = lista.getOrNull(i) ?: run { zapiszNazwy(); budujGlosy(); zastosujZaraz(); return }
        val opcje = listOf("Sopran" to "S", "Alt" to "A", "Tenor" to "T", "Bas" to "B", "Akordy (organy, fortepian)" to "K", "Inny (bez nazwy)" to "", "Jak w pliku" to null)
        MaterialAlertDialogBuilder(this).setTitle("Głos ${i + 1} z ${lista.size}: ${g.nazwa}")
            .setItems(opcje.map { it.first }.toTypedArray()) { _, k ->
                val r = opcje[k].second
                if (r == null) nazwy.remove(g.nr) else nazwy[g.nr] = r
                nazwijPoKolei(i + 1)
            }
            .setNegativeButton("Zakończ") { _, _ -> zapiszNazwy(); budujGlosy(); zastosujZaraz() }
            .show()
    }

    /** Wybór aranżacji tej pieśni (wszystkie wersje MusicXML: baza, paczki, pobrane, występy). */
    private fun wyborAranzacji() {
        val tyt = title.toString()
        val plik = intent.getStringExtra("paczka")?.let { File(it) }
        val idx = intent.getIntExtra("piesn", -1).takeIf { it >= 0 }
        val czekaj = Toast.makeText(this, "Szukam aranżacji…", Toast.LENGTH_SHORT).also { it.show() }
        Thread {
            val lista = Aranzacje.porzadek(this, Aranzacje.wszystkie(this, plik, idx, tyt), tyt)
            runOnUiThread {
                czekaj.cancel()
                if (isFinishing) return@runOnUiThread
                if (lista.isEmpty()) { Toast.makeText(this, "Brak nut MusicXML tej pieśni.", Toast.LENGTH_LONG).show(); return@runOnUiThread }
                val teraz = intent.getStringExtra("sha")
                val d = Aranzacje.domyslna(this, lista, tyt)
                val opisy = lista.map { a -> (if (a.ref.sha256 == teraz) "● " else "") + "MXL  ${a.nazwa}\n${a.opis}" + (if (a === d) " · domyślna" else "") }
                MaterialAlertDialogBuilder(this).setTitle("Aranżacja")
                    .setItems(opisy.toTypedArray()) { _, k -> otworzAranzacje(lista[k], true) }
                    .setNegativeButton("Zamknij", null).show()
            }
        }.start()
    }

    /** Otwiera aranżację w tym oknie (ten sam występ i przełączanie ◀ ▶); głosy przydzielone i nazwane od nowa. */
    private fun otworzAranzacje(a: Aranzacje.A, zapamietaj: Boolean) {
        if (zapamietaj) Aranzacje.wybierz(this, title.toString(), a)
        if (a.ref.sha256 == intent.getStringExtra("sha")) return
        val i = Intent(intent).setClass(this, ProbaActivity::class.java).putExtra("typ", "xml")
            .putExtra("zpaczka", intent.getStringExtra("zpaczka") ?: intent.getStringExtra("paczka"))
            .putExtra("paczka", a.plik.absolutePath).putExtra("piesn", a.piesn).putExtra("ref", a.ref.plik)
            .putExtra("sha", a.ref.sha256).putExtra("rozmiar", a.ref.rozmiar).putExtra("nazwa", a.nazwa)
        startActivity(i); finish(); overridePendingTransition(0, 0)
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
        l.addView(naglowek(when (tryb) { "organista" -> "Ustawienia – organista"; "dyrygent" -> "Ustawienia – dyrygent"; else -> "Ustawienia – chórzysta" }))
        if (xmlTryb) {
            if (tryb == "organista") {
                l.addView(naglowek("Transpozycja"))
                l.addView(LinearLayout(this).apply {
                    gravity = Gravity.CENTER_VERTICAL
                    addView(przycisk("♭ −", "tonalny") { zmienTranspozycje(-1) })
                    addView(tekst(MusicXml.opis(transpozycja), MR.style.TextAppearance_Material3_BodyLarge).apply { gravity = Gravity.CENTER }, LinearLayout.LayoutParams(0, -2, 1f))
                    addView(przycisk("+ ♯", "tonalny") { zmienTranspozycje(1) })
                })
            }
            l.addView(naglowek("Nuty"))
            if (tryb == "organista") l.addView(MaterialSwitch(this).apply {
                text = "Jedna linia (melodia ze zwrotkami)"; isChecked = widok == "linia"
                setOnCheckedChangeListener { _, c -> if ((widok == "linia") != c) ustawWidok(if (c) "linia" else "calosc") }
            }) else {
                val opcjeW = listOf("calosc" to "Jak w nutach", "zlaczone" to "Złączone (2 głosy na pięciolinii)",
                    "rozdzielone" to "Rozłączone (1 głos na pięciolinii)", "linia" to "Jedna linia (melodia)")
                opcjeW.forEach { (k, t) ->
                    l.addView(przycisk((if (widok == k) "● " else "○ ") + t, if (widok == k) "tonalny" else "tekst") { if (widok != k) ustawWidok(k) })
                }
            }
            if (tryb == "organista") l.addView(MaterialSwitch(this).apply {
                text = "Akordy – ułóż z czterogłosu, gdy ich nie ma"; isChecked = akordyAuto
                setOnCheckedChangeListener { _, c -> if (akordyAuto != c) { akordyAuto = c; prefs.edit().putBoolean("akordy_auto", c).apply(); budujPasek(); przerysuj() } }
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
        if (tryb == "chorzysta")
            l.addView(przycisk("🎤  Mój głos: " + if (brzmienieMoje < 0) "to samo" else nazwaBrzm(brzmienieMoje), "obrys") { wybierzBrzmienieMoje() })
        l.addView(naglowek("Tempo: ${(tempo * 100).toInt()}%").also { tempoT = it })
        l.addView(Slider(this).apply {
            valueFrom = 50f; valueTo = 150f; stepSize = 5f; value = (tempo * 100).toFloat()
            contentDescription = "Tempo w procentach"
            addOnChangeListener { _, v, fromUser -> if (fromUser) zmienTempo(v / 100.0) }
        })
        l.addView(naglowek("Skok o takty: $skokN").also { nag -> l.tag = nag })
        l.addView(Slider(this).apply {
            valueFrom = 1f; valueTo = 16f; stepSize = 1f; value = skokN.toFloat()
            contentDescription = "Skok o tyle taktów"
            addOnChangeListener { _, v, fromUser -> if (fromUser) { skokN = v.toInt(); prefs.edit().putInt("skok", skokN).apply(); (l.tag as? TextView)?.text = "Skok o takty: $skokN"; budujSkoki() } }
        })
        l.addView(MaterialSwitch(this).apply {
            text = "Metronom (perkusja)"; isChecked = metronom
            setOnCheckedChangeListener { _, c -> metronom = c; prefs.edit().putBoolean("metronom", c).apply(); zastosujZaraz() }
        })
        l.addView(naglowek("Wielkość przycisków: ${(ui * 100).toInt()}%"))
        l.addView(Slider(this).apply {
            valueFrom = 80f; valueTo = 150f; stepSize = 10f; value = (ui * 100).toInt().coerceIn(80, 150).toFloat()
            contentDescription = "Wielkość przycisków w procentach"
            addOnSliderTouchListener(object : Slider.OnSliderTouchListener {
                override fun onStartTrackingTouch(sl: Slider) {}
                override fun onStopTrackingTouch(sl: Slider) { prefs.edit().putFloat("ui", sl.value / 100f).apply(); recreate() }
            })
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
        budujUstawienia(); budujPasek()
        if (xmlTryb) przerysuj() else { odswiezAkordy(); zastosujZaraz() }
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
            naGlos[g.nr] = when (rodzaj(g)) { "S" -> zestaw[0]; "A" -> zestaw[1]; "T" -> zestaw[2]; "B" -> zestaw[3]; "K" -> zestaw.getOrElse(4) { 19 }; else -> zestaw[0] }
        }
        return Midi.Ustaw(
            glosnosc = HashMap(glosnosc),
            brzmienie = if (brzmienie.startsWith("b:")) brzmienie.drop(2).toIntOrNull() else null,
            brzmieniaGlosow = naGlos,
            brzmienieMoje = mojGlos()?.let { g -> brzmienieMoje.takeIf { it >= 0 }?.let { g.nr to it } },
            tempo = tempo, metronom = metronom,
            transpozycja = if (xmlTryb) 0 else transpozycja,      // w nutach MusicXML transponuje Verovio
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
            p != null && p.isPlaying -> { p.pause(); pauza = true; ikonaGraj(false) }
            p != null && pauza -> { p.start(); pauza = false; ikonaGraj(true) }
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
                setOnCompletionListener { if (petla) start(0) else stop() }
                prepare()
                if (odMs > 0) seekTo(odMs.toInt())
                start()
            }
            pauza = false; pauzaOd = 0
            ikonaGraj(true)
            h.removeCallbacks(tik); h.post(tik)
        } catch (e: Exception) {
            stop()
            Toast.makeText(this, "Nie udało się odtworzyć: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    // ---------- skoki: o N taktów, do repetycji; pętla ----------

    private fun budujSkoki() {
        if (!::skoki.isInitialized) return
        val l = skoki
        l.removeAllViews()
        fun maly(t: String, opis: String, wlaczony: Boolean = true, akcja: () -> Unit) = przycisk(t, "tekst") { akcja() }.apply {
            textSize = 14f * ui; contentDescription = opis; isEnabled = wlaczony; isAllCaps = false
            minWidth = dp(context, (44 * ui).toInt()); minimumWidth = minWidth; setPadding(dp(context, 4), 0, dp(context, 4), 0)
        }
        val sa = repetycje.size > 1
        l.addView(maly("◁rep", "Do poprzedniej repetycji (powtarzanego fragmentu)", sa) { doRepetycji(-1) })
        l.addView(maly("<<T", "$skokN taktów do tyłu", miary.size > 1) { skok(-skokN) })
        l.addView(maly("<T", "Takt do tyłu", miary.size > 1) { skok(-1) })
        l.addView(maly("", if (petla) "Pętla włączona – wyłącz" else "Pętla wyłączona – włącz") {
            petla = !petla; prefs.edit().putBoolean("petla", petla).apply(); budujSkoki()
        }.apply {
            setIconResource(R.drawable.fa_repeat); iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START; iconPadding = 0
            iconSize = dp(context, (20 * ui).toInt())
            iconTint = ColorStateList.valueOf(if (petla) kolorTrybu() else ColorUtils.setAlphaComponent(kolor(MR.attr.colorOnSurface), 0x80))
        })
        l.addView(maly("T>", "Takt do przodu", miary.size > 1) { skok(1) })
        l.addView(maly("T>>", "$skokN taktów do przodu", miary.size > 1) { skok(skokN) })
        l.addView(maly("rep▷", "Do następnej repetycji (powtarzanego fragmentu)", sa) { doRepetycji(1) })
    }

    /** Miejsce w utworze w ms w tempie z pliku (niezależnie od ustawionego tempa). */
    private fun terazMs(): Long = player?.runCatching { (currentPosition * tempo).toLong() }?.getOrNull() ?: (pauzaOd * tempo).toLong()

    private fun idzDo(msUtworu: Long) {
        val cel = (msUtworu / tempo).toLong().coerceAtLeast(0)
        val p = player
        if (p != null) { p.seekTo(cel.toInt()); web?.evaluateJavascript("kursor($msUtworu)", null) }
        else { pauzaOd = cel; graj() }
    }

    private fun skok(d: Int) {
        if (miary.size < 2) return
        val t = terazMs()
        val i = miary.indexOfLast { it <= t + 60 }.coerceAtLeast(0)
        idzDo(miary[(i + d).coerceIn(0, miary.size - 1)])
    }

    private fun doRepetycji(kier: Int) {
        val t = terazMs()
        val cel = if (kier < 0) repetycje.lastOrNull { it < t - 1500 } ?: 0L else repetycje.firstOrNull { it > t + 200 }
        if (cel == null) Toast.makeText(this, "To już ostatnia repetycja.", Toast.LENGTH_SHORT).show() else idzDo(cel)
    }

    private fun ikonaGraj(gra: Boolean) = grajB.setIconResource(if (gra) R.drawable.fa_pause else R.drawable.fa_play)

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
        if (::grajB.isInitialized) ikonaGraj(false)
        web?.evaluateJavascript("kursor(-1)", null)
    }

    private fun mmss(ms: Int) = "%d:%02d".format(ms / 60000, ms / 1000 % 60)

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        if (intent.getIntExtra("zz", -1) >= 0) {
            menu.add(0, 11, 0, "◀").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
            menu.add(0, 12, 1, "▶").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        }
        menu.add(0, 16, 1, if (Ulubione.czy(this, title.toString())) "★" else "☆").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS)
        menu.add(0, 1, 2, "Głosy")
        menu.add(0, 2, 3, "Ustawienia")
        menu.add(0, 13, 4, "Okno pieśni (tekst, pliki)")
        menu.add(0, 14, 5, "Dodaj do występu…")
        if (xmlTryb) menu.add(0, 17, 6, "Aranżacja…")
        menu.add(0, 18, 7, "Ponownie rozpoznaj głosy")
        menu.add(0, 19, 8, "Ponownie nazwij głosy")
        if (!xmlTryb && pdfRef != null) menu.add(0, 15, 6, "Nuty PDF w innej aplikacji")
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean = when (item.itemId) {
        1 -> { szuflady.openDrawer(Gravity.START); true }
        2 -> { szuflady.openDrawer(Gravity.END); true }
        11 -> { sasiednia(this, -1); true }
        12 -> { sasiednia(this, 1); true }
        13 -> { otworzOknoPiesni(); true }
        14 -> { indeksPiesni()?.let { DoWystepu.piesn(this, File(intent.getStringExtra("paczka")!!), it, title.toString()) }; true }
        15 -> { pdfWInnej(); true }
        17 -> { wyborAranzacji(); true }
        18 -> { rozpoznajOdNowa(); true }
        19 -> { nazwijPoKolei(); true }
        16 -> { val u = Ulubione.przelacz(this, title.toString()); item.title = if (u) "★" else "☆"
                Toast.makeText(this, if (u) "Dodano do ulubionych." else "Usunięto z ulubionych.", Toast.LENGTH_SHORT).show(); true }
        else -> super.onOptionsItemSelected(item)
    }

    // ---------- zakładka „Utwór”: tekst, pliki, okno pieśni ----------

    private fun pokazUtwor(tak: Boolean) {
        utworWidoczny = tak
        if (tak && utworView == null) utworView = budujUtwor().also { (srodekView.parent as FrameLayout).addView(it, FrameLayout.LayoutParams(-1, -1)) }
        utworView?.visibility = if (tak) View.VISIBLE else View.GONE
        srodekView.visibility = if (tak) View.INVISIBLE else View.VISIBLE
        pasekTrybuView.visibility = if (tak) View.GONE else View.VISIBLE
    }

    private fun budujUtwor(): View {
        val l = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 16), dp(context, 8), dp(context, 16), dp(context, 24)) }
        val plik = intent.getStringExtra("paczka")?.let { File(it) }
        val idx = indeksPiesni()
        runCatching {
            Paczka(plik!!).use { p ->
                val s = p.songs[idx!!]
                l.addView(tekst(s.title, MR.style.TextAppearance_Material3_HeadlineSmall))
                if (xmlTryb) {
                    l.addView(naglowek("Aranżacja"))
                    l.addView(przycisk("MXL  ${intent.getStringExtra("nazwa") ?: ""}  ▾", "tonalny") { wyborAranzacji() }.apply { isAllCaps = false })
                    l.addView(tekst("Po wyborze głosy przydzielą się i nazwą od nowa.", MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
                }
                listOf(s.kategoria, s.spiewnik, s.zrodlo, s.tagi).filter { it.isNotBlank() }.joinToString(" · ").takeIf { it.isNotBlank() }?.let {
                    l.addView(tekst(it, MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
                }
                val slowa = org.libercanticorum.core.Teksty.plain(listOf(s.refren, s.zwrotki).filter { it.isNotBlank() }.joinToString("\n\n"))
                if (slowa.isNotBlank()) { l.addView(naglowek("Tekst")); l.addView(tekst(slowa, MR.style.TextAppearance_Material3_BodyLarge).apply { setTextIsSelectable(true) }) }
                if (s.zalaczniki.isNotEmpty()) {
                    l.addView(naglowek("Pliki"))
                    s.zalaczniki.forEach { z ->
                        l.addView(LinearLayout(this).apply {
                            gravity = Gravity.CENTER_VERTICAL
                            addView(tekst(z.nazwa + (z.opis.ifBlank { null }?.let { " – $it" } ?: ""), MR.style.TextAppearance_Material3_BodyMedium), LinearLayout.LayoutParams(0, -2, 1f))
                            addView(przycisk("Otwórz w…", "tekst") { runCatching { Paczka(plik).use { pp -> otworzW(pp, z.ref, z.nazwa) } } }.apply { contentDescription = "Otwórz w innej aplikacji" })
                        })
                    }
                }
                if (s.uwagi.isNotBlank()) { l.addView(naglowek("Uwagi")); l.addView(tekst(s.uwagi, MR.style.TextAppearance_Material3_BodyMedium)) }
            }
        }.onFailure { l.addView(tekst("Nie udało się odczytać pieśni.", MR.style.TextAppearance_Material3_BodyMedium)) }
        l.addView(przycisk("📄  Pełne okno pieśni (wersje z paczek, pobrane, MuseScore)", "tonalny") { otworzOknoPiesni() })
        l.addView(przycisk("➕  Dodaj do występu…", "obrys") { indeksPiesni()?.let { DoWystepu.piesn(this, plik!!, it, title.toString()) } })
        return ScrollView(this).apply { setBackgroundColor(kolor(MR.attr.colorSurface)); addView(l) }
    }

    // ---------- pełny ekran i gesty ----------

    private fun gest(g: String) {
        when (g) {
            "dwuklik" -> przelaczPelny()
            "zgory", "zdolu" -> if (pelny) przelaczPelny()
            "lewo" -> { przeniesPelny = pelny; if (!sasiednia(this, 1)) przeniesPelny = false }
            "prawo" -> { przeniesPelny = pelny; if (!sasiednia(this, -1)) przeniesPelny = false }
        }
    }

    /** Pełny ekran: same nuty; panele wracają po przesunięciu od górnej albo dolnej krawędzi (albo „wstecz”). */
    private fun przelaczPelny(wl: Boolean = !pelny) {
        pelny = wl
        val v = if (wl) View.GONE else View.VISIBLE
        gora.visibility = v; dolView.visibility = v
        pasekTrybuView.visibility = if (wl || utworWidoczny) View.GONE else View.VISIBLE
        if (wl) supportActionBar?.hide() else supportActionBar?.show()
        val okno = androidx.core.view.WindowCompat.getInsetsController(window, window.decorView)
        if (wl) {
            okno.systemBarsBehavior = androidx.core.view.WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            okno.hide(androidx.core.view.WindowInsetsCompat.Type.systemBars())
            if (!prefs.getBoolean("podpowiedz_pelny", false)) {
                Toast.makeText(this, "Pełny ekran. Panele: przesuń od górnej albo dolnej krawędzi (albo „wstecz”).", Toast.LENGTH_LONG).show()
                prefs.edit().putBoolean("podpowiedz_pelny", true).apply()
            }
        } else okno.show(androidx.core.view.WindowInsetsCompat.Type.systemBars())
    }

    private fun indeksPiesni(): Int? {
        val plik = intent.getStringExtra("paczka") ?: return null
        return intent.getIntExtra("piesn", -1).takeIf { it >= 0 } ?: runCatching {
            Paczka(File(plik)).use { p -> p.songs.firstOrNull { s -> s.zalaczniki.any { it.ref.plik == intent.getStringExtra("ref") || it.xml?.plik == intent.getStringExtra("ref") } }?.index }
        }.getOrNull().also { if (it == null) Toast.makeText(this, "Nie znaleziono pieśni.", Toast.LENGTH_SHORT).show() }
    }

    private fun otworzOknoPiesni() {
        val idx = indeksPiesni() ?: return
        startActivity(Intent(this, PiesnActivity::class.java).putExtra("paczka", intent.getStringExtra("paczka")).putExtra("piesn", idx))
    }

    /** Nuty PDF tej pieśni w zewnętrznej przeglądarce PDF (przewijanie, powiększanie, zakładki). */
    private var pdfRef: Pair<String, Ref>? = null
    private fun pdfWInnej() {
        val (nazwa, ref) = pdfRef ?: return
        runCatching { Paczka(File(intent.getStringExtra("paczka") ?: return)).use { p -> otworzW(p, ref, nazwa) } }
            .onFailure { e -> Toast.makeText(this, "Nie udało się otworzyć PDF: ${e.message}", Toast.LENGTH_LONG).show() }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (pelny) przelaczPelny(false) else @Suppress("DEPRECATION") super.onBackPressed()
    }

    override fun onPause() {
        player?.let { if (it.isPlaying) { it.pause(); pauza = true; ikonaGraj(false) } }
        super.onPause()
    }

    override fun onDestroy() {
        h.removeCallbacksAndMessages(null)
        zwolnij()
        web?.destroy()
        super.onDestroy()
    }

    companion object {
        /** Pełny ekran przechodzi na następny utwór (przesunięcie w lewo / w prawo). */
        var przeniesPelny = false

        /**
         * Pozycja [i] zestawu [zi] w oknie nut (MusicXML, a gdy go nie ma – MIDI z nutami PDF), z przełączaniem pieśni
         * zestawu ◀ ▶; pieśń bez MusicXML i MIDI – okno pieśni. Zwraca false, gdy pozycja nie jest pieśnią.
         */
        fun zZestawu(ctx: Context, plik: File, zi: Int, i: Int): Boolean = runCatching {
            Paczka(plik).use { p ->
                val z = p.zestawy.getOrNull(zi) ?: return false
                val poz = z.pozycje.getOrNull(i) ?: return false
                val s = poz.piesn?.let { p.songs.getOrNull(it) } ?: return false
                val x = Aranzacje.zWyboru(ctx, s.title) ?: Aranzacje.domyslna(ctx, Aranzacje.zPiesni(ctx, p, s.index), s.title)
                val m = s.midi().firstOrNull()
                val it = when {
                    x != null -> Intent(ctx, ProbaActivity::class.java).putExtra("typ", "xml").putExtra("ref", x.ref.plik)
                        .putExtra("sha", x.ref.sha256).putExtra("rozmiar", x.ref.rozmiar).putExtra("nazwa", x.nazwa).putExtra("piesn", x.piesn)
                        .putExtra("xpaczka", x.plik.absolutePath)
                    m != null -> Intent(ctx, ProbaActivity::class.java).putExtra("typ", "midi").putExtra("ref", m.second.plik)
                        .putExtra("sha", m.second.sha256).putExtra("rozmiar", m.second.rozmiar).putExtra("nazwa", m.first).putExtra("piesn", s.index)
                    else -> Intent(ctx, PiesnActivity::class.java).putExtra("piesn", s.index).putExtra("zestaw", zi).putExtra("poz", i)
                }
                it.putExtra("paczka", plik.absolutePath).putExtra("zpaczka", plik.absolutePath)
                it.getStringExtra("xpaczka")?.let { xp -> it.putExtra("paczka", xp) }
                ctx.startActivity(it.putExtra("tytul", s.title)
                    .putExtra("zz", zi).putExtra("zpoz", i).putExtra("zile", z.pozycje.size).putExtra("zczesc", poz.czesc))
                true
            }
        }.getOrDefault(false)

        /** Pierwsza pieśń zestawu w oknie nut. */
        fun odPoczatku(ctx: Context, plik: File, zi: Int) {
            val n = runCatching { Paczka(plik).use { it.zestawy.getOrNull(zi)?.pozycje?.size ?: 0 } }.getOrDefault(0)
            if ((0 until n).none { zZestawu(ctx, plik, zi, it) })
                Toast.makeText(ctx, "W tym występie nie ma pieśni.", Toast.LENGTH_SHORT).show()
        }

        /** Sąsiednia pieśń zestawu (pomija same teksty); true – przełączono. */
        fun sasiednia(a: android.app.Activity, d: Int): Boolean {
            val zi = a.intent.getIntExtra("zz", -1); if (zi < 0) return false
            val plik = File(a.intent.getStringExtra("zpaczka") ?: a.intent.getStringExtra("paczka") ?: return false)
            val n = a.intent.getIntExtra("zile", 0)
            var j = a.intent.getIntExtra("zpoz", 0) + d
            while (j in 0 until n) { if (zZestawu(a, plik, zi, j)) { a.finish(); a.overridePendingTransition(0, 0); return true }; j += d }
            Toast.makeText(a, if (d > 0) "To ostatnia pieśń występu." else "To pierwsza pieśń występu.", Toast.LENGTH_SHORT).show()
            return false
        }

        /** Nuty z MusicXML (z odtwarzaniem, głosami i kursorem). */
        fun nuty(ctx: Context, p: Paczka, nazwa: String, ref: Ref, tytul: String, piesn: Int = -1) = ctx.startActivity(
            Intent(ctx, ProbaActivity::class.java).putExtra("typ", "xml").putExtra("paczka", p.file.absolutePath).putExtra("ref", ref.plik)
                .putExtra("sha", ref.sha256).putExtra("rozmiar", ref.rozmiar).putExtra("nazwa", nazwa).putExtra("tytul", tytul).putExtra("piesn", piesn))

        /** Pieśń w oknie nut: MusicXML, a gdy go nie ma – MIDI z nutami PDF; bez nich – okno pieśni. */
        fun piesn(ctx: Context, plik: File, idx: Int) {
            runCatching {
                Paczka(plik).use { p ->
                    val s = p.songs.getOrNull(idx) ?: return
                    val x = Aranzacje.zWyboru(ctx, s.title) ?: Aranzacje.domyslna(ctx, Aranzacje.zPiesni(ctx, p, idx), s.title)
                    val m = s.midi().firstOrNull()
                    val it = when {
                        x != null -> Intent(ctx, ProbaActivity::class.java).putExtra("typ", "xml").putExtra("ref", x.ref.plik)
                            .putExtra("sha", x.ref.sha256).putExtra("rozmiar", x.ref.rozmiar).putExtra("nazwa", x.nazwa)
                            .putExtra("xpaczka", x.plik.absolutePath).putExtra("xpiesn", x.piesn)
                        m != null -> Intent(ctx, ProbaActivity::class.java).putExtra("typ", "midi").putExtra("ref", m.second.plik)
                            .putExtra("sha", m.second.sha256).putExtra("rozmiar", m.second.rozmiar).putExtra("nazwa", m.first)
                        else -> Intent(ctx, PiesnActivity::class.java)
                    }
                    it.putExtra("paczka", plik.absolutePath).putExtra("piesn", idx)
                    it.getStringExtra("xpaczka")?.let { xp -> it.putExtra("paczka", xp).putExtra("piesn", it.getIntExtra("xpiesn", idx)) }
                    ctx.startActivity(it.putExtra("tytul", s.title))
                }
            }.onFailure { e -> Toast.makeText(ctx, "Nie udało się otworzyć: ${e.message}", Toast.LENGTH_LONG).show() }
        }

        /** Próba z samego pliku MIDI. */
        fun zPaczki(ctx: Context, p: Paczka, ref: Ref, nazwa: String, tytul: String, piesn: Int = -1) = ctx.startActivity(
            Intent(ctx, ProbaActivity::class.java).putExtra("typ", "midi").putExtra("paczka", p.file.absolutePath).putExtra("ref", ref.plik)
                .putExtra("sha", ref.sha256).putExtra("rozmiar", ref.rozmiar).putExtra("nazwa", nazwa).putExtra("tytul", tytul)
                .putExtra("piesn", piesn))
    }
}
