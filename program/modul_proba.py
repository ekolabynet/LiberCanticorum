"""Próba (Rehearsal): odtwarzacz głosów z nut do ćwiczenia z chórem / scholą.

Głosy z pliku MuseScore / MusicXML (przez MIDI z MuseScore) albo z pliku MIDI:
  * mikser – każdy głos osobno (wł./wył., głośność, solo) i gotowe ustawienia („presety”):
    melodia, mój głos na tle harmonii, harmonia bez mojego głosu (minus jeden)…;
  * tempo, transpozycja, czyste brzmienie chóru „aa” / „uu” (wbudowane, bez SoundFontu) albo z SoundFontu;
  * metronom z metrum (z nut albo wybrane), odliczanie przed wejściem;
  * fragment A–B w pętli;
  * mikrofon: widmo barwy głosu na żywo (spektrogram z linią celu, harmoniczne, formanty, samogłoska,
    jasność, formant śpiewaczy, vibrato, intonacja względem nuty z partytury);
  * nagranie fragmentu z oceną intonacji i zapis (sam głos albo głos z podkładem; WAV albo do materiałów pieśni).

Dźwięk gra na żywo z gotowych „ścieżek” (po jednej na głos), więc mikser i metronom działają od razu,
bez ponownego przeliczania. Przeliczenie potrzebne jest tylko po zmianie tempa, transpozycji albo brzmienia.
Nagrania nie wychodzą z komputera.
"""
import collections
import io
import json
import math
import os
import threading
import time
import wave

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal, QSettings, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QImage, QPen, QFont, QPainterPath
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QCheckBox,
                               QComboBox, QSpinBox, QSlider, QProgressBar, QFileDialog, QMenu,
                               QInputDialog, QMessageBox, QSizePolicy, QToolButton)

SR = 22050
NOTE_NAMES = ["C", "Cis", "D", "Dis", "E", "F", "Fis", "G", "Gis", "A", "B", "H"]
METERS = [(2, 4), (3, 4), (4, 4), (5, 4), (6, 4), (2, 2), (3, 2), (3, 8), (6, 8), (9, 8), (12, 8)]


def _tr(s):
    try:
        import modul_i18n
        return modul_i18n.tr(s) or s
    except Exception:
        return s


def _tr_t(template, **kw):
    try:
        import modul_i18n
        t = modul_i18n.tr_template(template) or template
    except Exception:
        t = template
    for k, v in kw.items():
        t = t.replace("{" + k + "}", str(v))
    return t


NOTE_NAMES_INT = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "B♭", "B"]
GERMAN_NAMES = ('pl', 'de', 'cs', 'sk', 'hu', 'sl', 'hr', 'sr', 'nb', 'da', 'sv', 'fi', 'et', 'la')


def note_name(midi):
    m = int(round(midi))
    try:
        import modul_i18n
        names = NOTE_NAMES if modul_i18n.LANG in GERMAN_NAMES else NOTE_NAMES_INT
    except Exception:
        names = NOTE_NAMES
    return f"{names[m % 12]}{m // 12 - 1}"


def names_key(midi):
    import hashlib
    return "glosy_nazwy/" + hashlib.sha1(bytes(midi)).hexdigest()[:16]


def apply_saved_names(voices, midi, settings=None):
    """Nazwy głosów nadane przez użytkownika (zapamiętane dla tego pliku MIDI) – w miejsce nazw z pliku."""
    try:
        qs = settings or QSettings("LiberCanticorum", "LiberCanticorum")
        names = json.loads(qs.value(names_key(midi), "") or "[]")
    except Exception:
        return voices
    if len(names) == len(voices):
        for v, n in zip(voices, names):
            if n:
                v.name = n
    return voices


# ---------------- pierwszy dźwięk S A T B
SATB_RX = (('S', r"sopr|discant|cantus|^s(?:\b|\d)|^s\.|superius"),
           ('A', r"\balt|^a(?:\b|\d)|^a\.|contra"),
           ('T', r"tenor|^t(?:\b|\d)|^t\."),
           ('B', r"\bbas|bass|baryt|^b(?:\b|\d)|^b\."))


def satb_map(voices):
    """{'S': nr głosu, 'A': …, 'T': …, 'B': …} – według nazw głosów (Sopran, Alt, Tenor, Bas…),
    a gdy nazwy nic nie mówią – według wysokości głosów śpiewanych (od najwyższego)."""
    import re as _re
    sung = [i for i, v in enumerate(voices) if not v.chords and v.notes]
    out = {}
    for i in sung:
        n = (voices[i].name or "").strip().lower()
        for k, rx in SATB_RX:
            if k not in out and _re.search(rx, n):
                out[k] = i
                break
    if out:
        return out
    order = sorted(sung, key=lambda i: -voices[i].mean_pitch)
    keys = {1: "S", 2: "SA", 3: "SAB"}.get(len(order), "SATB")
    if len(order) > 4:                                  # więcej głosów: najwyższy, dwa środkowe, najniższy
        mid = len(order) // 2
        order = [order[0], order[mid - 1], order[mid], order[-1]]
    return dict(zip(keys, order))


def first_note(voice, at_s=0.0):
    """Pierwszy dźwięk głosu od chwili at_s (sekundy nut, tempo 100 %); przy akordzie – najwyższy."""
    best = None
    for st, dur, p, *_ in voice.notes:
        if st >= at_s - 0.05 and (best is None or st < best[0] - 1e-3 or (abs(st - best[0]) <= 1e-3 and p > best[1])):
            best = (st, p)
    return best[1] if best else None


def tones_buffer(pitches, instr='wb:aa', sf=None, dur=1.5, arpeggio=False, sr=SR):
    """Dźwięki do zaśpiewania: jeden albo kilka naraz; arpeggio – po kolei od najniższego, potem razem."""
    import modul_brzmienia as B
    pitches = [p for p in pitches if p is not None]
    if not pitches:
        return None
    segs = []
    if arpeggio and len(pitches) > 1:
        for k, p in enumerate(sorted(pitches)):
            segs.append(B.render_note(instr, p, 0.75, 90, sf, sr, seed=k))
    chord = None
    for k, p in enumerate(pitches):
        seg = B.render_note(instr, p, dur, 90, sf, sr, seed=100 + k)
        chord = seg if chord is None else (chord[:len(seg)] + seg[:len(chord)])
    segs.append(chord)
    buf = np.concatenate([np.asarray(x, np.float32) for x in segs])
    return (buf / max(1e-6, float(np.abs(buf).max())) * 0.7).astype(np.float32)


class StartNotes(QWidget):
    """Przyciski „Pierwszy dźwięk”: S A T B (każdy głos osobno) i „SATB” (po kolei, potem akord).
    source() → (głosy, transpozycja, od której sekundy nut, brzmienie, soundfont); play(bufor) – odtworzenie."""

    KEY = "pierwszy_dzwiek_brzmienie"

    def __init__(self, source, play, compact=False, parent=None, before_sound=None, settings=None):
        super().__init__(parent)
        self.source, self.play, self.before_sound = source, play, before_sound
        self.qs = settings or QSettings("LiberCanticorum", "LiberCanticorum")
        self._sf, self._sf_path = None, None
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pt: self._menu(self.mapToGlobal(pt)))
        outer = QHBoxLayout(self) if compact else QVBoxLayout(self)   # w panelu próby: napis nad przyciskami
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(3)
        lab = QLabel("🎵" if compact else _tr("🎵 Pierwszy dźwięk:"))
        lab.setToolTip(_tr("Pierwszy dźwięk każdego głosu – od początku albo od bieżącego miejsca w nutach"))
        outer.addWidget(lab)
        if compact:
            lay = outer
        else:
            lay = QHBoxLayout()
            lay.setSpacing(3)
            outer.addLayout(lay)
        self.btn = {}
        for k in "SATB":
            b = QPushButton(k)
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pt, b=b: self._menu(b.mapToGlobal(pt)))
            b.setMinimumWidth(40)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed) if not compact else None
            b.clicked.connect(lambda _=False, k=k: self.sound(k))
            lay.addWidget(b)
            self.btn[k] = b
        b = QPushButton("SATB")
        b.setContextMenuPolicy(Qt.CustomContextMenu)
        b.customContextMenuRequested.connect(lambda pt, b=b: self._menu(b.mapToGlobal(pt)))
        b.setToolTip(_tr("Wszystkie głosy: po kolei od basu, potem razem"))
        b.clicked.connect(lambda: self.sound(None))
        lay.addWidget(b)
        self.btn['all'] = b
        self._last = 'S'
        self.setToolTip(_tr("Prawy przycisk – brzmienie (domyślnie fortepian) i plik SoundFont"))
        self.refresh()

    # --- brzmienie: domyślnie fortepian (SoundFont), do zmiany w menu kontekstowym
    def instrument(self):
        return self.qs.value(self.KEY, "sf:0:0", type=str) or "sf:0:0"

    def soundfont(self):
        import modul_brzmienia as B
        path = self.qs.value("soundfont", "", type=str)
        if self._sf is None or self._sf_path != path:
            self._sf, self._sf_path = None, path
            for p in B.find_soundfonts(path or ""):
                try:
                    self._sf = B.load_soundfont(p)
                    break
                except Exception:
                    continue
        return self._sf

    def _menu(self, gpos):
        from PySide6.QtWidgets import QMenu
        import modul_brzmienia as B
        sf = self.soundfont()
        cur = self.instrument()
        m = QMenu(self)
        h = m.addAction(_tr("Brzmienie pierwszego dźwięku:"))
        h.setEnabled(False)
        items = []
        if sf is not None:
            items += [(f"♫ {_tr(label)}", f"sf:{bank}:{prog}") for bank, prog, label in B.GM_PRESETS
                      if sf.preset_name(bank, prog)]
            items.sort(key=lambda x: x[1] != "sf:0:0")       # fortepian na górze
        else:
            items.append((_tr("Fortepian (wbudowany – brak pliku SoundFont)"), "sf:0:0"))
        items += [(_tr(label), key) for key, label in B.BUILTIN]
        for label, key in items:
            a = m.addAction(label, lambda key=key: (self.qs.setValue(self.KEY, key), self.sound(self._last)))
            a.setCheckable(True)
            a.setChecked(key == cur)
        m.addSeparator()
        m.addAction(_tr("Plik SoundFont…") + (f"  ({os.path.basename(sf.path)})" if sf is not None else ""),
                    self._choose_sf)
        m.exec(gpos)

    def _choose_sf(self):
        path, _ = QFileDialog.getOpenFileName(self, _tr("Plik SoundFont"), os.path.expanduser("~"), "SoundFont (*.sf2 *.sf3)")
        if path:
            self.qs.setValue("soundfont", path)
            self._sf = None
            self.sound(self._last)

    def _notes(self):
        try:
            voices, tr, at, instr, sf = self.source()
        except Exception:
            return {}, None, None
        if not voices:
            return {}, instr, sf
        m = satb_map(voices)
        out = {}
        for start in ((at or 0.0, 0.0) if at else (0.0,)):     # za ostatnią nutą – od początku
            for k, i in m.items():
                p = first_note(voices[i], start)
                if p is not None:
                    out[k] = (p + (tr or 0), voices[i].name)
            if out:
                break
        return out, instr, sf

    def refresh(self):
        notes, _, _ = self._notes()
        for k in "SATB":
            b = self.btn[k]
            if k in notes:
                p, name = notes[k]
                b.setText(f"{k} {note_name(p)}")
                b.setToolTip(_tr_t("{a}: pierwszy dźwięk {b}", a=name, b=note_name(p)))
                b.setEnabled(True)
            else:
                b.setText(k)
                b.setToolTip(_tr("Nie ma takiego głosu w nutach"))
                b.setEnabled(False)
        self.btn['all'].setEnabled(len(notes) > 1)

    def sound(self, k):
        self._last = k
        if self.before_sound:
            self.before_sound()
        notes, _, _ = self._notes()
        instr, sf = self.instrument(), self.soundfont()
        self.refresh()
        if k is None:
            buf = tones_buffer([p for p, _ in notes.values()], instr, sf, arpeggio=True)
        else:
            buf = tones_buffer([notes[k][0]], instr, sf) if k in notes else None
        if buf is not None:
            self.play(buf)


