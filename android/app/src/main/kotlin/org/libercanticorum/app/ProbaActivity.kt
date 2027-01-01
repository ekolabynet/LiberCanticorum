// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.app

import android.content.Context
import android.content.Intent
import android.media.MediaPlayer
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.slider.Slider
import org.libercanticorum.core.Midi
import org.libercanticorum.core.Paczka
import org.libercanticorum.core.Ref
import java.io.File
import com.google.android.material.R as MR

/**
 * Próba – nauka głosów z MIDI: mój głos (zapamiętany), szybkie tryby (mój głośniej, tylko mój, bez mojego),
 * tryb dyrygenta (duże S / A / T / B – jeden głos), głośność każdego głosu, brzmienie, tempo, metronom, pętla A–B.
 */
class ProbaActivity : BazaActivity() {
    private lateinit var midi: Midi
    private val glosnosc = HashMap<Int, Int>()
    private val suwaki = HashMap<Int, Slider>()
    private var moj = ""                      // S, A, T, B albo nr głosu (gdy bez nazw)
    private var brzmienie = -1
    private var brzmienieMoje = -1
    private var tempo = 1.0
    private var metronom = false

    private var player: MediaPlayer? = null
    private var nrPliku = 0
    private var petlaA = -1L                  // w „czasie utworu” (ms × tempo) – niezależnie od tempa
    private var petlaB = -1L
    private lateinit var grajB: MaterialButton
    private lateinit var petlaBtn: MaterialButton
    private lateinit var pasek: SeekBar
    private lateinit var czasT: TextView
    private lateinit var brzmB: MaterialButton
    private lateinit var brzmMojeB: MaterialButton
    private lateinit var tempoT: TextView
    private val mojeB = HashMap<String, MaterialButton>()
    private val h = Handler(Looper.getMainLooper())
    private val odswiez = Runnable { zastosuj() }
    private val tik = object : Runnable {
        override fun run() {
            val p = player ?: return
            runCatching {
                val pos = p.currentPosition.toLong()
                if (petlaB > 0 && pos * tempo >= petlaB) p.seekTo((petlaA / tempo).toInt())
                if (!pasekDotykany) { pasek.max = p.duration.coerceAtLeast(1); pasek.progress = p.currentPosition }
                czasT.text = "${mmss(p.currentPosition)} / ${mmss(p.duration)}"
            }
            h.postDelayed(this, 100)
        }
    }
    private var pasekDotykany = false
    private val prefs by lazy { getSharedPreferences("proba", Context.MODE_PRIVATE) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "Próba – " + (intent.getStringExtra("tytul") ?: "głosy")
        supportActionBar?.subtitle = intent.getStringExtra("nazwa")
        midi = try {
            val dane = intent.getStringExtra("plik")?.let { File(it).takeIf { f -> f.parentFile == cacheDir }?.readBytes() }
                ?: Paczka(File(intent.getStringExtra("paczka") ?: "")).use { p ->
                    val ref = Ref(intent.getStringExtra("ref") ?: "", intent.getStringExtra("sha") ?: "", intent.getLongExtra("rozmiar", 0))
                    Biblioteka(this).plik(p, ref, "mid").readBytes()
                }
            Midi.czytaj(dane ?: throw IllegalArgumentException("Brak pliku MIDI."))
        } catch (e: Exception) {
            toastFinish("Nie udało się otworzyć MIDI: ${e.message}"); return
        }
        if (midi.glosy.isEmpty()) { toastFinish("W tym pliku MIDI nie ma nut."); return }

        moj = prefs.getString("moj", "") ?: ""
        brzmienie = prefs.getInt("brzmienie", -1)
        brzmienieMoje = prefs.getInt("brzmienie_moje", -1)
        metronom = prefs.getBoolean("metronom", false)
        midi.glosy.forEach { glosnosc[it.nr] = 100 }
        if (mojGlos() != null) trybMoj("glosniej")

        val l = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(context, 16), dp(context, 8), dp(context, 16), dp(context, 16)) }
        fun naglowek(t: String) = l.addView(this.naglowek(t))

        // mój głos
        naglowek("Mój głos")
        val wiersz = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        midi.glosy.filter { it.kanal != 9 }.forEach { g ->
            val klucz = klucz(g)
            val b = przycisk(g.rodzaj.ifEmpty { g.nazwa.take(10) }, "obrys") { wybierzMoj(klucz) }
            b.contentDescription = "Mój głos: ${g.nazwa}"
            mojeB[klucz] = b
            wiersz.addView(b, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(this@ProbaActivity, 4) })
        }
        l.addView(android.widget.HorizontalScrollView(this).apply { isFillViewport = true; addView(wiersz) })
        val tryby = GridLayout(this).apply { columnCount = 2 }
        listOf("Mój głośniej" to "glosniej", "Tylko mój" to "tylko", "Bez mojego" to "bez", "Wszystkie równo" to "wszystkie").forEach { (t, k) ->
            tryby.addView(przycisk(t, "tonalny") { if (k == "wszystkie" || mojGlos() != null) { trybMoj(k); pokazSuwaki(); zastosujZaraz() }
                else Toast.makeText(this, "Najpierw wybierz swój głos.", Toast.LENGTH_SHORT).show() },
                GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED, 1f), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
                    width = 0; setMargins(dp(this@ProbaActivity, 2), dp(this@ProbaActivity, 2), dp(this@ProbaActivity, 2), dp(this@ProbaActivity, 2))
                })
        }
        l.addView(tryby)

        // tryb dyrygenta – duże przyciski: jeden głos
        naglowek("Dyrygent – jeden głos")
        val dyr = GridLayout(this).apply { columnCount = 3 }
        (midi.glosy.filter { it.kanal != 9 }.map { it.rodzaj.ifEmpty { it.nazwa.take(8) } to it.nr } + ("Wszystkie" to -1)).forEach { (t, nr) ->
            dyr.addView(przycisk(t, "wypelniony") {
                midi.glosy.forEach { g -> glosnosc[g.nr] = if (nr < 0 || g.nr == nr || g.kanal == 9) 100 else 0 }
                pokazSuwaki(); zastosujZaraz()
                if (player == null) graj()
            }.apply {
                textSize = 22f; minHeight = dp(this@ProbaActivity, 64)
                contentDescription = if (nr < 0) "Wszystkie głosy" else "Tylko ${midi.glosy[nr].nazwa}"
            }, GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED, 1f), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
                width = 0; setMargins(dp(this@ProbaActivity, 3), dp(this@ProbaActivity, 3), dp(this@ProbaActivity, 3), dp(this@ProbaActivity, 3))
            })
        }
        l.addView(dyr)

        // głośność każdego głosu
        naglowek("Głośność głosów")
        midi.glosy.forEach { g ->
            l.addView(tekst(g.nazwa, MR.style.TextAppearance_Material3_BodyMedium))
            val s = Slider(this).apply {
                valueFrom = 0f; valueTo = 127f; stepSize = 1f; value = (glosnosc[g.nr] ?: 100).toFloat()
                contentDescription = "Głośność: ${g.nazwa}"
                addOnChangeListener { _, v, fromUser -> if (fromUser) { glosnosc[g.nr] = v.toInt(); zastosujPozniej() } }
            }
            suwaki[g.nr] = s
            l.addView(s)
        }

        // brzmienie, tempo, metronom
        naglowek("Brzmienie")
        brzmB = przycisk("", "obrys") { wybierzBrzmienie(false) }
        brzmMojeB = przycisk("", "obrys") { wybierzBrzmienie(true) }
        l.addView(brzmB); l.addView(brzmMojeB)
        l.addView(tekst("Brzmienia wbudowane w telefon (General MIDI). Własny SoundFont – w kolejnej wersji.",
            MR.style.TextAppearance_Material3_BodySmall, MR.attr.colorOnSurfaceVariant))
        naglowek("Tempo")
        tempoT = tekst("", MR.style.TextAppearance_Material3_BodyMedium)
        l.addView(tempoT)
        l.addView(Slider(this).apply {
            valueFrom = 50f; valueTo = 150f; stepSize = 5f; value = 100f
            contentDescription = "Tempo w procentach"
            addOnChangeListener { _, v, fromUser -> if (fromUser) { zmienTempo(v / 100.0) } }
        })
        l.addView(MaterialSwitch(this).apply {
            text = "Metronom (perkusja)"; isChecked = metronom
            setOnCheckedChangeListener { _, c -> metronom = c; prefs.edit().putBoolean("metronom", c).apply(); zastosujZaraz() }
        })

        // odtwarzanie – na dole, zawsze widoczne
        grajB = przycisk("▶  Graj", "wypelniony") { if (player == null) graj() else stop() }
        petlaBtn = przycisk("Pętla: A", "tonalny") { petla() }
        val od = przycisk("⏮", "tonalny") { player?.seekTo(if (petlaA >= 0) (petlaA / tempo).toInt() else 0) }
        pasek = SeekBar(this).apply {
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
            setPadding(dp(context, 12), dp(context, 4), dp(context, 12), dp(context, 8))
            addView(LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL; addView(pasek, LinearLayout.LayoutParams(0, -2, 1f)); addView(czasT) })
            addView(LinearLayout(context).apply {
                addView(od, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(context, 6) })
                addView(grajB, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(context, 6) })
                addView(petlaBtn, LinearLayout.LayoutParams(-2, -2))
            })
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(ScrollView(context).apply { addView(l) }, LinearLayout.LayoutParams(-1, 0, 1f))
            addView(dol, LinearLayout.LayoutParams(-1, -2))
        })
        odswiezOpisy()
    }

    private fun klucz(g: Midi.Glos) = g.rodzaj.ifEmpty { "#${g.nr}" }
    private fun mojGlos(): Midi.Glos? = midi.glosy.firstOrNull { it.kanal != 9 && klucz(it) == moj }

    private fun wybierzMoj(k: String) {
        moj = k
        prefs.edit().putString("moj", k).apply()
        trybMoj("glosniej")
        pokazSuwaki(); odswiezOpisy(); zastosujZaraz()
    }

    private fun trybMoj(tryb: String) {
        val m = mojGlos()?.nr
        midi.glosy.forEach { g ->
            glosnosc[g.nr] = when {
                g.kanal == 9 -> 100
                tryb == "wszystkie" || m == null -> 100
                tryb == "glosniej" -> if (g.nr == m) 127 else 45
                tryb == "tylko" -> if (g.nr == m) 110 else 0
                else -> if (g.nr == m) 0 else 100        // bez mojego
            }
        }
    }

    private fun pokazSuwaki() = suwaki.forEach { (nr, s) -> s.value = (glosnosc[nr] ?: 100).toFloat() }

    private fun odswiezOpisy() {
        mojeB.forEach { (k, b) -> b.isChecked = k == moj; b.alpha = if (k == moj) 1f else 0.6f
            b.text = (if (k == moj) "✓ " else "") + (midi.glosy.firstOrNull { klucz(it) == k }?.let { it.rodzaj.ifEmpty { it.nazwa.take(10) } } ?: k) }
        val nazwa = { p: Int -> Midi.BRZMIENIA.firstOrNull { it.second == p }?.first ?: "Jak w pliku" }
        brzmB.text = "🎼  Wszystkie głosy: ${nazwa(brzmienie)}"
        brzmMojeB.text = "🎤  Mój głos: " + if (brzmienieMoje < 0) "to samo brzmienie" else nazwa(brzmienieMoje)
        tempoT.text = "${(tempo * 100).toInt()}%"
        petlaBtn.text = when { petlaA < 0 -> "Pętla: A"; petlaB < 0 -> "Pętla: B"; else -> "Pętla ✕" }
    }

    private fun wybierzBrzmienie(mojGl: Boolean) {
        val lista = if (mojGl) listOf("To samo brzmienie" to -1) + Midi.BRZMIENIA.drop(1) else Midi.BRZMIENIA
        val teraz = if (mojGl) brzmienieMoje else brzmienie
        MaterialAlertDialogBuilder(this).setTitle(if (mojGl) "Brzmienie mojego głosu" else "Brzmienie głosów")
            .setSingleChoiceItems(lista.map { it.first }.toTypedArray(), lista.indexOfFirst { it.second == teraz }.coerceAtLeast(0)) { d, i ->
                if (mojGl) { brzmienieMoje = lista[i].second; prefs.edit().putInt("brzmienie_moje", brzmienieMoje).apply() }
                else { brzmienie = lista[i].second; prefs.edit().putInt("brzmienie", brzmienie).apply() }
                d.dismiss(); odswiezOpisy(); zastosujZaraz()
            }.setNegativeButton("Anuluj", null).show()
    }

    private fun zmienTempo(t: Double) {
        val p = player
        val pos = p?.runCatching { currentPosition.toLong() }?.getOrNull()
        val stare = tempo
        tempo = t
        odswiezOpisy()
        if (p != null && pos != null) { h.removeCallbacks(odswiez); h.postDelayed({ zastosuj((pos * stare / tempo).toLong()) }, 300) }
    }

    private fun ustaw() = Midi.Ustaw(
        glosnosc = HashMap(glosnosc),
        brzmienie = brzmienie.takeIf { it >= 0 },
        brzmienieMoje = mojGlos()?.let { g -> brzmienieMoje.takeIf { it >= 0 }?.let { g.nr to it } },
        tempo = tempo, metronom = metronom,
    )

    private fun plik(): File {
        nrPliku = 1 - nrPliku                               // na zmianę dwa pliki – odtwarzany nie jest nadpisywany
        return File(cacheDir, "proba_$nrPliku.mid").apply { writeBytes(midi.zapisz(ustaw())) }
    }

    private fun zastosujPozniej() { h.removeCallbacks(odswiez); h.postDelayed(odswiez, 350) }
    private fun zastosujZaraz() { h.removeCallbacks(odswiez); zastosuj() }

    /** Nowy plik z bieżącymi ustawieniami; jeśli gra – gra dalej od tego samego miejsca. */
    private fun zastosuj(od: Long? = null) {
        val p = player ?: return
        val pos = od ?: runCatching { p.currentPosition.toLong() }.getOrDefault(0L)
        start(pos)
    }

    private fun graj() = start(if (petlaA >= 0) (petlaA / tempo).toLong() else 0L)

    private fun start(odMs: Long) {
        val stary = player
        player = null
        stary?.runCatching { stop(); release() }
        try {
            player = MediaPlayer().apply {
                setDataSource(plik().absolutePath)
                setOnCompletionListener { if (petlaA >= 0) start((petlaA / tempo).toLong()) else stop() }
                prepare()
                if (odMs > 0) seekTo(odMs.toInt())
                start()
            }
            grajB.text = "■  Stop"
            h.removeCallbacks(tik); h.post(tik)
        } catch (e: Exception) {
            stop()
            Toast.makeText(this, "Nie udało się odtworzyć: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    private fun stop() {
        player?.runCatching { stop(); release() }
        player = null
        h.removeCallbacks(tik)
        if (::grajB.isInitialized) grajB.text = "▶  Graj"
    }

    private fun petla() {
        val pos = player?.runCatching { currentPosition.toLong() }?.getOrNull()
        when {
            petlaA < 0 -> if (pos == null) Toast.makeText(this, "Włącz odtwarzanie i dotknij w miejscu początku pętli.", Toast.LENGTH_SHORT).show()
                          else petlaA = (pos * tempo).toLong()
            petlaB < 0 -> if (pos != null && pos * tempo > petlaA + 500) petlaB = (pos * tempo).toLong()
                          else Toast.makeText(this, "Koniec pętli musi być po początku.", Toast.LENGTH_SHORT).show()
            else -> { petlaA = -1; petlaB = -1 }
        }
        odswiezOpisy()
    }

    private fun mmss(ms: Int) = "%d:%02d".format(ms / 60000, ms / 1000 % 60)

    override fun onPause() { stop(); super.onPause() }
    override fun onDestroy() { h.removeCallbacksAndMessages(null); super.onDestroy() }

    companion object {
        fun zPaczki(ctx: Context, p: Paczka, ref: Ref, nazwa: String, tytul: String) = ctx.startActivity(
            Intent(ctx, ProbaActivity::class.java).putExtra("paczka", p.file.absolutePath).putExtra("ref", ref.plik)
                .putExtra("sha", ref.sha256).putExtra("rozmiar", ref.rozmiar).putExtra("nazwa", nazwa).putExtra("tytul", tytul))

        fun zPliku(ctx: Context, f: File, nazwa: String, tytul: String) = ctx.startActivity(
            Intent(ctx, ProbaActivity::class.java).putExtra("plik", f.absolutePath).putExtra("nazwa", nazwa).putExtra("tytul", tytul))
    }
}
