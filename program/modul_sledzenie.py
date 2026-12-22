# Liber Canticorum – śledzenie gry i śpiewu (eksperymentalne)
# Copyright (C) 2026  Liber Canticorum contributors
# GPL-3.0-or-later
"""Śledzenie gry organisty / śpiewu na podstawie dźwięku z mikrofonu – bez rozpoznawania słów.

Program zna tekst slajdów, więc wystarczy mu TEMPO: z mikrofonu wyłapuje uderzenia (nowe dźwięki – akordy organów,
sylaby śpiewu), liczy z nich liczbę sylab na minutę i przesuwa pozycję w tekście sylaba po sylabie. Pauza między
zwrotkami (cisza) wyrównuje pozycję do początku kolejnej zwrotki, więc błąd tempa nie narasta przez całą pieśń.
Slajd przełącza się z wyprzedzeniem – kilka sylab przed końcem tekstu na slajdzie.

Nic nie jest nagrywane ani wysyłane: dźwięk jest analizowany w pamięci, na bieżąco.
Silnik (Analyzer, Tempo, Timeline, Follower) nie zależy od Qt ani od karty dźwiękowej – da się go testować na plikach."""

import collections
import math
import re
import threading
import time

SR = 16000            # częstotliwość próbkowania analizy
BLOCK = 320           # 20 ms
FFT = 1024

RE_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.U)
RE_TITLE = re.compile(r"\[[^\[\]]*\]")
VOWELS = re.compile(r"[aeiouyąęóàáâäéèêëíìîïòôöúùûüýæœå]+", re.I)


def syllables(word):
    """Liczba sylab słowa (grupy samogłosek; „i” przed samogłoską nie tworzy sylaby: „nie”, „Maryja” – przybliżenie)."""
    w = re.sub(r"i(?=[aeouyąęó])", "", word.lower())
    return max(1, len(VOWELS.findall(w)))