def play_buffer(buf, sr=SR):
    """Krótki dźwięk bez odtwarzacza próby (np. w „Występie”)."""
    try:
        import sounddevice as sd
        sd.stop()
        sd.play(buf, sr)
        return True
    except Exception:
        return False


def hz_to_midi(f):
    return 69 + 12 * math.log2(f / 440.0)


def midi_to_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


# =====================================================================
# Metrum i uderzenia metronomu z pliku MIDI
# =====================================================================

def midi_beats(data, meter=None):
    """Uderzenia metronomu: ([(czas_s, akcent: 2 = „raz”, 3 = początek grupy w metrum złożonym, 1 = zwykłe)],
    metrum z pliku (licznik, mianownik)). meter – (licznik, mianownik) zamiast metrum z pliku.
    Metronom wybija jednostki z mianownika – w 6/8 sześć ósemek w takcie (akcent na 1., lżejszy na 4.); zmiany metrum
    w utworze (np. 3/4 → 6/8) obowiązują od taktu, w którym są zapisane."""
    import mido
    mid = mido.MidiFile(file=io.BytesIO(data))
    tpb = mid.ticks_per_beat
    tempos, sigs, end = [(0, 500000)], [], 0
    for tr in mid.tracks:
        tick = 0
        for msg in tr:
            tick += msg.time
            if msg.type == 'set_tempo':
                tempos.append((tick, msg.tempo))
            elif msg.type == 'time_signature':
                sigs.append((tick, msg.numerator, msg.denominator))
            elif msg.type in ('note_on', 'note_off'):
                end = max(end, tick)
    tempos.sort(key=lambda x: x[0])                      # stabilnie: tempo z pliku w ticku 0 zastępuje domyślne 120
    sigs = sorted({(t, n, d) for t, n, d in sigs})          # to samo metrum zapisane w kilku ścieżkach – raz
    dedup = []
    for t, n, d in sigs:
        if dedup and dedup[-1][0] == t:
            dedup[-1] = (t, n, d)
        else:
            dedup.append((t, n, d))
    sigs = dedup
    file_meter = (sigs[0][1], sigs[0][2]) if sigs else (4, 4)
    if meter:
        sigs = [(0, meter[0], meter[1])]
    elif not sigs or sigs[0][0] > 0:
        sigs = [(0, 4, 4)] + sigs
    pts, sec, last, cur = [], 0.0, 0, 500000                # mapa tempa: (tick, s, us/ćwierćnutę)
    for tk, tp in tempos:
        sec += (tk - last) * cur / tpb / 1e6
        pts.append((tk, sec, tp))
        last, cur = tk, tp

    def t2s(t):
        i = 0
        while i + 1 < len(pts) and pts[i + 1][0] <= t:
            i += 1
        tk, base, tp = pts[i]
        return base + (t - tk) * tp / tpb / 1e6

    beats = []
    for k, (start, num, den) in enumerate(sigs):
        stop = sigs[k + 1][0] if k + 1 < len(sigs) else end
        step = tpb * 4 / den                                # jednostka z mianownika (w 6/8 – ósemka)
        per_bar = num
        group = 3 if den >= 8 and num in (6, 9, 12) else 0  # metrum złożone: lżejszy akcent co 3 ósemki
        j, t = 0, float(start)
        while t < stop - 1e-6:
            k = j % per_bar
            beats.append((t2s(t), 2 if k == 0 else 3 if group and k % group == 0 else 1))
            j += 1
            t = start + j * step
    return beats, file_meter


def click_wave(accent, sr=SR):
    n = int(0.035 * sr)
    t = np.arange(n, dtype=np.float32) / sr
    f = 1760.0 if accent == 2 else 1480.0 if accent == 3 else 1175.0
    return (np.sin(2 * np.pi * f * t) * np.exp(-t * 90) * (1.0 if accent == 2 else 0.85 if accent == 3 else 0.7)).astype(np.float32)


# =====================================================================
# Ścieżki głosów (po jednej na głos) – liczone w tle
# =====================================================================

def render_stems(voices, tempo, transpose, instrument, sf=None, sr=SR, progress=None, cancel=None):
    """Każdy głos osobno: tablica (liczba głosów, próbki). Skala wspólna: wszystkie głosy razem nie przesterują."""
    import modul_brzmienia as B
    length = max((n[0] + n[1] for v in voices for n in v.notes), default=0) / tempo + 2.0
    N = int(length * sr) + 1
    stems = np.zeros((max(1, len(voices)), N), np.float32)
    total = sum(len(v.notes) for v in voices) or 1
    done = 0
    for i, v in enumerate(voices):
        instr = ('sf:0:19' if sf is not None else 'wb:proste') if v.chords else (v.instrument or instrument)
        gain = 0.55 if v.chords else 1.0
        for k, (start, dur, pitch, vel) in enumerate(v.notes):
            if cancel and cancel():
                return None
            s, d = start / tempo, max(0.03, dur / tempo)
            seg = B.render_note(instr, pitch + transpose, d, vel, sf, sr, seed=i * 1000 + k)
            a = int(s * sr)
            if a < N:
                stems[i, a:a + len(seg)] += seg[:N - a] * gain
            done += 1
            if progress and done % 30 == 0:
                progress(done / total)
    peak = float(np.abs(stems.sum(axis=0)).max()) if stems.size else 0
    if peak > 0:
        stems *= 0.85 / peak
    return stems


# =====================================================================
# Silnik odtwarzania: miksuje ścieżki na żywo (głośności i metronom zmieniają się od razu)
# =====================================================================

class Engine:
    def __init__(self):
        self.stems = None
        self.gains = np.zeros(0, np.float32)
        self.click = None
        self.click_gain = 0.0
        self.master = 1.0
        self.pos = 0                         # próbka
        self.playing = False
        self.loop = None                     # (a, b) w próbkach
        self.loop_on = False
        self.stop_at_b = False               # nagrywanie: koniec na B zamiast pętli
        self.preroll = None
        self.ppos = 0
        self.finished = False
        self.stream = None
        self.error = ""
        self.anchors = collections.deque(maxlen=64)   # (pozycja w ścieżkach, chwila usłyszenia bloku, próbki odliczania)
        self.start_pos = 0

    @property
    def length(self):
        return self.stems.shape[1] if self.stems is not None else 0

    def ensure_stream(self):
        if self.stream is not None:
            return True
        try:
            import sounddevice as sd
            self.stream = sd.OutputStream(samplerate=SR, channels=1, dtype='float32', blocksize=512,
                                          callback=self._cb)
            self.stream.start()
            return True
        except Exception as e:
            self.stream = None
            self.error = str(e)
            return False

    def audible_at(self, t_mono):
        """Miejsce w ścieżkach (próbka), które w chwili t_mono (time.monotonic) słychać z głośnika.
        Bloki dźwięku idą do karty z wyprzedzeniem (bufor), więc self.pos jest przed tym, co słychać."""
        if not self.playing or not self.anchors:
            return self.pos
        anc = list(self.anchors)
        a = anc[0]
        for x in anc:                        # ostatni blok, który już zaczął brzmieć
            if x[1] <= t_mono:
                a = x
        pos0, heard, pre = a
        if heard > t_mono:                   # jeszcze nic nie zabrzmiało (początek, odliczanie w buforze)
            return pos0
        p = pos0 + max(0.0, (t_mono - heard) * SR - pre)
        return int(min(p, max(0, self.length - 1)))

    def audible_pos(self):
        return self.audible_at(time.monotonic())

    def out_latency(self):
        try:
            return float(self.stream.latency) if self.stream is not None else 0.0
        except Exception:
            return 0.0

    def close(self):
        self.playing = False
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None

    def mix(self, a, b, gains=None, click=False):
        g = self.gains if gains is None else gains
        seg = g @ self.stems[:, a:b]
        if click and self.click is not None and self.click_gain > 0:
            seg = seg + self.click_gain * self.click[a:b]
        return seg

    def _cb(self, out, frames, time_info, status):
        now = time.monotonic()
        try:
            ahead = float(time_info.outputBufferDacTime - time_info.currentTime)
            if not 0.0 <= ahead < 2.0:
                raise ValueError
        except Exception:
            ahead = self.out_latency()
        buf = np.zeros(frames, np.float32)
        i = 0
        pre = self.preroll
        pre_in_block = 0
        if pre is not None and self.playing:
            pre_in_block = min(frames, len(pre) - self.ppos)
        self.anchors.append((self.pos, now + ahead, pre_in_block))
        if pre is not None and self.playing:
            take = pre[self.ppos:self.ppos + frames]
            buf[:len(take)] = take
            self.ppos += len(take)
            i = len(take)
            if self.ppos >= len(pre):
                self.preroll = None
        stems = self.stems
        while i < frames and self.playing and stems is not None:
            N = stems.shape[1]
            end = N
            if self.loop and (self.loop_on or self.stop_at_b):
                end = min(N, self.loop[1])
            n = min(frames - i, end - self.pos)
            if n <= 0:
                if self.loop and self.loop_on and not self.stop_at_b:
                    self.pos = self.loop[0]
                    continue
                self.playing = False
                self.finished = True
                break
            try:
                seg = self.mix(self.pos, self.pos + n, click=True)
            except Exception:
                seg = np.zeros(n, np.float32)
            buf[i:i + n] = seg
            self.pos += n
            i += n
        out[:, 0] = np.clip(buf * self.master, -1.0, 1.0)


# =====================================================================
# Analiza głosu: wysokość (YIN), widmo, formanty, barwa
# =====================================================================

def yin(x, sr, fmin=65.0, fmax=1100.0, thr=0.15):
    """Wysokość dźwięku metodą YIN: (Hz albo 0, pewność 0..1)."""
    x = np.asarray(x, np.float64)
    x = x - x.mean()
    N = len(x)
    W = N // 2
    tmax = min(W - 1, int(sr / fmin))
    tmin = max(2, int(sr / fmax))
    if tmax <= tmin + 2:
        return 0.0, 0.0
    nfft = 1 << int(math.ceil(math.log2(N + W)))
    acf = np.fft.irfft(np.fft.rfft(x, nfft) * np.conj(np.fft.rfft(x[:W], nfft)), nfft)[:tmax + 1]
    cs = np.concatenate([[0.0], np.cumsum(x * x)])
    e0 = cs[W]
    taus = np.arange(tmax + 1)
    et = cs[taus + W] - cs[taus]
    d = e0 + et - 2 * acf
    d[0] = 0
    cm = np.ones_like(d)
    run = np.cumsum(d[1:])
    cm[1:] = d[1:] * np.arange(1, tmax + 1) / np.maximum(run, 1e-12)
    cand = np.where(cm[tmin:] < thr)[0]
    if len(cand):
        t = cand[0] + tmin
        while t + 1 <= tmax and cm[t + 1] < cm[t]:
            t += 1
    else:
        t = int(np.argmin(cm[tmin:]) + tmin)
        if cm[t] > 0.35:
            return 0.0, 0.0
    # błąd „za wysoko”: przy mocnych wyższych harmonicznych (formant na 3.–4. harmonicznej) okres bywa
    # wykryty jako ułamek prawdziwego – sprawdź wielokrotności, wybierz wyraźnie lepszą
    best = t
    for k in (2, 3, 4):
        c0 = k * t
        if c0 + 2 > tmax:
            break
        j = c0 - 2 + int(np.argmin(cm[c0 - 2:c0 + 3]))
        if cm[j] < 0.6 * cm[best] and cm[j] < 0.12:
            best = j
    t = best
    if 1 <= t < tmax:
        a, b, c = cm[t - 1], cm[t], cm[t + 1]
        den = a - 2 * b + c
        shift = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
    else:
        shift = 0.0
    return sr / (t + shift), float(max(0.0, 1.0 - cm[t]))


def _lpc(x, order):
    r = np.correlate(x, x, 'full')[len(x) - 1:len(x) + order]
    if r[0] <= 0:
        return None
    a = np.zeros(order + 1)
    a[0] = 1.0
    e = r[0]
    for i in range(1, order + 1):
        k = -(r[i] + np.dot(a[1:i], r[i - 1:0:-1])) / e
        a[1:i + 1] = a[1:i + 1] + k * a[i - 1::-1][:i]
        e *= (1 - k * k)
        if e <= 0:
            return None
    return a


def formants(x, sr):
    """Dwa pierwsze formanty (Hz) metodą LPC na sygnale przefiltrowanym do 5 kHz."""
    fs = 10000.0
    X = np.fft.rfft(x * np.hanning(len(x)))
    f = np.fft.rfftfreq(len(x), 1 / sr)
    X[f > 4800] = 0
    y = np.fft.irfft(X, len(x))
    t_old = np.arange(len(y)) / sr
    t_new = np.arange(0, t_old[-1], 1 / fs)
    z = np.interp(t_new, t_old, y)
    if len(z) < 64:
        return None, None
    z = np.append(z[0], z[1:] - 0.94 * z[:-1]) * np.hamming(len(z))
    a = _lpc(z, 12)
    if a is None:
        return None, None
    roots = [r for r in np.roots(a) if r.imag > 0.01]
    cand = []
    for r in roots:
        fr = math.atan2(r.imag, r.real) * fs / (2 * math.pi)
        bw = -fs / math.pi * math.log(max(abs(r), 1e-9))
        if 200 < fr < 4000 and bw < 500:
            cand.append(fr)
    cand.sort()
    return (cand[0] if cand else None), (cand[1] if len(cand) > 1 else None)


VOWEL_TABLE = {'a': (780, 1300), 'e': (540, 1850), 'i': (310, 2350), 'y': (420, 1650), 'o': (520, 920), 'u': (340, 780)}


def guess_vowel(f1, f2):
    if not f1 or not f2:
        return None
    best, bd = None, 9e9
    for v, (a, b) in VOWEL_TABLE.items():
        d = (math.log(f1 / a)) ** 2 + 0.6 * (math.log(f2 / b)) ** 2
        if d < bd:
            best, bd = v, d
    return best if bd < 0.25 else None


def analyze(x, sr):
    """Analiza ramki z mikrofonu: głośność, wysokość, widmo i cechy barwy."""
    x = np.asarray(x, np.float32)
    out = {'db': -120.0, 'f0': 0.0, 'conf': 0.0}
    rms = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
    out['db'] = 20 * math.log10(max(rms, 1e-7))
    w = np.hanning(len(x))
    mag = np.abs(np.fft.rfft(x * w)) + 1e-9
    freqs = np.fft.rfftfreq(len(x), 1 / sr)
    out['freqs'], out['mag_db'] = freqs, 20 * np.log10(mag)
    if out['db'] < -55:
        return out
    f0, conf = yin(x, sr)
    out['f0'], out['conf'] = (f0, conf) if conf > 0.6 else (0.0, conf)
    band = (freqs > 70) & (freqs < 5000)
    p = mag[band] ** 2
    if p.sum() > 0:
        out['centroid'] = float((freqs[band] * p).sum() / p.sum())
        hi = p[freqs[band] >= 1500].sum()
        out['bright'] = float(10 * np.log10(max(hi, 1e-12) / max(p.sum() - hi, 1e-12)))
        sf_band = (freqs > 2400) & (freqs < 3600)
        out['singer'] = float((mag[sf_band] ** 2).sum() / p.sum())
    if out['f0']:
        f0 = out['f0']
        harm = []
        for k in range(1, 11):
            fk = k * f0
            if fk > sr / 2 - 100:
                break
            sel = (freqs > fk * 0.97) & (freqs < fk * 1.03)
            harm.append(float(20 * np.log10(mag[sel].max())) if sel.any() else -120.0)
        out['harm'] = harm
        if len(harm) >= 2 and f0 < 250:          # H2 poniżej 1. formantu – wtedy H1–H2 mówi o sposobie emisji
            out['h1h2'] = harm[0] - harm[1]
        if f0 < 420:                          # formanty wysokich głosów są niepewne (harmoniczne za rzadko)
            f1, f2 = formants(x, sr)
            out['f1'], out['f2'] = f1, f2
            out['vowel'] = guess_vowel(f1, f2)
    return out


def vibrato(hist):
    """Vibrato z historii wysokości [(czas, midi)]: (częstotliwość Hz, zakres ± centy) albo None."""
    if len(hist) < 12:
        return None
    t = np.array([h[0] for h in hist])
    m = np.array([h[1] for h in hist]) * 100.0
    if t[-1] - t[0] < 0.6 or np.max(np.diff(t)) > 0.2:
        return None
    m = m - np.polyval(np.polyfit(t, m, 1), t)
    zc = np.sum(np.diff(np.sign(m)) != 0)
    rate = zc / 2 / (t[-1] - t[0])
    ext = (np.percentile(m, 95) - np.percentile(m, 5)) / 2
    if 3.5 < rate < 9 and ext > 12:
        return rate, ext
    return None


def fold_cents(c):
    """Odchyłka w centach sprowadzona do ±600 (ten sam dźwięk w innej oktawie – np. tenor śpiewa partię sopranu)."""
    return (c + 600) % 1200 - 600


def intonation_report(rec, rsr, target_at, t0):
    """Ocena intonacji nagrania: target_at(czas odtwarzania) → midi celu albo None; t0 – czas odtwarzania próbki 0."""
    hop, win = int(0.04 * rsr), int(0.05 * rsr) * 2
    devs, bad = [], []
    for s in range(0, max(0, len(rec) - win), hop):
        fr = rec[s:s + win]
        if 20 * math.log10(max(float(np.sqrt(np.mean(fr * fr))), 1e-7)) < -45:
            continue
        f0, conf = yin(fr, rsr)
        if not f0 or conf < 0.7:
            continue
        tt = t0 + (s + win / 2) / rsr
        tgt = target_at(tt)
        if tgt is None:
            continue
        c = fold_cents((hz_to_midi(f0) - tgt) * 100)
        devs.append(c)
        if abs(c) > 50:
            bad.append(tt)
    if len(devs) < 10:
        return None
    d = np.array(devs)
    good = float(np.mean(np.abs(d) <= 25)) * 100
    mean = float(np.median(d))
    worst = None
    if bad:                                   # najgęstsze miejsce błędów (okno 3 s)
        b = np.array(bad)
        cnt = [(np.sum((b >= x) & (b < x + 3)), x) for x in b]
        worst = max(cnt)[1]
    return {'good': good, 'mean': mean, 'n': len(devs), 'worst': worst}


def write_wav(path_or_file, buf, sr):
    pcm = (np.clip(buf, -1, 1) * 32767).astype('<i2')
    with wave.open(path_or_file, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm.tobytes())


def wav_bytes(buf, sr):
    bio = io.BytesIO()
    write_wav(bio, buf, sr)
    return bio.getvalue()


def resample(x, sr_from, sr_to):
    if sr_from == sr_to or len(x) == 0:
        return np.asarray(x, np.float32)
    n = int(len(x) * sr_to / sr_from)
    return np.interp(np.arange(n) * sr_from / sr_to, np.arange(len(x)), x).astype(np.float32)


# =====================================================================
# Widok barwy: spektrogram z linią celu, widmo chwilowe, opis barwy
# =====================================================================

def _palette():
    lut = []
    stops = [(0.0, (14, 12, 30)), (0.3, (60, 30, 110)), (0.55, (170, 50, 110)), (0.75, (240, 120, 40)),
             (1.0, (255, 240, 160))]
    for i in range(256):
        x = i / 255
        for (a, ca), (b, cb) in zip(stops, stops[1:]):
            if a <= x <= b:
                u = (x - a) / (b - a)
                c = [int(ca[j] + (cb[j] - ca[j]) * u) for j in range(3)]
                break
        lut.append((255 << 24) | (c[0] << 16) | (c[1] << 8) | c[2])
    return np.array(lut, np.uint32)