# ---------------------------------------------------------------------------------------------------------------
# analiza dźwięku: poziom i uderzenia (onsety)
# ---------------------------------------------------------------------------------------------------------------
class Analyzer:
    """Bloki 20 ms → (poziom w dB, czy uderzenie). Uderzenie = skok energii widmowej (spectral flux) ponad
    ruchomy próg. Szum tła (wentylator, pogłos) jest śledzony i odejmowany."""

    def __init__(self):
        import numpy as np
        self.np = np
        self.buf = np.zeros(FFT, dtype=np.float32)
        self.win = np.hanning(FFT).astype(np.float32)
        self.prev = None
        self.flux_hist = collections.deque(maxlen=40)
        self.last_onset = -1.0
        self.db_hist = collections.deque(maxlen=6)
        self.noise_db = -60.0
        self.t = 0.0

    def feed(self, block):
        np = self.np
        x = np.asarray(block, dtype=np.float32).reshape(-1)
        n = len(x)
        self.buf = np.concatenate([self.buf[n:], x])
        self.t += n / SR
        rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
        db = max(-90.0, 20 * math.log10(rms))         # cyfrowa cisza (wyciszone wejście) nie zaniża tła
        # szum tła: wolno w górę, szybko w dół
        # tło: na starcie szybko, potem w górę bardzo wolno, w dół umiarkowanie (krótkie przerwy między nutami
        # nie mogą „zjeść” tła)
        rate = 0.3 if self.t < 0.6 else (0.0003 if db > self.noise_db else 0.01)
        self.noise_db += rate * (db - self.noise_db)
        spec = np.log1p(np.abs(np.fft.rfft(self.buf * self.win))[:400] * 50)
        flux = 0.0 if self.prev is None else float(np.maximum(spec - self.prev, 0).sum())
        self.prev = spec
        hist = sorted(self.flux_hist) or [0.0]
        low = hist[len(hist) * 3 // 10]               # 30. centyl – niezależny od tego, jak gęsto są uderzenia
        thr = low * 1.8 + 2.0
        self.flux_hist.append(flux)
        rise = db - min(self.db_hist) if self.db_hist else 0.0   # nagły wzrost głośności (nowy akord, sylaba)
        self.db_hist.append(db)
        onset = ((flux > thr or rise > 6.0) and db > self.noise_db + 9 and self.t - self.last_onset > 0.2 and self.t > 0.5)
        if onset:
            self.last_onset = self.t
        return db, onset


# ---------------------------------------------------------------------------------------------------------------
# tempo: sylaby (uderzenia) na minutę
# ---------------------------------------------------------------------------------------------------------------
class Tempo:
    """Szacuje odstęp między uderzeniami z ostatnich onsetów (mediana odstępów), z wygładzaniem.
    Krótkie odstępy (ozdobniki, ósemki) i długie (przytrzymane nuty) są zwijane do odstępu bliskiego bieżącemu."""

    def __init__(self, spm=72.0):
        self.period = 60.0 / spm
        self.onsets = collections.deque(maxlen=12)
        self.taps = collections.deque(maxlen=6)

    @property
    def spm(self):
        return 60.0 / self.period

    def set_spm(self, spm):
        self.period = 60.0 / max(20.0, min(240.0, spm))

    def onset(self, t):
        if self.onsets and t - self.onsets[-1] > 2.0:   # po pauzie zaczyna się nowa fraza – stare odstępy nieważne
            self.onsets.clear()
        self.onsets.append(t)
        if len(self.onsets) < 4:
            return
        iois = []
        for a, b in zip(self.onsets, list(self.onsets)[1:]):
            d = b - a
            while d > 1.6 * self.period and d / 2 > 0.2:      # długa nuta = dwa / trzy uderzenia
                d /= 2
            while d < 0.55 * self.period and d * 2 < 2.0:     # ozdobnik / ósemki = część uderzenia
                d *= 2
            if 0.2 <= d <= 2.0:
                iois.append(d)
        if len(iois) >= 3:
            iois.sort()
            est = iois[len(iois) // 2]
            self.period += 0.25 * (est - self.period)

    def tap(self, t=None):
        """„Stuknij tempo” – organista / operator wystukuje sylaby; po 3 stuknięciach ustawia tempo."""
        t = time.monotonic() if t is None else t
        if self.taps and t - self.taps[-1] > 2.5:
            self.taps.clear()
        self.taps.append(t)
        if len(self.taps) >= 3:
            d = [b - a for a, b in zip(self.taps, list(self.taps)[1:])]
            d.sort()
            self.period = d[len(d) // 2]


# ---------------------------------------------------------------------------------------------------------------
# tekst slajdów jako oś czasu w sylabach
# ---------------------------------------------------------------------------------------------------------------
class Timeline:
    """deck → dla każdego slajdu lista słów z pozycją (w sylabach) i długość slajdu w sylabach."""

    def __init__(self, deck):
        self.slides = []
        for sl in deck:
            words, pos = [], 0.0
            for _, text in (getattr(sl, 'items', None) or []):
                text = RE_TITLE.sub(" ", text)
                text = re.sub(r"^\s*\d{1,2}\.\s*", "", text)
                text = re.sub(r"^\s*(ref(ren)?|r)\s*[.:]+\s*", "", text, flags=re.I)   # etykieta „Ref.:”
                for w in RE_WORD.findall(text):
                    n = syllables(w)
                    words.append((w, pos, n))
                    pos += n
            self.slides.append({'words': words, 'len': pos, 'song': getattr(sl, 'song_id', None)})

    def __len__(self):
        return len(self.slides)

    def word_at(self, i, pos):
        ws = self.slides[i]['words'] if 0 <= i < len(self.slides) else []
        for k, (w, p, n) in enumerate(ws):
            if pos < p + n:
                return k
        return len(ws) - 1 if ws else -1


# ---------------------------------------------------------------------------------------------------------------
# śledzenie: pozycja w tekście, przełączanie z wyprzedzeniem
# ---------------------------------------------------------------------------------------------------------------
class Follower:
    """update(t, db, onset) → lista zdarzeń: ('advance', nowy_slajd) – czas przełączyć slajd;
    stan do pokazania: slide, pos (sylaby), word (indeks słowa), state ('czeka', 'gra', 'pauza'), spm."""

    SILENCE = 0.9        # s ciszy = pauza (oddech, koniec frazy, przerwa między zwrotkami)
    SNAP = 0.6           # pauza po ≥ 60 % slajdu, gdy slajd już przełączony → wyrównanie do początku następnego

    def __init__(self, deck, start=0, spm=72.0, lead=3.0):
        self.tl = Timeline(deck)
        self.tempo = Tempo(spm)
        self.lead = lead                  # wyprzedzenie w sylabach
        self.slide = start                # slajd, który teraz się śpiewa
        self.shown = start                # slajd na ekranie (może już być następny – wyprzedzenie)
        self.pos = 0.0
        self.state = 'czeka'
        self.last_sound = None
        self.t = None
        self.anchor = None                # pozycja (sylaba) przy ostatnim uderzeniu
        self.t_onset = None
        self.carried = False              # przeszliśmy na kolejny slajd, licząc sylaby (bez pauzy)

    def word(self):
        return self.tl.word_at(self.slide, self.pos)

    def _len(self, i):
        return self.tl.slides[i]['len'] if 0 <= i < len(self.tl) else 0

    def _next_text_slide(self, i):
        """Następny slajd z tekstem tej samej pieśni (przerwa między pieśniami zatrzymuje śledzenie)."""
        j = i + 1
        song = self.tl.slides[i]['song'] if 0 <= i < len(self.tl) else None
        if j < len(self.tl) and not self.tl.slides[j]['words']:
            return None                    # przerwa / slajd bez tekstu – dalej operator
        if j >= len(self.tl) or (song and self.tl.slides[j]['song'] and self.tl.slides[j]['song'] != song):
            return None
        return j

    def resync(self, slide, pos, t=None):
        """Słowa wskazały miejsce w tekście – pozycja z rozpoznanych słów wygrywa z liczeniem sylab.
        → numer slajdu do pokazania, gdy trzeba zmienić to, co na ekranie (np. repetycja – powrót do refrenu)."""
        self.slide, self.pos = slide, pos
        self.anchor, self.t_onset = pos, (t if t is not None else self.t)
        self.carried = False
        self.state = 'gra'
        if self.shown != slide and not (self.shown == slide + 1 and pos >= self._len(slide) - self.lead):
            self.shown = slide
            return slide
        return None

    def jump(self, i):
        """Operator zmienił slajd ręcznie – śledzenie zaczyna od początku tego slajdu."""
        self.slide = self.shown = i
        self.pos = 0.0
        self.anchor = None
        self.carried = False

    def update(self, t, db, onset, noise_db=-60.0):
        ev = []
        dt = 0.0 if self.t is None else min(0.2, t - self.t)
        self.t = t
        sound = db > noise_db + 12
        if self.state == 'czeka' and not onset:     # start dopiero od pierwszego uderzenia (nie od szumu)
            return ev
        if onset:
            ioi = None if self.t_onset is None else t - self.t_onset
            self.tempo.onset(t)
            if self.state == 'gra' and self.anchor is not None and ioi is not None and ioi < 2.5:
                # każde uderzenie = kolejna sylaba; długa nuta (odstęp ≈ 2 uderzenia) = też jedna sylaba
                # ale z czasem trwania – liczy się, ile uderzeń zmieściło się w odstępie, najwyżej 2
                k = max(1, min(2, round(ioi / self.tempo.period)))
                self.anchor += k if ioi > 0.6 * self.tempo.period else 0
            else:
                self.anchor = self.pos if self.anchor is None or self.state != 'gra' else self.anchor
            self.t_onset = t
        if sound:
            if self.state == 'pauza':
                gap = t - (self.last_sound or t)
                ln = self._len(self.slide)
                self.anchor = None             # po pauzie pierwsze uderzenie ustawia pozycję od nowa
                if self.carried and gap > 1.2 and ln and self.pos < 0.3 * ln:
                    # długa pauza tuż po przejściu na nowy slajd = przerwa między zwrotkami: zwrotka zaczyna się
                    # od początku slajdu (liczenie sylab mogło trochę wyprzedzić śpiew)
                    self.pos = 0.0
                self.carried = False
                if self.shown != self.slide and ln and self.pos >= self.SNAP * ln:
                    # po pauzie śpiew zaczyna już następny slajd (wyświetlony z wyprzedzeniem)
                    self.slide, self.pos = self.shown, 0.0
                elif ln and self.pos >= ln - 1.0 and gap > 1.5:
                    nxt = self._next_text_slide(self.slide)
                    if nxt is not None:
                        self.slide = self.shown = nxt
                        self.pos = 0.0
                        ev.append(('advance', nxt))
            self.state = 'gra'
            self.last_sound = t
        elif self.state == 'gra' and self.last_sound is not None and t - self.last_sound > self.SILENCE:
            self.state = 'pauza'
        if self.state == 'gra':
            if self.anchor is not None and self.t_onset is not None:
                # między uderzeniami pozycja rośnie z tempem, ale najwyżej do następnej sylaby
                self.pos = max(self.pos, self.anchor + min(0.95, (t - self.t_onset) / self.tempo.period))
            else:
                self.pos += dt * self.tempo.spm / 60.0
            ln = self._len(self.slide)
            if ln and self.shown == self.slide and self.pos >= ln - self.lead:
                nxt = self._next_text_slide(self.slide)
                if nxt is not None:
                    self.shown = nxt
                    ev.append(('advance', nxt))
            if ln and self.pos >= ln and self.shown != self.slide:
                self.slide, self.pos = self.shown, self.pos - ln
                self.carried = True
                if self.anchor is not None:
                    self.anchor -= ln
            self.pos = min(self.pos, ln + 2) if ln else self.pos
        return ev


# ---------------------------------------------------------------------------------------------------------------
# mikrofon
# ---------------------------------------------------------------------------------------------------------------
class Listener:
    """Mikrofon → (czas, dB, uderzenie, szum) w kolejce; analiza w wątku karty dźwiękowej, odbiór w wątku Qt."""

    def __init__(self, device=None):
        self.device, self.stream = device, None
        self.q = collections.deque(maxlen=500)
        self.an = Analyzer()
        self.lock = threading.Lock()
        self.error = ""
        self.words = None                            # WordStream – gdy włączone rozpoznawanie słów

    def start(self):
        import numpy as np
        import sounddevice as sd

        def cb(indata, frames, tinfo, status):
            x = indata[:, 0] if indata.ndim > 1 else indata
            ws = self.words
            if ws is not None:                       # rozpoznawanie słów: ten sam dźwięk jako int16
                ws.feed((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
            db, onset = self.an.feed(np.asarray(x, dtype=np.float32))
            with self.lock:
                self.q.append((time.monotonic(), db, onset, self.an.noise_db))

        self.stream = sd.InputStream(samplerate=SR, blocksize=BLOCK, channels=1, dtype='float32',
                                     device=self.device, callback=cb)
        self.stream.start()

    def read(self):
        with self.lock:
            out = list(self.q)
            self.q.clear()
        return out

    def stop(self):
        if self.words is not None:
            self.words.stop()
            self.words = None
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None


def input_devices():
    """[(indeks, nazwa)] urządzeń wejściowych (mikrofony, wejścia liniowe)."""
    try:
        import sounddevice as sd
        return [(i, d['name']) for i, d in enumerate(sd.query_devices()) if d.get('max_input_channels', 0) > 0]
    except Exception:
        return []


# ===============================================================================================================
# SŁOWA: rozpoznawanie mowy / śpiewu (Vosk, bez internetu) → pozycja w tekście, repetycje, wyszukiwanie pieśni
# ===============================================================================================================
import json
import os
import unicodedata

MODELS = {   # mały model (~50 MB) – działa na zwykłym laptopie, pozwala zawęzić słownik do słów pieśni
    'pl': ("vosk-model-small-pl-0.22", "https://alphacephei.com/vosk/models/vosk-model-small-pl-0.22.zip", 50),
    'en': ("vosk-model-small-en-us-0.15", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip", 40),
    'de': ("vosk-model-small-de-0.15", "https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip", 45),
    'fr': ("vosk-model-small-fr-0.22", "https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip", 41),
    'es': ("vosk-model-small-es-0.42", "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip", 39),
    'it': ("vosk-model-small-it-0.22", "https://alphacephei.com/vosk/models/vosk-model-small-it-0.22.zip", 48),
    'pt': ("vosk-model-small-pt-0.3", "https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip", 31),
    'uk': ("vosk-model-small-uk-v3-nano", "https://alphacephei.com/vosk/models/vosk-model-small-uk-v3-nano.zip", 73),
    'cs': ("vosk-model-small-cs-0.4-rhasspy", "https://alphacephei.com/vosk/models/vosk-model-small-cs-0.4-rhasspy.zip", 44),
}


def data_dir():
    if os.name == 'nt':
        return os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), "LiberCanticorum")
    return os.path.join(os.environ.get('XDG_DATA_HOME', os.path.expanduser('~/.local/share')), "LiberCanticorum")


def model_path(lang='pl'):
    name = MODELS.get(lang, MODELS['pl'])[0]
    return os.path.join(data_dir(), "rozpoznawanie_mowy", name)


def have_vosk():
    try:
        import vosk  # noqa: F401
        return True
    except Exception:
        return False


def have_model(lang='pl'):
    return os.path.isfile(os.path.join(model_path(lang), "am", "final.mdl")) or \
        os.path.isdir(os.path.join(model_path(lang), "graph"))


def download_model(lang='pl', progress=None):
    """Pobiera i rozpakowuje model (bez ścieżek wychodzących poza folder modelu). progress(bajty, razem) → False
    przerywa."""
    import tempfile
    import urllib.request
    import zipfile
    name, url, _ = MODELS.get(lang, MODELS['pl'])
    dest = os.path.dirname(model_path(lang))
    os.makedirs(dest, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix=".zip", dir=dest)
    os.close(fd)
    try:
        with urllib.request.urlopen(url, timeout=30) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if progress and progress(got, total) is False:
                    raise InterruptedError("przerwano")
        root = os.path.realpath(dest)
        with zipfile.ZipFile(tmp) as z:
            for m in z.infolist():
                target = os.path.realpath(os.path.join(dest, m.filename))
                if not target.startswith(root + os.sep):
                    raise ValueError(f"niebezpieczna ścieżka w archiwum: {m.filename}")
            z.extractall(dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return model_path(lang)


def fold(w):
    """Słowo do porównań: małe litery, bez polskich znaków i interpunkcji."""
    w = unicodedata.normalize("NFKD", (w or "").lower().replace("ł", "l"))
    return "".join(c for c in w if c.isalpha())


def similar(a, b):
    """Czy rozpoznane słowo pasuje do słowa z tekstu (śpiew zniekształca końcówki i samogłoski)."""
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) >= 4 and (a.startswith(b[:4]) or b.startswith(a[:4])):
        return True
    if abs(len(a) - len(b)) > 2 or min(len(a), len(b)) < 3:
        return False
    # odległość edycyjna ≤ 1 (krótkie) / ≤ 2 (długie)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] <= (1 if max(len(a), len(b)) < 7 else 2)


class WordIndex:
    """Słowa wszystkich slajdów po kolei: (slajd, pozycja końca słowa w sylabach, słowo do porównań).
    locate() szuka miejsca, w którym kończy się ostatnio rozpoznany fragment – także wstecz (repetycja refrenu)."""

    def __init__(self, timeline):
        self.tok = []
        for i, sl in enumerate(timeline.slides):
            for w, p, n in sl['words']:
                f = fold(w)
                if f:
                    self.tok.append((i, p + n, f))

    def vocabulary(self):
        return sorted({t[2] for t in self.tok})

    def flat_index(self, slide, pos):
        """Pozycja w ciągu słów odpowiadająca (slajd, sylaba)."""
        best = 0
        for k, (i, end, _) in enumerate(self.tok):
            if i < slide or (i == slide and end <= pos + 0.5):
                best = k
        return best

    def locate(self, heard, cur, window=7):
        """heard – ostatnio rozpoznane słowa (już złożone); cur – bieżąca pozycja w ciągu słów.
        → (indeks słowa, liczba dopasowanych słów) albo None. Dopasowanie: najdłuższy wspólny podciąg
        ostatnich słów z fragmentem tekstu (śpiew gubi i przekręca słowa), remis – bliżej bieżącego miejsca,
        chętniej do przodu."""
        h = [fold(w) for w in heard if fold(w)][-window:]
        if len(h) < 2 or not self.tok:
            return None
        n = len(self.tok)
        best = None
        for j in range(n):
            if not (similar(h[-1], self.tok[j][2]) or (len(h) > 2 and similar(h[-2], self.tok[j][2]))):
                continue
            lo = max(0, j - len(h) - 2)
            seg = [t[2] for t in self.tok[lo:j + 1]]
            # LCS z „podobnych” słów
            dp = [[0] * (len(seg) + 1) for _ in range(len(h) + 1)]
            for a in range(1, len(h) + 1):
                for b in range(1, len(seg) + 1):
                    dp[a][b] = dp[a - 1][b - 1] + 1 if similar(h[a - 1], seg[b - 1]) else max(dp[a - 1][b], dp[a][b - 1])
            score = dp[len(h)][len(seg)]
            dist = (j - cur) if j >= cur else 2.5 * (cur - j)      # wstecz drożej (ale repetycja jest możliwa)
            key = (score, -dist)
            if best is None or key > best[0]:
                best = (key, j, score)
        if best is None:
            return None
        _, j, score = best
        near = -6 <= j - cur <= 25
        if score >= 3 or (score >= 2 and near):
            return j, score
        return None


class SongSpotter:
    """Rozpoznawanie, JAKA to pieśń: słowa z mikrofonu porównywane z tekstami w bazie. Liczą się pary kolejnych słów
    i rzadkie słowa (waga jak w wyszukiwarkach – „Panie” jest w setkach pieśni, „Barka”, „brzegu” w kilku);
    słowa przekręcone przy śpiewie dopasowywane są w przybliżeniu."""

    def __init__(self, songs):
        """songs: [(id, tytuł, tekst)]."""
        self.idx = []
        df = collections.Counter()
        for sid, title, text in songs:
            ws = [fold(w) for w in RE_WORD.findall(RE_TITLE.sub(" ", f"{title} {text}"))]
            ws = [w for w in ws if w]
            sw = set(ws)
            df.update(sw)
            self.idx.append((sid, title, sw, set(zip(ws, ws[1:]))))
        n = max(1, len(self.idx))
        self.idf = {w: math.log((n + 1) / (c + 0.5)) for w, c in df.items()}
        self.by_prefix = collections.defaultdict(set)    # przybliżone dopasowanie: pierwsze 4 litery
        for w in df:
            self.by_prefix[w[:4]].add(w)

    def _norm(self, w):
        """Rozpoznane słowo → słowo ze słownika pieśni (dokładnie albo w przybliżeniu)."""
        if w in self.idf:
            return w
        for c in self.by_prefix.get(w[:4], ()):
            if similar(w, c):
                return c
        return w

    def search(self, heard, top=5):
        ws = [self._norm(fold(w)) for w in heard if fold(w)]
        if len(ws) < 3:
            return []
        uni = {w for w in ws if len(w) >= 3}
        bi = set(zip(ws, ws[1:]))
        out = []
        for sid, title, sw, sb in self.idx:
            s = sum(self.idf.get(w, 0) for w in uni & sw) + sum(2 + self.idf.get(b, 0) for a, b in bi & sb)
            if s > 0:
                out.append((round(s, 1), sid, title))
        out.sort(key=lambda x: -x[0])
        return out[:top]


class WordStream:
    """Rozpoznawanie słów w osobnym wątku (Vosk). feed(bajty int16) z wątku dźwięku; read() → (nowe słowa,
    słowa w toku). set_words(lista) zawęża słownik do słów pieśni (dużo lepsza trafność przy śpiewie);
    set_words(None) – pełny słownik (wyszukiwanie pieśni)."""

    def __init__(self, lang='pl'):
        import queue
        import vosk
        vosk.SetLogLevel(-1)
        self.vosk = vosk
        self.model = vosk.Model(model_path(lang))
        self.q = queue.Queue(maxsize=400)
        self.lock = threading.Lock()
        self.final, self.partial = [], []
        self._grammar = None
        self._new_grammar = False
        self.alive = True
        self.rec = self._make()
        self.th = threading.Thread(target=self._run, daemon=True)
        self.th.start()

    def _make(self):
        if self._grammar:
            return self.vosk.KaldiRecognizer(self.model, SR, json.dumps(self._grammar + ["[unk]"], ensure_ascii=False))
        return self.vosk.KaldiRecognizer(self.model, SR)

    def set_words(self, words):
        with self.lock:
            self._grammar = sorted(set(words)) if words else None
            self._new_grammar = True

    def feed(self, data):
        try:
            self.q.put_nowait(data)
        except Exception:
            pass                                    # za wolny komputer – lepiej zgubić kawałek niż się spóźnić

    def _run(self):
        while self.alive:
            try:
                data = self.q.get(timeout=0.3)
            except Exception:
                continue
            with self.lock:
                if self._new_grammar:
                    self.rec = self._make()
                    self._new_grammar = False
            if self.rec.AcceptWaveform(data):
                words = json.loads(self.rec.Result()).get("text", "").split()
                with self.lock:
                    self.final += [w for w in words if w != "[unk]"]
                    self.partial = []
            else:
                words = json.loads(self.rec.PartialResult()).get("partial", "").split()
                with self.lock:
                    self.partial = [w for w in words if w != "[unk]"]

    def read(self):
        with self.lock:
            new, self.final = self.final, []
            return new, list(self.partial)

    def stop(self):
        self.alive = False