class TimbreView(QWidget):
    """Spektrogram głosu (oś częstotliwości logarytmiczna) z nałożonymi: linią podstawowej i harmonicznymi nuty
    z partytury (cel), wykrytą wysokością; pod spodem widmo chwilowe z formantami; obok opis barwy i intonacji."""

    FMIN, FMAX, H, W = 70.0, 5000.0, 140, 400

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.lut = _palette()
        self.img = np.full((self.H, self.W), self.lut[0], np.uint32)
        self.f0_col = np.zeros(self.W)                    # wykryta wysokość (Hz) w kolumnie
        self.tg_col = np.zeros(self.W)                    # cel (Hz) w kolumnie
        self.rows_f = np.exp(np.linspace(math.log(self.FMAX), math.log(self.FMIN), self.H))
        self.ref = -30.0
        self.last = None
        self.target = None
        self.info = {}
        self.active = False

    def y_of(self, f, h):
        f = min(max(f, self.FMIN), self.FMAX)
        return h * (math.log(self.FMAX) - math.log(f)) / (math.log(self.FMAX) - math.log(self.FMIN))

    def push(self, a, target_midi=None):
        self.active = True
        self.last, self.target = a, target_midi
        col = np.interp(self.rows_f, a['freqs'], a['mag_db'])
        self.ref = max(self.ref - 0.3, float(col.max()))
        v = np.clip((col - (self.ref - 65)) / 65, 0, 1)
        self.img = np.roll(self.img, -1, axis=1)
        self.img[:, -1] = self.lut[(v * 255).astype(int)]
        self.f0_col = np.roll(self.f0_col, -1)
        self.f0_col[-1] = a.get('f0') or 0
        self.tg_col = np.roll(self.tg_col, -1)
        self.tg_col[-1] = midi_to_hz(target_midi) if target_midi is not None else 0
        self.update()

    def reset(self):
        self.img[:] = self.lut[0]
        self.f0_col[:] = 0
        self.tg_col[:] = 0
        self.last, self.active = None, False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(14, 12, 30))
        sh = int(h * 0.58)                                  # spektrogram
        qi = QImage(self.img.tobytes(), self.W, self.H, self.W * 4, QImage.Format_ARGB32)
        p.drawImage(QRectF(0, 0, w, sh), qi)
        cw = w / self.W
        # siatka: dźwięki C
        p.setFont(QFont(self.font().family(), 7))
        for m in range(36, 97, 12):
            f = midi_to_hz(m)
            if self.FMIN < f < self.FMAX:
                y = self.y_of(f, sh)
                p.setPen(QPen(QColor(255, 255, 255, 40), 1))
                p.drawLine(QPointF(0, y), QPointF(w, y))
                p.setPen(QColor(255, 255, 255, 120))
                p.drawText(QPointF(2, y - 2), note_name(m))
        # cel: podstawowa i harmoniczne nuty z partytury – głos „układa się” na tych liniach
        for k in range(1, 7):
            pen = QPen(QColor(90, 230, 140, 200 if k == 1 else 70), 2 if k == 1 else 1)
            p.setPen(pen)
            for i in range(self.W):
                if self.tg_col[i] > 0:
                    y = self.y_of(self.tg_col[i] * k, sh)
                    p.drawLine(QPointF(i * cw, y), QPointF((i + 1) * cw, y))
        # wykryta wysokość
        p.setPen(Qt.NoPen)
        for i in range(self.W):
            f = self.f0_col[i]
            if f > 0:
                tg = self.tg_col[i]
                col = QColor(255, 255, 255)
                if tg > 0:
                    c = abs(fold_cents(1200 * math.log2(f / tg)))
                    col = QColor(90, 230, 140) if c <= 25 else QColor(250, 210, 70) if c <= 50 else QColor(250, 90, 80)
                p.setBrush(col)
                p.drawEllipse(QPointF((i + 0.5) * cw, self.y_of(f, sh)), 2.2, 2.2)
        # widmo chwilowe
        top = sh + 4
        sp_h = h - top - 2
        p.fillRect(QRectF(0, top, w, sp_h), QColor(22, 20, 44))

        def xf(f):
            return w * (math.log(f) - math.log(self.FMIN)) / (math.log(self.FMAX) - math.log(self.FMIN))
        p.fillRect(QRectF(xf(2400), top, xf(3600) - xf(2400), sp_h), QColor(240, 120, 40, 40))
        p.setPen(QColor(255, 255, 255, 110))
        for f, lab in ((100, "100"), (250, "250"), (500, "500"), (1000, "1k"), (2000, "2k"), (3000, "3k")):
            p.drawText(QPointF(xf(f) + 2, h - 4), lab)
        a = self.last
        if a is not None and 'mag_db' in a:
            fx = np.exp(np.linspace(math.log(self.FMIN), math.log(self.FMAX), 240))
            yv = np.interp(fx, a['freqs'], a['mag_db'])
            mx = float(yv.max())
            path = QPainterPath()
            for j, (f, v) in enumerate(zip(fx, yv)):
                y = top + sp_h * (1 - max(0.0, min(1.0, (v - (mx - 60)) / 60)))
                pt = QPointF(xf(f), y)
                path.moveTo(pt) if j == 0 else path.lineTo(pt)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(150, 200, 255), 1.5))
            p.drawPath(path)
            if a.get('f0'):
                p.setPen(QPen(QColor(255, 255, 255, 90), 1, Qt.DashLine))
                for k in range(1, 11):
                    fk = a['f0'] * k
                    if fk < self.FMAX:
                        p.drawLine(QPointF(xf(fk), top), QPointF(xf(fk), top + sp_h))
            for key, lab in (('f1', "F1"), ('f2', "F2")):
                f = a.get(key)
                if f:
                    p.setPen(QPen(QColor(250, 210, 70), 2))
                    p.drawLine(QPointF(xf(f), top), QPointF(xf(f), top + sp_h))
                    p.drawText(QPointF(xf(f) + 3, top + 12), lab)
        # opis
        p.setPen(QColor(255, 255, 255))
        if not self.active:
            p.setFont(QFont(self.font().family(), 10))
            p.drawText(QRectF(10, 10, w - 20, sh - 20), Qt.AlignCenter | Qt.TextWordWrap,
                       _tr("Włącz „🎤 Mikrofon”, żeby zobaczyć barwę i intonację głosu.\n"
                           "Zielone linie – nuta z partytury i jej harmoniczne; kropki – Twój głos."))
            p.end()
            return
        lines = self.info.get('lines') or []
        big = self.info.get('big')
        if big or lines:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(QRectF(26, 2, 330, 34 + 14 * len(lines)), 6, 6)
        if big:
            p.setFont(QFont(self.font().family(), 15, QFont.Bold))
            p.setPen(QColor(*self.info.get('big_col', (255, 255, 255))))
            p.drawText(QRectF(34, 4, 320, 26), Qt.AlignLeft, big)
        p.setFont(QFont(self.font().family(), 8))
        p.setPen(QColor(255, 255, 255, 220))
        for j, ln in enumerate(lines):
            p.drawText(QRectF(34, 32 + j * 14, 320, 14), Qt.AlignLeft, ln)
        p.end()


# =====================================================================
# Panel próby
# =====================================================================

class Section(QWidget):
    """Część panelu, którą można zwinąć kliknięciem w nagłówek (stan zapamiętany)."""

    def __init__(self, title, key, default_open=True, settings=None):
        super().__init__()
        self.qs, self.key = settings, key
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(2)
        self.head = QToolButton()
        self.head.setObjectName("sectionHead")
        self.head.setText(title)
        self.head.setCheckable(True)
        self.head.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.head.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.head.setToolTip("Kliknij, żeby zwinąć albo rozwinąć tę część")
        lay.addWidget(self.head)
        self.body = QWidget()
        self.body.setObjectName("sectionBody")
        lay.addWidget(self.body)
        on = settings.value(f"proba_sekcja/{key}", default_open, type=bool) if settings is not None else default_open
        self.head.toggled.connect(self._set)
        self.head.setChecked(on)
        self._set(on)

    def _set(self, on):
        self.body.setVisible(on)
        self.head.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        if self.qs is not None:
            self.qs.setValue(f"proba_sekcja/{self.key}", on)


PANEL_STYLE = """
RehearsalPanel, RehearsalPanel QLabel { font-size: 12pt; }
RehearsalPanel QLabel#panelTitle { font-size: 13pt; font-weight: bold; }
RehearsalPanel QPushButton, RehearsalPanel QToolButton { min-height: 40px; font-size: 12pt; padding: 2px 8px; }
RehearsalPanel QPushButton#big { min-height: 56px; font-size: 16pt; font-weight: bold; }
RehearsalPanel QToolButton#sectionHead { min-height: 38px; font-size: 13pt; font-weight: bold; text-align: left;
    border: none; border-bottom: 2px solid #c9b896; background: transparent; }
RehearsalPanel QComboBox { min-height: 40px; font-size: 12pt; }
RehearsalPanel QComboBox QAbstractItemView { font-size: 14pt; }
RehearsalPanel QComboBox#preset { min-height: 48px; font-size: 14pt; font-weight: bold; }
RehearsalPanel QSpinBox { min-height: 40px; font-size: 13pt; }
RehearsalPanel QSpinBox::up-button, RehearsalPanel QSpinBox::down-button { width: 28px; }
RehearsalPanel QCheckBox { font-size: 13pt; min-height: 36px; }
RehearsalPanel QCheckBox::indicator { width: 24px; height: 24px; }
RehearsalPanel QSlider { min-height: 34px; }
RehearsalPanel QSlider::groove:horizontal { height: 10px; border-radius: 5px; background: #d8ccb4; }
RehearsalPanel QSlider::handle:horizontal { width: 26px; margin: -9px 0; border-radius: 13px; background: #8a5a2b; }
RehearsalPanel QSlider::sub-page:horizontal { background: #b8894f; border-radius: 5px; }
"""


def panel_style(scale=1.0):
    """Styl panelu w danej skali (wszystkie wielkości w px i pt mnożone; cienkie linie zostają)."""
    import re

    def mul(m):
        v = float(m.group(1))
        if m.group(2) == 'px' and abs(v) <= 2:
            return m.group(0)
        out = v * scale
        return f"{out:.1f}{m.group(2)}" if m.group(2) == 'pt' else f"{int(round(out))}{m.group(2)}"
    return re.sub(r"(-?\d+(?:\.\d+)?)(px|pt)", mul, PANEL_STYLE)


class RehearsalPanel(QWidget):
    position = Signal(float)                 # czas w nutach (ms) – dla kursora w partyturze
    _rendered = Signal(object, object)       # (klucz, ścieżki)
    _progress = Signal(float)
    mic_changed = Signal(bool)
    zoom_changed = Signal(float)             # nowa skala panelu – widok obok może poszerzyć miejsce na panel               # mikrofon wł./wył. (widok barwy może stać gdzie indziej)

    PRESETS = [("all", "Wszystkie głosy"), ("melody", "Melodia"), ("mine_bg", "Mój głos na tle harmonii"),
               ("minus", "Harmonia bez mojego głosu (minus jeden)"), ("mine", "Tylko mój głos"),
               ("melody_chords", "Melodia z akordami")]

    def __init__(self, settings=None, on_save_to_song=None):
        super().__init__()
        self.qs = settings or QSettings("LiberCanticorum", "LiberCanticorum")
        self.on_save_to_song = on_save_to_song
        self.eng = Engine()
        self.voices, self.raw, self.data, self.beats, self.file_meter = [], [], None, [], (4, 4)
        self.bpm0 = 120.0
        self.stem_key, self.want_key = None, None
        self.sf = None
        self.rows = []
        self._cancel = False
        self.mic = None
        self.mic_sr = 44100
        self.mic_buf = collections.deque(maxlen=64)
        self.mic_lock = threading.Lock()
        self.recording = False
        self.rec_chunks = []
        self.rec_t0 = None
        self.rec = None
        self.pitch_hist = collections.deque(maxlen=60)
        self._rendered.connect(self._on_rendered)
        self._progress.connect(lambda f: self.status.setText(_tr_t("Przygotowuję głosy… {n}%", n=int(f * 100))))
        self._build()
        self.timer = QTimer(self, interval=25, timeout=self._tick)
        self.ana_timer = QTimer(self, interval=60, timeout=self._analyze_tick)
        self.render_timer = QTimer(self, singleShot=True, interval=350, timeout=self._start_render)
        self._set_enabled(False)

    # ---------------- budowa
    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 0, 0, 0)
        lay.setSpacing(5)
        zrow = QHBoxLayout()                          # wielkość całego panelu (przyciski, pismo, suwaki)
        zl = QLabel("🔍")
        zl.setToolTip("Wielkość panelu: przyciski, pismo i suwaki")
        zrow.addWidget(zl)
        self.zoom = QSlider(Qt.Horizontal, minimum=60, maximum=200, singleStep=5, pageStep=10)
        self.zoom.setToolTip("Wielkość panelu: przyciski, pismo i suwaki")
        self.zoom.setValue(int(self.qs.value("proba_skala", 100)))
        zrow.addWidget(self.zoom, 1)
        self.zoom_lbl = QLabel()
        self.zoom_lbl.setMinimumWidth(48)
        zrow.addWidget(self.zoom_lbl)
        lay.addLayout(zrow)
        self._zoom_timer = QTimer(self, singleShot=True, interval=120, timeout=self._apply_zoom)
        self.zoom.valueChanged.connect(lambda v: (self.zoom_lbl.setText(f"{v}%"), self._zoom_timer.start()))
        self.zoom_lbl.setText(f"{self.zoom.value()}%")
        self._apply_zoom()
        self.title = QLabel(_tr("Próba – głosy z nut"))
        self.title.setObjectName("panelTitle")
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #7a6a55;")
        lay.addWidget(self.status)

        # transport
        tb = Section("▶ Odtwarzanie", "transport", True, self.qs)
        tl = QVBoxLayout(tb.body)
        row = QHBoxLayout()
        self.b_play = QPushButton("▶ Odtwórz")
        self.b_play.setObjectName("big")
        self.b_play.setToolTip("Odtwórz / pauza (spacja)")
        self.b_play.clicked.connect(self.toggle)
        row.addWidget(self.b_play, 1)
        b = QPushButton("⏮")
        b.setToolTip("Na początek (albo do A)")
        b.clicked.connect(self.rewind)
        row.addWidget(b)
        tl.addLayout(row)
        self.start_notes = StartNotes(self._start_source, self._play_tones, settings=self.qs)
        tl.addWidget(self.start_notes)
        self.slider = QSlider(Qt.Horizontal, minimum=0, maximum=1000)
        self.slider.sliderReleased.connect(lambda: self.seek_s(self.slider.value() / 1000 * self.total_s()))
        tl.addWidget(self.slider)
        row = QHBoxLayout()
        self.time_lbl = QLabel("0:00 / 0:00")
        row.addWidget(self.time_lbl, 1)
        for txt, tip, fn in (("A", "Początek fragmentu – w bieżącym miejscu", self.set_a),
                             ("B", "Koniec fragmentu – w bieżącym miejscu", self.set_b)):
            b = QPushButton(txt)
            b.setMinimumWidth(48)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        self.b_loop = QPushButton("🔁")
        self.b_loop.setCheckable(True)
        self.b_loop.setMinimumWidth(52)
        self.b_loop.setToolTip("Powtarzaj fragment A–B w pętli")
        self.b_loop.toggled.connect(lambda on: setattr(self.eng, 'loop_on', on))
        row.addWidget(self.b_loop)
        b = QPushButton("✕")
        b.setMinimumWidth(48)
        b.setToolTip("Usuń fragment A–B")
        b.clicked.connect(self.clear_ab)
        row.addWidget(b)
        tl.addLayout(row)
        self.ab_lbl = QLabel()
        self.ab_lbl.setStyleSheet("color: #7a6a55;")
        tl.addWidget(self.ab_lbl)
        row = QHBoxLayout()
        ll = QLabel("Kursor w nutach przed dźwiękiem:")
        ll.setWordWrap(True)
        row.addWidget(ll, 1)
        self.lead = QSpinBox(minimum=-500, maximum=800, singleStep=20, suffix=" ms")
        self.lead.setToolTip("O ile kursor w nutach ma wyprzedzać to, co słychać (żeby zdążyć przeczytać nutę).\n"
                             "Ujemna wartość – kursor później (np. przy głośnikach Bluetooth z dużym opóźnieniem).")
        self.lead.setValue(int(self.qs.value("proba_lead2", 0)))     # 0 = kursor dokładnie z tym, co słychać
        self.lead.valueChanged.connect(lambda v: self.qs.setValue("proba_lead2", v))
        row.addWidget(self.lead)
        row.addStretch(1)
        self._lead_row = row                         # trafia do części „Tempo…” (dokładne ustawienie)
        self.lead_lbl = QLabel()
        self.lead_lbl.setStyleSheet("color: #7a6a55;")
        tl.addWidget(self.lead_lbl)
        row = QHBoxLayout()                          # szybka poprawka w trakcie grania: dwa duże przyciski
        for txt, d, tip in (("⏪ za szybko", -50, "Kursor w nutach jest przed dźwiękiem – cofnij go o 50 ms (kliknij kilka razy)"),
                            ("za wolno ⏩", 50, "Kursor w nutach spóźnia się za dźwiękiem – przyspiesz go o 50 ms")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, d=d: self.lead.setValue(self.lead.value() + d))
            row.addWidget(b)
        tl.addLayout(row)
        self.lead.valueChanged.connect(self._lead_text)
        self._lead_text()

        # tempo, strój, brzmienie
        gb = Section("🎚 Tempo, transpozycja, brzmienie", "tempo", True, self.qs)
        g = QGridLayout(gb.body)
        g.addWidget(QLabel("Tempo:"), 0, 0)
        self.tempo = QSpinBox(minimum=30, maximum=200, value=100, suffix=" %", singleStep=5)
        self.tempo.valueChanged.connect(self._sound_changed)
        g.addWidget(self.tempo, 0, 1)
        self.bpm_lbl = QLabel()
        g.addWidget(self.bpm_lbl, 0, 2)
        g.addWidget(QLabel("Transpozycja:"), 1, 0)
        self.transpose = QSpinBox(minimum=-12, maximum=12, value=0, suffix=" " + _tr("półt."))
        self.transpose.setToolTip("Podnieś albo obniż wszystkie głosy (półtony) – np. pod skalę scholi")
        self.transpose.valueChanged.connect(self._sound_changed)
        g.addWidget(self.transpose, 1, 1)
        self.key_lbl = QLabel()
        g.addWidget(self.key_lbl, 1, 2)
        g.addWidget(QLabel("Brzmienie:"), 2, 0)
        self.instr = QComboBox()
        self.instr.currentIndexChanged.connect(self._instr_changed)
        g.addWidget(self.instr, 2, 1, 1, 2)
        self.sf_btn = QPushButton("SoundFont…")
        self.sf_btn.setToolTip("Plik .sf2 / .sf3 z prawdziwymi próbkami chóru i organów (opcjonalnie)")
        self.sf_btn.clicked.connect(self._choose_sf)
        g.addWidget(self.sf_btn, 3, 1, 1, 2)
        g.addLayout(self._lead_row, 4, 0, 1, 3)

        # metronom
        mb = Section("🥁 Metronom", "metronom", False, self.qs)
        m = QGridLayout(mb.body)
        self.met_on = QCheckBox("Włączony")
        self.met_on.setChecked(self.qs.value("proba_met", False, type=bool))
        self.met_on.toggled.connect(self._met_changed)
        m.addWidget(self.met_on, 0, 0)
        self.meter = QComboBox()
        self.meter.setToolTip("Metrum: z nut albo wybrane (akcent na „raz”)")
        self.meter.addItem("Metrum z nut", None)
        for num, den in METERS:
            self.meter.addItem(f"{num}/{den}", (num, den))
        self.meter.currentIndexChanged.connect(self._meter_changed)
        m.addWidget(self.meter, 0, 1)
        m.addWidget(QLabel("Głośność:"), 1, 0)
        self.met_vol = QSlider(Qt.Horizontal, minimum=0, maximum=100)
        self.met_vol.setValue(int(self.qs.value("proba_met_vol", 60)))
        self.met_vol.valueChanged.connect(self._met_changed)
        m.addWidget(self.met_vol, 1, 1)
        m.addWidget(QLabel("Odliczanie:"), 2, 0)
        self.count_in = QComboBox()
        for txt, n in (("bez odliczania", 0), ("1 takt", 1), ("2 takty", 2)):
            self.count_in.addItem(txt, n)
        self.count_in.setToolTip("Kliknięcia metronomu przed wejściem (także przy nagrywaniu)")
        self.count_in.setCurrentIndex(int(self.qs.value("proba_count_in", 1)))
        self.count_in.currentIndexChanged.connect(lambda i: self.qs.setValue("proba_count_in", i))
        m.addWidget(self.count_in, 2, 1)

        # mikser
        xb = Section("🎛 Mikser głosów", "mikser", True, self.qs)
        x = QVBoxLayout(xb.body)
        row = QHBoxLayout()
        row.addWidget(QLabel("Mój głos:"))
        self.mine = QComboBox()
        self.mine.setProperty("i18n_no", True)
        self.mine.setToolTip("Głos, który ćwiczysz – dla ustawień „mój głos…” i dla linii celu w widmie")
        self.mine.currentIndexChanged.connect(self._mine_changed)
        row.addWidget(self.mine, 1)
        x.addLayout(row)
        row = QHBoxLayout()
        self.preset = QComboBox()
        self.preset.setObjectName("preset")
        self.preset.setToolTip("Gotowe ustawienia miksera")
        self.preset.activated.connect(self._preset_chosen)
        row.addWidget(self.preset, 1)
        b = QToolButton()
        b.setText("💾")
        b.setToolTip("Zapisz bieżące ustawienie miksera jako własne")
        b.clicked.connect(self._save_preset)
        row.addWidget(b)
        b = QToolButton()
        b.setText("🗑")
        b.setToolTip("Usuń wybrane własne ustawienie")
        b.clicked.connect(self._del_preset)
        row.addWidget(b)
        x.addLayout(row)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(4)
        self.grid.setVerticalSpacing(2)
        x.addLayout(self.grid)
        b = QPushButton("✎ Nazwij głosy S A T B (według wysokości)")
        b.setToolTip("Gdy w pliku głosy nazywają się dziwnie (np. „Trombone”) – nazwy według wysokości; "
                     "pojedynczy głos: ✎ przy nim albo prawy przycisk na nazwie")
        b.clicked.connect(self.name_satb)
        x.addWidget(b)
        row = QHBoxLayout()
        row.addWidget(QLabel("Całość:"))
        self.master = QSlider(Qt.Horizontal, minimum=0, maximum=150, value=100)
        self.master.valueChanged.connect(lambda v: setattr(self.eng, 'master', v / 100))
        row.addWidget(self.master, 1)
        x.addLayout(row)

        # mikrofon, barwa, nagranie
        rb = Section("🎤 Głos: barwa, intonacja, nagranie", "glos", False, self.qs)
        r = QVBoxLayout(rb.body)
        row = QHBoxLayout()
        self.b_mic = QPushButton("🎤 Mikrofon")
        self.b_mic.setCheckable(True)
        self.b_mic.setToolTip("Słuchaj mikrofonu: widmo barwy i intonacja na żywo (nic nie jest zapisywane bez „Nagraj”)")
        self.b_mic.toggled.connect(self._mic_toggled)
        row.addWidget(self.b_mic)
        self.dev = QComboBox()
        self.dev.setProperty("i18n_no", True)
        self.dev.setToolTip("Mikrofon")
        row.addWidget(self.dev, 1)
        r.addLayout(row)
        self.level = QProgressBar()
        self.level.setRange(0, 60)
        self.level.setTextVisible(False)
        self.level.setFixedHeight(7)
        r.addWidget(self.level)
        self.view = TimbreView()
        r.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.b_rec = QPushButton("⏺ Nagraj")
        self.b_rec.setCheckable(True)
        self.b_rec.setToolTip("Nagraj swój głos razem z odtwarzaniem – od A do B (albo od bieżącego miejsca)\n"
                              "z odliczaniem metronomu; po nagraniu – ocena intonacji")
        self.b_rec.toggled.connect(self._rec_toggled)
        row.addWidget(self.b_rec)
        self.b_hear = QPushButton("▶ Odsłuchaj")
        self.b_hear.setToolTip("Odsłuchaj nagranie z podkładem (bieżące ustawienie miksera)")
        self.b_hear.clicked.connect(self._hear)
        row.addWidget(self.b_hear)
        self.b_save = QPushButton("💾 Zapisz…")
        self.b_save.clicked.connect(self._save_menu)
        row.addWidget(self.b_save)
        r.addLayout(row)
        self.rec_lbl = QLabel()
        self.rec_lbl.setWordWrap(True)
        r.addWidget(self.rec_lbl)
        for sec in (tb, xb, gb, mb, rb):            # najczęściej używane na górze; każdą część można zwinąć
            lay.addWidget(sec)
        lay.addStretch(1)
        self.b_hear.setEnabled(False)
        self.b_save.setEnabled(False)
        self._load_sf(self.qs.value("soundfont", ""))
        self._fill_devices()

    # ---------------- dane
    def clear(self, msg=""):
        self.stop()
        self.data = None
        self.voices, self.raw, self.beats = [], [], []
        self.eng.stems = None
        self.stem_key = None
        self.title.setText(_tr("Próba – głosy z nut"))
        self.status.setText(msg)
        self._rebuild_mixer()
        self._set_enabled(False)

    def set_source(self, data, title="", key=None):
        """Głosy z pliku MIDI (z nut MuseScore / MusicXML albo .mid)."""
        import modul_nuty as mn
        if key is not None and key == getattr(self, '_src_key', None) and self.voices:
            return
        self.stop()
        self._src_key = key
        try:
            self.raw, _ = mn.load_midi(data)
            self.voices = apply_saved_names(mn.prepare_voices(self.raw, split=True), data, self.qs)
            self.beats, self.file_meter = midi_beats(data)
            self.bpm0, _ = mn.midi_bpm(data)
        except Exception as e:
            self.clear(_tr_t("Nie da się odczytać głosów: {a}", a=e))
            return
        if not self.voices:
            self.clear(_tr("Plik nie zawiera nut."))
            return
        self.data = data
        self.title.setText(title or _tr("Próba – głosy z nut"))
        self.eng.pos, self.eng.loop = 0, None
        self.b_loop.setChecked(False)
        self.meter.setItemText(0, _tr_t("Metrum z nut ({a})", a=f"{self.file_meter[0]}/{self.file_meter[1]}"))
        self._rebuild_mixer()
        self._set_enabled(True)
        self._update_ab()
        self._update_labels()
        self._schedule_render()
        self.start_notes.refresh()

    def _apply_zoom(self):
        v = self.zoom.value()
        self.qs.setValue("proba_skala", v)
        self.setStyleSheet(panel_style(v / 100))
        QTimer.singleShot(0, lambda: self.zoom_changed.emit(v / 100))

    def _lead_text(self, *_):
        v = self.lead.value()
        self.lead_lbl.setText(_tr("Kursor: dokładnie z dźwiękiem") if v == 0 else
                              _tr_t("Kursor: {n} ms przed dźwiękiem", n=v) if v > 0 else
                              _tr_t("Kursor: {n} ms po dźwięku", n=-v))

    def _set_enabled(self, on):
        for w in (self.b_play, self.slider, self.tempo, self.transpose, self.preset, self.b_rec):
            w.setEnabled(on)

    # ---------------- mikser
    def _rebuild_mixer(self):
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.rows = []
        import modul_nuty as mn
        for i, v in enumerate(self.voices):
            col = mn.VOICE_COLORS[i % len(mn.VOICE_COLORS)] if hasattr(mn, 'VOICE_COLORS') else "#888"
            cb = QCheckBox(v.name)
            cb.setStyleSheet(f"QCheckBox {{ border-left: 6px solid {col}; padding-left: 4px; }}")
            cb.setChecked(True)
            sl = QSlider(Qt.Horizontal, minimum=0, maximum=100, value=int(v.volume * 100))
            sl.setMinimumWidth(70)
            solo = QToolButton()
            solo.setText("S")
            solo.setCheckable(True)
            solo.setToolTip("Solo – tylko ten głos (kliknij jeszcze raz, by wrócić)")
            solo.setMinimumWidth(44)
            cb.toggled.connect(self._apply_gains)
            sl.valueChanged.connect(self._apply_gains)
            solo.toggled.connect(lambda on, i=i: self._solo(i, on))
            ren = QToolButton()
            ren.setText("✎")
            ren.setToolTip("Zmień nazwę głosu (np. „Trombone” → „Alt”) – program ją zapamięta dla tych nut")
            ren.setMinimumWidth(40)
            ren.clicked.connect(lambda _=False, i=i: self.rename_voice(i))
            cb.setContextMenuPolicy(Qt.CustomContextMenu)
            cb.customContextMenuRequested.connect(lambda _p, i=i: self.rename_voice(i))
            self.grid.addWidget(cb, i, 0)
            self.grid.addWidget(sl, i, 1)
            self.grid.addWidget(solo, i, 2)
            self.grid.addWidget(ren, i, 3)
            self.rows.append((cb, sl, solo))
        self.grid.setColumnStretch(0, 2)
        self.grid.setColumnStretch(1, 1)
        self.mine.blockSignals(True)
        self.mine.clear()
        for i, v in enumerate(self.voices):
            if not v.chords:
                self.mine.addItem(v.name, i)
        want = self.qs.value("proba_mine", "")
        idx = next((k for k in range(self.mine.count()) if self.mine.itemText(k).split()[0] == want.split()[0]), 0) \
            if want else 0
        self.mine.setCurrentIndex(max(0, idx))
        self.mine.blockSignals(False)
        self._fill_presets()
        self._apply_gains()

    def rename_voice(self, i):
        if not 0 <= i < len(self.voices):
            return
        v = self.voices[i]
        sug = ["Sopran", "Alt", "Tenor", "Bas", "Melodia", "Solo", "Organy", "Akordy", "Baryton", "Mezzosopran"]
        name, ok = QInputDialog.getItem(self, _tr("Nazwa głosu"), _tr_t("Nowa nazwa dla „{a}”:", a=v.name),
                                        [v.name] + [x for x in sug if x != v.name], 0, True)
        if not ok or not name.strip():
            return
        v.name = name.strip()
        self._save_names()
        self._rebuild_mixer()

    def name_satb(self):
        """Cztery głosy śpiewane – nazwy S A T B według wysokości (od najwyższego)."""
        sung = [i for i, v in enumerate(self.voices) if not v.chords]
        order = sorted(sung, key=lambda i: -self.voices[i].mean_pitch)
        names = ["Sopran", "Alt", "Tenor", "Bas"] if len(order) == 4 else \
            ["Sopran", "Alt", "Bas"] if len(order) == 3 else ["Melodia", "Druga"] if len(order) == 2 else []
        if not names:
            return
        for i, n in zip(order, names):
            self.voices[i].name = n
        self._save_names()
        self._rebuild_mixer()

    def _save_names(self):
        if self.data is not None:
            self.qs.setValue(names_key(self.data), json.dumps([v.name for v in self.voices], ensure_ascii=False))

    def _fill_presets(self):
        self.preset.blockSignals(True)
        self.preset.clear()
        self.preset.addItem("— ustawienie miksera —", None)
        for key, txt in self.PRESETS:
            if key == "melody_chords" and not any(v.chords for v in self.voices):
                continue
            self.preset.addItem(txt, key)
        for name in sorted(self._custom()):
            self.preset.addItem("★ " + name, "custom:" + name)
        self.preset.blockSignals(False)

    def _custom(self):
        try:
            return json.loads(self.qs.value("proba_presets", "") or "{}")
        except ValueError:
            return {}

    def mine_index(self):
        d = self.mine.currentData()
        return d if d is not None else 0

    def _melody_index(self):
        sung = [i for i, v in enumerate(self.voices) if not v.chords]
        return sung[0] if sung else 0                      # prepare_voices: najwyższy głos pierwszy

    def _preset_chosen(self, *_):
        key = self.preset.currentData()
        if not key:
            return
        n = len(self.voices)
        mine, mel = self.mine_index(), self._melody_index()
        chords = {i for i, v in enumerate(self.voices) if v.chords}
        state = [(True, 100)] * n
        if key == "melody":
            state = [(i == mel, 100) for i in range(n)]
        elif key == "mine_bg":
            state = [(True, 100 if i == mine else 30) for i in range(n)]
        elif key == "minus":
            state = [(i != mine, 85) for i in range(n)]
        elif key == "mine":
            state = [(i == mine, 100) for i in range(n)]
        elif key == "melody_chords":
            state = [(i == mel or i in chords, 100 if i == mel else 60) for i in range(n)]
        elif key.startswith("custom:"):
            st = self._custom().get(key[7:], {})
            state = [tuple(st.get(v.name, st.get(str(i), (True, 100)))) for i, v in enumerate(self.voices)]
        for (cb, sl, solo), (on, vol) in zip(self.rows, state):
            for w in (cb, sl, solo):
                w.blockSignals(True)
            cb.setChecked(bool(on))
            sl.setValue(int(vol))
            solo.setChecked(False)
            for w in (cb, sl, solo):
                w.blockSignals(False)
        self._apply_gains()

    def _save_preset(self):
        if not self.rows:
            return
        name, ok = QInputDialog.getText(self, _tr("Własne ustawienie miksera"), _tr("Nazwa (np. „Alty – próba”):"))
        if not ok or not name.strip():
            return
        c = self._custom()
        c[name.strip()] = {v.name: [cb.isChecked(), sl.value()] for v, (cb, sl, _) in zip(self.voices, self.rows)}
        c[name.strip()].update({str(i): [cb.isChecked(), sl.value()] for i, (cb, sl, _) in enumerate(self.rows)})
        self.qs.setValue("proba_presets", json.dumps(c))
        self._fill_presets()
        self.preset.setCurrentIndex(self.preset.findData("custom:" + name.strip()))

    def _del_preset(self):
        key = self.preset.currentData() or ""
        if not key.startswith("custom:"):
            return
        c = self._custom()
        c.pop(key[7:], None)
        self.qs.setValue("proba_presets", json.dumps(c))
        self._fill_presets()

    def _solo(self, i, on):
        for k, (cb, sl, solo) in enumerate(self.rows):
            if k != i and on:
                solo.blockSignals(True)
                solo.setChecked(False)
                solo.blockSignals(False)
        self._apply_gains()

    def _mine_changed(self, *_):
        self.qs.setValue("proba_mine", self.mine.currentText())
        key = self.preset.currentData()
        if key in ("mine_bg", "minus", "mine"):
            self._preset_chosen()

    def gains(self):
        solo = [k for k, (_, _, s) in enumerate(self.rows) if s.isChecked()]
        g = []
        for k, (cb, sl, _) in enumerate(self.rows):
            on = cb.isChecked() and (not solo or k in solo)
            g.append(sl.value() / 100 if on else 0.0)
        return np.array(g, np.float32)

    def _apply_gains(self, *_):
        g = self.gains()
        if self.eng.stems is not None and len(g) == self.eng.stems.shape[0]:
            self.eng.gains = g
        for k, (cb, sl, _) in enumerate(self.rows):
            sl.setEnabled(cb.isChecked())

    # ---------------- brzmienie
    def _load_sf(self, path):
        import modul_brzmienia as B
        self.sf = None
        for p in B.find_soundfonts(path or ""):
            try:
                self.sf = B.load_soundfont(p)
                break
            except Exception:
                continue
        cur = self.instr.currentData() or self.qs.value("proba_instr", "")
        self.instr.blockSignals(True)
        self.instr.clear()
        for key, label in B.BUILTIN:
            self.instr.addItem(label, key)
        if self.sf is not None:
            for bank, prog, label in B.GM_PRESETS:
                if self.sf.preset_name(bank, prog):
                    self.instr.addItem(f"♫ {label}", f"sf:{bank}:{prog}")
        idx = self.instr.findData(cur)
        self.instr.setCurrentIndex(max(0, idx if idx >= 0 else self.instr.findData("wb:aa")))
        self.instr.blockSignals(False)

    def _choose_sf(self):
        path, _ = QFileDialog.getOpenFileName(self, _tr("Plik SoundFont"), os.path.expanduser("~"), "SoundFont (*.sf2 *.sf3)")
        if not path:
            return
        self.qs.setValue("soundfont", path)
        self._load_sf(path)
        self._sound_changed()

    def _instr_changed(self, *_):
        self.qs.setValue("proba_instr", self.instr.currentData())
        self._sound_changed()

    def _sound_changed(self, *_):
        self._update_labels()
        self._schedule_render()

    def _update_labels(self):
        bpm = self.bpm0 * self.tempo.value() / 100
        self.bpm_lbl.setText(f"♩ = {bpm:.0f}")
        k = self.transpose.value()
        self.key_lbl.setText("" if not k else (f"+{k}" if k > 0 else str(k)) + " " + _tr("półt."))

    def _render_key(self):
        return (id(self.data), self.tempo.value(), self.transpose.value(), self.instr.currentData(),
                id(self.sf), tuple(v.name for v in self.voices))

    def _schedule_render(self):
        if self.data is None:
            return
        self.render_timer.start()

    def _start_render(self):
        key = self._render_key()
        if key == self.stem_key or key == self.want_key:
            return
        self.want_key = key
        voices = list(self.voices)
        tempo, tr, instr, sf = self.tempo.value() / 100, self.transpose.value(), self.instr.currentData() or 'wb:aa', self.sf
        self._cancel = False
        self.status.setText(_tr("Przygotowuję głosy…"))

        def work():
            try:
                stems = render_stems(voices, tempo, tr, instr, sf, SR, progress=lambda f: self._progress.emit(f),
                                     cancel=lambda: self._cancel or self.want_key != key)
            except Exception as e:
                stems = e
            self._rendered.emit(key, stems)

        threading.Thread(target=work, daemon=True).start()

    def _on_rendered(self, key, stems):
        if key != self.want_key:
            return
        self.want_key = None
        if isinstance(stems, Exception):
            self.status.setText(_tr_t("Nie udało się przygotować głosów: {a}", a=stems))
            return
        if stems is None:
            return
        old_t = self.cur_score_s()
        was = self.eng.playing
        self.eng.playing = False
        old_key = self.stem_key
        self.stem_key = key
        tempo = self.tempo.value() / 100
        self.eng.stems = stems
        self.eng.gains = self.gains()
        if old_key is not None:                       # to samo miejsce w nutach po zmianie tempa
            self.eng.pos = min(stems.shape[1] - 1, int(old_t / tempo * SR))
        if getattr(self, '_ab_score', None):
            a, b = self._ab_score
            self.eng.loop = (int(a / tempo * SR), int(b / tempo * SR))
        self._build_click()
        self.status.setText(_tr("Gotowe. Spacja – odtwórz / pauza."))
        self._update_ab()
        self._update_pos()
        if was:
            self.eng.playing = True

    # ---------------- metronom
    def _meter_changed(self, *_):
        if self.data is None:
            return
        try:
            self.beats, _ = midi_beats(self.data, self.meter.currentData())
        except Exception:
            return
        self._build_click()

    def _met_changed(self, *_):
        self.qs.setValue("proba_met", self.met_on.isChecked())
        self.qs.setValue("proba_met_vol", self.met_vol.value())
        self.eng.click_gain = (self.met_vol.value() / 100) * 0.6 if self.met_on.isChecked() else 0.0

    def _build_click(self):
        if self.eng.stems is None:
            return
        N = self.eng.stems.shape[1]
        tempo = self.tempo.value() / 100
        click = np.zeros(N, np.float32)
        cw = {1: click_wave(1), 2: click_wave(2), 3: click_wave(3)}
        for t, acc in self.beats:
            a = int(t / tempo * SR)
            if a >= N:
                break
            w = cw[acc]
            click[a:a + len(w)] += w[:N - a]
        self.eng.click = click
        self._met_changed()

    def _count_in_buffer(self):
        """Odliczanie przed wejściem: takt(y) kliknięć w tempie i metrum bieżącego miejsca."""
        bars = self.count_in.currentData() or 0
        if not bars or not self.beats:
            return None
        tempo = self.tempo.value() / 100
        t = self.eng.pos / SR * tempo
        times = [b[0] for b in self.beats]
        k = max(0, min(len(times) - 2, sum(1 for x in times if x <= t) - 1))
        step = (times[k + 1] - times[k]) / tempo if len(times) > 1 else 0.5
        per_bar, accents = 4, [2, 1, 1, 1]
        downs = [i for i, b in enumerate(self.beats) if b[1] == 2]      # takt w bieżącym miejscu (metrum może się zmieniać)
        cur = [d for d in downs if d <= k + 1]
        d0 = cur[-1] if cur else (downs[0] if downs else 0)
        d1 = next((d for d in downs if d > d0), None)
        if d1 is not None:
            per_bar = max(1, d1 - d0)
            accents = [b[1] for b in self.beats[d0:d1]]
        n = bars * per_bar
        buf = np.zeros(int(n * step * SR) + 1, np.float32)
        for j in range(n):
            w = click_wave(accents[j % per_bar] if j % per_bar < len(accents) else 1)
            a = int(j * step * SR)
            buf[a:a + len(w)] += w[:len(buf) - a] * max(0.35, self.met_vol.value() / 100) * 0.7
        return buf

    # ---------------- odtwarzanie
    def total_s(self):
        return self.eng.length / SR

    # ---------------- pierwszy dźwięk
    def _start_source(self):
        at = self.eng.pos / SR * (self.tempo.value() / 100) if not self.eng.playing else 0.0
        if self.eng.loop and self.eng.loop[0] == self.eng.pos:
            at = self.eng.loop[0] / SR * (self.tempo.value() / 100)
        return (getattr(self, 'voices', None) or [], self.transpose.value(), at,
                self.instr.currentData() or 'wb:aa', self.sf)

    def _play_tones(self, buf):
        if not self.eng.ensure_stream():
            return play_buffer(buf)
        self.stop()
        saved = (self.eng.pos, self.eng.loop, self.eng.stop_at_b)
        self.eng.preroll, self.eng.ppos = buf, 0
        self.eng.loop, self.eng.stop_at_b = (self.eng.pos, self.eng.pos), True   # sam dźwięk, bez muzyki po nim
        self.eng.finished = False
        self.eng.playing = True
        token = object()
        self._tones_token = token

        def restore():
            if getattr(self, '_tones_token', None) is not token:
                return
            if self.eng.preroll is not None and self.eng.playing:
                return QTimer.singleShot(150, restore)
            self.eng.playing, self.eng.finished = False, False
            self.eng.preroll = None
            self.eng.pos, self.eng.loop, self.eng.stop_at_b = saved
        QTimer.singleShot(int(len(buf) / SR * 1000) + 300, restore)

    def cur_score_s(self):
        return self.eng.audible_pos() / SR * (self.tempo.value() / 100)

    def toggle(self):
        if self.eng.playing:
            self.stop()
        else:
            self.play()

    def play(self, count_in=None):
        if self.eng.stems is None:
            self.status.setText(_tr("Chwilę – przygotowuję głosy…"))
            return
        if not self.eng.ensure_stream():
            QMessageBox.warning(self, _tr("Próba"), _tr_t("Brak dźwięku w programie: {a}\n"
                                                         "Zainstaluj pakiet sounddevice (na Linuksie także libportaudio2).",
                                                         a=self.eng.error))
            return
        if self.eng.pos >= self.eng.length - 10:
            self.eng.pos = self.eng.loop[0] if self.eng.loop else 0
        if self.eng.loop and self.eng.loop_on and not (self.eng.loop[0] <= self.eng.pos < self.eng.loop[1]):
            self.eng.pos = self.eng.loop[0]
        pre = self._count_in_buffer() if (count_in if count_in is not None else True) else None
        self.eng.ppos = 0
        self.eng.anchors.clear()
        self.eng.start_pos = self.eng.pos
        self.eng.preroll = pre
        self.eng.finished = False
        self.eng.playing = True
        self.timer.start()
        self.b_play.setText("⏸ Pauza")

    def stop(self):
        if self.eng.playing:                 # wznowienie od miejsca, które było słychać (nie od końca bufora)
            self.eng.pos = self.eng.audible_pos()
        self.eng.playing = False
        self.eng.preroll = None
        self.timer.stop()
        self.b_play.setText("▶ Odtwórz")
        if self.recording:
            self.b_rec.setChecked(False)

    def rewind(self):
        self.seek_samples(self.eng.loop[0] if self.eng.loop else 0)

    def seek_s(self, s):
        self.seek_samples(int(s * SR))

    def seek_score_ms(self, ms):
        self.seek_s(ms / 1000 / (self.tempo.value() / 100))

    def seek_samples(self, n):
        self.eng.pos = max(0, min(n, max(0, self.eng.length - 1)))
        self._update_pos()

    def _tick(self):
        if self.eng.finished and not self.eng.playing:
            self.eng.finished = False
            self.stop()
            if not self.eng.loop:
                self.eng.pos = 0
        self._update_pos()

    def _update_pos(self):
        tot = self.total_s()
        pos = self.eng.audible_pos() / SR
        if not self.slider.isSliderDown():
            self.slider.blockSignals(True)
            self.slider.setValue(int(1000 * pos / tot) if tot else 0)
            self.slider.blockSignals(False)
        self.time_lbl.setText(f"{int(pos) // 60}:{int(pos) % 60:02d} / {int(tot) // 60}:{int(tot) % 60:02d}")
        if not self.eng.playing and getattr(self, '_sn_at', None) != self.eng.pos:
            self._sn_at = self.eng.pos                # zatrzymane w innym miejscu – dźwięki od tego miejsca
            self.start_notes.refresh()
        lead = self.lead.value() if self.eng.playing else 0
        if self.eng.playing and (self.instr.currentData() or '') in ('wb:aa', 'wb:uu'):
            lead -= 40                            # chór wbudowany narasta łagodnie – ucho słyszy wejście ok. 40 ms później
        self.position.emit(self.cur_score_s() * 1000 + lead * (self.tempo.value() / 100))

    # ---------------- fragment A–B
    def set_a(self):
        tempo = self.tempo.value() / 100
        a = self.cur_score_s()
        b = self._ab_score[1] if getattr(self, '_ab_score', None) else self.total_s() * tempo
        self._set_ab(a, max(b, a + 0.5))

    def set_b(self):
        b = self.cur_score_s()
        a = self._ab_score[0] if getattr(self, '_ab_score', None) else 0.0
        if b <= a + 0.3:
            a = 0.0
        self._set_ab(a, b)

    def _set_ab(self, a, b):
        tempo = self.tempo.value() / 100
        self._ab_score = (a, b)
        self.eng.loop = (int(a / tempo * SR), int(b / tempo * SR))
        self._update_ab()

    def clear_ab(self):
        self._ab_score = None
        self.eng.loop = None
        self.b_loop.setChecked(False)
        self._update_ab()

    def _update_ab(self):
        ab = getattr(self, '_ab_score', None)
        if not ab:
            self.ab_lbl.setText(_tr("Fragment: cała pieśń (A i B – zaznacz fragment do ćwiczenia)"))
            return
        tempo = self.tempo.value() / 100

        def f(s):
            s /= tempo
            return f"{int(s) // 60}:{int(s) % 60:02d}"
        self.ab_lbl.setText(_tr_t("Fragment: {a} – {b}", a=f(ab[0]), b=f(ab[1])))

    # ---------------- cel (nuta „mojego głosu” w danej chwili)
    def target_at(self, play_s):
        """Wysokość nuty mojego głosu (midi, z transpozycją) w chwili odtwarzania play_s albo None."""
        if not self.voices:
            return None
        v = self.voices[self.mine_index()]
        t = play_s * (self.tempo.value() / 100)
        for start, dur, p, _ in v.notes:
            if start > t:
                break
            if t < start + dur:
                return p + self.transpose.value()
        return None

    # ---------------- mikrofon
    def _fill_devices(self):
        self.dev.clear()
        try:
            import modul_sledzenie as ms
            devs = ms.input_devices()
        except Exception:
            devs = []
        self.dev.addItem(_tr("Mikrofon domyślny"), None)
        for idx, name in devs:
            self.dev.addItem(name, idx)

    def _mic_toggled(self, on):
        if on:
            try:
                import sounddevice as sd
                dev = self.dev.currentData()
                info = sd.query_devices(dev, 'input') if dev is not None else sd.query_devices(kind='input')
                self.mic_sr = int(info.get('default_samplerate') or 44100)
                self.mic = sd.InputStream(device=dev, channels=1, samplerate=self.mic_sr, dtype='float32',
                                          blocksize=1024, callback=self._mic_cb)
                self.mic.start()
            except Exception as e:
                self.mic = None
                self.b_mic.blockSignals(True)
                self.b_mic.setChecked(False)
                self.b_mic.blockSignals(False)
                QMessageBox.warning(self, _tr("Próba"), _tr_t("Nie można włączyć mikrofonu: {a}", a=e))
                return
            self.view.reset()
            self.view.active = True
            self.ana_timer.start()
            self.mic_changed.emit(True)
        else:
            if self.recording:
                self.b_rec.setChecked(False)
            self.ana_timer.stop()
            if self.mic is not None:
                try:
                    self.mic.stop()
                    self.mic.close()
                except Exception:
                    pass
            self.mic = None
            self.level.setValue(0)
            self.view.reset()
            self.mic_changed.emit(False)

    def _mic_cb(self, indata, frames, time_info, status):
        x = indata[:, 0].copy()
        with self.mic_lock:
            self.mic_buf.append(x)
            if self.recording:
                if self.rec_t0 is None:          # miejsce odtwarzania słyszane w chwili nagrania pierwszej próbki
                    try:
                        back = float(time_info.currentTime - time_info.inputBufferAdcTime)
                        if not 0.0 <= back < 2.0:
                            raise ValueError
                    except Exception:
                        back = float(getattr(self.mic, 'latency', 0.0) or 0.0)
                    t_cap = time.monotonic() - back
                    a = self.eng.anchors[-1] if self.eng.anchors else (self.eng.pos, t_cap, 0)
                    self.rec_t0 = (a[0] - a[2] + (t_cap - a[1]) * SR) / SR
                self.rec_chunks.append(x)

    def _analyze_tick(self):
        with self.mic_lock:
            chunks = list(self.mic_buf)[-3:]
        if not chunks:
            return
        x = np.concatenate(chunks)
        n = 2048 if self.mic_sr <= 24000 else 4096
        x = x[-n:]
        a = analyze(x, self.mic_sr)
        self.level.setValue(int(max(0, a['db'] + 60)))
        tgt = self.target_at(self.eng.audible_pos() / SR) if self.eng.playing and self.eng.preroll is None else None
        now = time.monotonic()
        if a.get('f0'):
            self.pitch_hist.append((now, hz_to_midi(a['f0'])))
        while self.pitch_hist and now - self.pitch_hist[0][0] > 1.5:
            self.pitch_hist.popleft()
        self.view.info = self._describe(a, tgt)
        self.view.push(a, tgt)

    def _describe(self, a, tgt):
        info = {'lines': []}
        if a.get('f0'):
            m = hz_to_midi(a['f0'])
            if tgt is not None:
                c = fold_cents((m - tgt) * 100)
                info['big'] = f"{note_name(m)}  {c:+.0f} ct  →  {note_name(tgt)}"
                info['big_col'] = (90, 230, 140) if abs(c) <= 25 else (250, 210, 70) if abs(c) <= 50 else (250, 90, 80)
            else:
                c = (m - round(m)) * 100
                info['big'] = f"{note_name(m)}  {c:+.0f} ct"
        L = info['lines']
        br = a.get('bright')
        if br is not None and a.get('f0'):          # energia powyżej 1,5 kHz względem niższej
            desc = _tr("ciemna, okrągła") if br < -17 else _tr("pełna") if br < -7 else _tr("jasna, metaliczna")
            L.append(_tr_t("Barwa: {a}", a=desc))
        if a.get('vowel'):
            L.append(_tr_t("Samogłoska ≈ {a}", a=a['vowel']))
        if a.get('singer') is not None and a.get('f0'):
            L.append(_tr_t("Formant śpiewaczy (2,4–3,6 kHz): {n}%", n=int(round(a['singer'] * 100))))
        if a.get('h1h2') is not None:
            h = a['h1h2']
            d = _tr("oddechowo, miękko") if h > 10 else _tr("mocno zwarte, z naciskiem") if h < -6 else _tr("swobodnie")
            L.append(_tr_t("Emisja: {a} (H1–H2 {b} dB)", a=d, b=int(round(h))))
        vb = vibrato(list(self.pitch_hist))
        if vb:
            L.append(_tr_t("Vibrato: {a} Hz, ±{n} ct", a=f"{vb[0]:.1f}", n=int(round(vb[1]))))
        return info

    # ---------------- nagranie
    def _rec_toggled(self, on):
        if on:
            if self.eng.stems is None:
                self.b_rec.setChecked(False)
                return
            if self.mic is None:
                self.b_mic.setChecked(True)
                if self.mic is None:
                    self.b_rec.blockSignals(True)
                    self.b_rec.setChecked(False)
                    self.b_rec.blockSignals(False)
                    return
            if self.eng.playing:
                self.stop()
            if self.eng.loop:
                self.eng.pos = self.eng.loop[0]
            self.eng.stop_at_b = bool(self.eng.loop)
            with self.mic_lock:
                self.rec_chunks, self.rec_t0 = [], None
                self.recording = True
            self.rec_lbl.setText(_tr("⏺ Nagrywam… (Pauza albo ⏺ – koniec)"))
            self.play()
            self.b_rec.setText("⏹ Zakończ")
        else:
            with self.mic_lock:
                self.recording = False
                chunks, t0 = self.rec_chunks, self.rec_t0
            self.eng.stop_at_b = False
            self.b_rec.setText("⏺ Nagraj")
            if self.eng.playing:
                self.stop()
            if not chunks:
                self.rec_lbl.setText("")
                return
            self.rec = (np.concatenate(chunks), self.mic_sr, t0 or 0.0)
            self.b_hear.setEnabled(True)
            self.b_save.setEnabled(True)
            dur = len(self.rec[0]) / self.mic_sr
            rep = intonation_report(self.rec[0], self.mic_sr, self.target_at, self.rec[2])
            txt = _tr_t("Nagranie: {a} s.", a=f"{dur:.1f}")
            if rep:
                m = rep['mean']
                how = _tr("równo") if abs(m) < 10 else (_tr("lekko za wysoko") if m > 0 else _tr("lekko za nisko")) \
                    if abs(m) < 30 else (_tr("za wysoko") if m > 0 else _tr("za nisko"))
                txt += " " + _tr_t("Intonacja: {n}% dźwięków w ±25 ct, średnio {a} ct ({b}).",
                                   n=int(round(rep['good'])), a=f"{m:+.0f}", b=how)
                if rep['worst'] is not None and rep['good'] < 90:
                    w = rep['worst']
                    txt += " " + _tr_t("Najwięcej nierówności około {a}.", a=f"{int(w) // 60}:{int(w) % 60:02d}")
            else:
                txt += " " + _tr("(Za mało śpiewu z nutami mojego głosu, by ocenić intonację.)")
            self.rec_lbl.setText(txt)

    def _backing_for_rec(self):
        """Podkład zgrany z nagraniem: próbki podkładu (w częstotliwości nagrania) odpowiadające nagraniu."""
        rec, rsr, t0 = self.rec
        n = len(rec)
        a = int(max(0.0, t0) * SR)
        b = min(self.eng.length, int((t0 + n / rsr) * SR) + 1)
        if b <= a:
            return np.zeros(n, np.float32)
        seg = self.eng.mix(a, b)
        lead = int(max(0.0, -t0) * rsr)                       # nagranie zaczęło się w odliczaniu
        seg = resample(seg, SR, rsr)
        out = np.zeros(n, np.float32)
        out[lead:lead + len(seg)] = seg[:max(0, n - lead)]
        return out

    def _mixdown(self):
        rec, rsr, _ = self.rec
        v = rec / max(1e-6, float(np.abs(rec).max())) * 0.85
        mix = v + 0.55 * self._backing_for_rec()
        return mix / max(1.0, float(np.abs(mix).max()) / 0.95)

    def _hear(self):
        if not self.rec:
            return
        try:
            import sounddevice as sd
            self.stop()
            sd.play(self._mixdown(), self.rec[1])
        except Exception as e:
            QMessageBox.warning(self, _tr("Próba"), str(e))

    def _save_menu(self):
        if not self.rec:
            return
        menu = QMenu(self)
        menu.addAction(_tr("Zapisz sam głos (WAV)…"), lambda: self._save_file(False))
        menu.addAction(_tr("Zapisz głos z podkładem (WAV)…"), lambda: self._save_file(True))
        if self.on_save_to_song:
            menu.addAction(_tr("Dodaj do materiałów pieśni (głos z podkładem)"), self._save_song)
        menu.exec(self.b_save.mapToGlobal(self.b_save.rect().bottomLeft()))

    def _rec_name(self):
        base = (self.title.text() or "proba").strip()
        base = "".join(c if c.isalnum() or c in " -_" else "_" for c in base)[:60].strip() or "proba"
        return f"{base} – {_tr('nagranie')} {time.strftime('%Y-%m-%d %H%M')}.wav"

    def _save_file(self, with_backing):
        path, _ = QFileDialog.getSaveFileName(self, _tr("Zapisz nagranie"),
                                              os.path.join(os.path.expanduser("~"), self._rec_name()), "WAV (*.wav)")
        if not path:
            return
        if not path.lower().endswith(".wav"):
            path += ".wav"
        rec, rsr, _ = self.rec
        buf = self._mixdown() if with_backing else rec / max(1e-6, float(np.abs(rec).max())) * 0.9
        try:
            write_wav(path, buf, rsr)
            self.rec_lbl.setText(self.rec_lbl.text().split("  ✓")[0] + "  ✓ " + _tr_t("Zapisano: {a}", a=os.path.basename(path)))
        except OSError as e:
            QMessageBox.warning(self, _tr("Próba"), str(e))

    def _save_song(self):
        if self.on_save_to_song:
            self.on_save_to_song(self._rec_name(), wav_bytes(self._mixdown(), self.rec[1]))

    # ---------------- sprzątanie
    def shutdown(self):
        self._cancel = True
        self.stop()
        if self.b_mic.isChecked():
            self.b_mic.setChecked(False)
        self.eng.close()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space:
            self.toggle()
            return
        super().keyPressEvent(e)
