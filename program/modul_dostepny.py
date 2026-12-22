"""Tryb dostępny – dla osób niewidomych (czytnik ekranu NVDA / JAWS, monitor brajlowski).

Jedno okno ze zwykłymi kontrolkami (lista, pole tekstowe), które czytnik ekranu dobrze obsługuje, i komendami
z klawiatury. Każda odpowiedź programu idzie jako komunikat do czytnika ekranu (UIA Notification – NVDA czyta go
i pokazuje na monitorze brajlowskim), do paska stanu i do historii komunikatów (Ctrl+K – do przeczytania brajlem
w swoim tempie); opcjonalnie także mową systemową.

Pierwsze funkcje – nauka i prowadzenie głosu: tekst pieśni do czytania, głosy z nut (mój głos sam / na tle /
bez mojego / wszystkie), fraza po frazie (posłuchaj i powtórz), dźwięk początkowy i akord tonacji, tempo,
transpozycja, metronom, slajdy w czasie pokazu. Komendy są w jednej tabeli (COMMANDS), więc kolejne funkcje
programu dochodzą jako kolejne wiersze – i od razu trafiają do pomocy F1.
"""
import re
import threading

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QAccessible
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QComboBox, QCheckBox, QSplitter, QWidget, QPushButton)

import modul_proba as P

MODES = [('all', "wszystkie głosy"), ('mine_bg', "mój głos na tle pozostałych"), ('mine', "tylko mój głos"),
         ('minus', "pozostałe głosy bez mojego – śpiewam sama")]
PC_PL = ["c", "cis", "d", "dis", "e", "f", "fis", "g", "gis", "a", "b", "h"]
OCT_PL = {1: "kontra", 2: "wielkie", 3: "małe", 4: "razkreślne", 5: "dwukreślne", 6: "trzykreślne", 7: "czterokreślne"}


def _tr(s, **kw):
    try:
        import modul_i18n
        t = modul_i18n.tr_template(s) or s
    except Exception:
        t = s
    for k, v in kw.items():
        t = t.replace("{" + k + "}", str(v))
    return t


def spoken_note(m):
    """Nazwa dźwięku do przeczytania: „g razkreślne” (po polsku) albo „G4”."""
    m = int(round(m))
    try:
        import modul_i18n
        pl = modul_i18n.LANG == 'pl'
    except Exception:
        pl = True
    if not pl:
        return P.note_name(m)
    o = m // 12 - 1
    name = PC_PL[m % 12]
    if o <= 2:
        name = name.capitalize()
    return f"{name} {OCT_PL.get(o, str(o))}"


def phrases_from_notes(notes, max_len=9.0):
    """Frazy z nut jednego głosu: podział na pauzach (≥ 0,2 s) i po długich dźwiękach. [(początek, koniec)] w s."""
    if not notes:
        return []
    notes = sorted(notes)
    durs = sorted(n[1] for n in notes)
    med = durs[len(durs) // 2]
    out, start = [], notes[0][0]
    for k, (s, d, p, v) in enumerate(notes):
        end = s + d
        nxt = notes[k + 1][0] if k + 1 < len(notes) else None
        long_note = d >= 2.2 * med and end - start > 2.0
        rest = nxt is not None and nxt - end >= 0.2
        too_long = end - start >= max_len
        if nxt is None or rest or long_note or too_long:
            out.append((start, end))
            if nxt is not None:
                start = nxt
    return out


class AccessibleWindow(QDialog):
    _rendered = Signal(object, object)

    def __init__(self, mw):
        super().__init__(mw)
        self.mw, self.db = mw, mw.db
        self.setWindowTitle("Liber Canticorum – tryb dostępny")
        self.setAccessibleName("Liber Canticorum – tryb dostępny")
        self.resize(1000, 700)
        self.sid, self.song = None, None
        self.voices, self.mine, self.mode = [], 0, 'mine_bg'
        self.eng = P.Engine()
        self.tempo, self.transp = 100, 0
        self.stem_key, self.want = None, None
        self.phr, self.phr_i, self.phr_text = [], -1, []
        self.log = []
        self.tts = None
        self._rendered.connect(self._on_rendered)
        self._build()
        self._commands()
        self.timer = QTimer(self, interval=100, timeout=self._tick)
        self.fill_list()
        QTimer.singleShot(300, lambda: self.say(_tr("Tryb dostępny. F1 – lista klawiszy. Strzałki – wybór pieśni.")))

    # ---------------- budowa
    def _build(self):
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        lab = QLabel("&Szukaj:")
        self.q = QLineEdit()
        self.q.setAccessibleName("Szukaj pieśni")
        self.q.setPlaceholderText("tytuł albo słowa")
        lab.setBuddy(self.q)
        self.q.textChanged.connect(lambda *_: self.search_timer.start())
        self.q.returnPressed.connect(lambda: self.lst.setFocus())
        self.search_timer = QTimer(self, singleShot=True, interval=350, timeout=self.fill_list)
        top.addWidget(lab)
        top.addWidget(self.q, 1)
        lab2 = QLabel("&Pokaż:")
        self.src = QComboBox()
        self.src.setAccessibleName("Które pieśni")
        self.src.addItem("Wszystkie pieśni", 'all')
        self.src.addItem("Pieśni z zestawu", 'set')
        lab2.setBuddy(self.src)
        self.src.setCurrentIndex(1 if self.mw.set_entries() else 0)
        self.src.currentIndexChanged.connect(self.fill_list)
        top.addWidget(lab2)
        top.addWidget(self.src)
        lay.addLayout(top)
        sp = QSplitter()
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        l3 = QLabel("&Lista pieśni:")
        self.lst = QListWidget()
        self.lst.setAccessibleName("Lista pieśni")
        l3.setBuddy(self.lst)
        self.lst.currentRowChanged.connect(self._song_chosen)
        self.lst.itemActivated.connect(lambda *_: self.txt.setFocus())
        ll.addWidget(l3)
        ll.addWidget(self.lst, 1)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        l4 = QLabel("&Tekst pieśni:")
        self.txt = QPlainTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setTextInteractionFlags(Qt.TextSelectableByKeyboard | Qt.TextSelectableByMouse)
        self.txt.setAccessibleName("Tekst pieśni")
        self.txt.setStyleSheet("font-size: 16pt;")
        l4.setBuddy(self.txt)
        rl.addWidget(l4)
        rl.addWidget(self.txt, 1)
        sp.addWidget(left)
        sp.addWidget(right)
        sp.setSizes([350, 650])
        lay.addWidget(sp, 1)
        row = QHBoxLayout()
        self.chords = QCheckBox("Tekst z &akordami")
        self.chords.toggled.connect(lambda *_: self.show_text())
        row.addWidget(self.chords)
        self.speech = QCheckBox("Także mowa s&ystemowa (gdy czytnik ekranu nie czyta komunikatów)")
        self.speech.setChecked(self.mw.settings.value("dostepny_mowa", False, type=bool))
        self.speech.toggled.connect(lambda on: self.mw.settings.setValue("dostepny_mowa", on))
        row.addWidget(self.speech)
        self.autostart = QCheckBox("&Uruchamiaj program od razu w tym trybie")
        self.autostart.setChecked(self.mw.settings.value("dostepny_start", False, type=bool))
        self.autostart.toggled.connect(lambda on: self.mw.settings.setValue("dostepny_start", on))
        row.addWidget(self.autostart)
        row.addStretch(1)
        b = QPushButton("Pomoc – klawisze (F1)")
        b.clicked.connect(self.help)
        row.addWidget(b)
        lay.addLayout(row)
        self.status = QLabel()
        self.status.setAccessibleName("Komunikat")
        self.status.setWordWrap(True)
        self.status.setFocusPolicy(Qt.StrongFocus)
        self.status.setTextInteractionFlags(Qt.TextSelectableByKeyboard)
        self.status.setStyleSheet("font-size: 14pt; font-weight: bold;")
        lay.addWidget(self.status)

    # ---------------- komendy (jedna tabela – pomoc F1 powstaje z niej)
    def _commands(self):
        self.COMMANDS = [
            ("Pieśni", None, None),
            ("Ctrl+F", "przejdź do szukania", lambda: self.q.setFocus()),
            ("Ctrl+L", "przejdź do listy pieśni", lambda: self.lst.setFocus()),
            ("Ctrl+T", "przejdź do tekstu pieśni (strzałki – wiersz po wierszu, także brajlem)", lambda: self.txt.setFocus()),
            ("Ctrl+I", "informacje o pieśni: tonacja, metrum, tempo, głosy, uwagi z zestawu", self.info),
            ("Ctrl+Z", "przełącz: wszystkie pieśni / pieśni z zestawu", self.toggle_source),
            ("Głosy z nut", None, None),
            ("F5", "graj / pauza", self.play_pause),
            ("Shift+F5", "od początku", self.from_start),
            ("Escape", "zatrzymaj", self.stop),
            ("Ctrl+G", "następny głos jako „mój” (np. alt)", lambda: self.next_voice(1)),
            ("Ctrl+Shift+G", "poprzedni głos jako „mój”", lambda: self.next_voice(-1)),
            ("F9", "następny sposób słuchania: mój głos na tle / tylko mój / bez mojego / wszystkie", self.next_mode),
            ("Ucz się frazami", None, None),
            ("F6", "następna fraza (zagra ją i zatrzyma się – powtórz)", lambda: self.phrase(1)),
            ("Shift+F6", "poprzednia fraza", lambda: self.phrase(-1)),
            ("F7", "powtórz bieżącą frazę", lambda: self.phrase(0)),
            ("F8", "dźwięk początkowy mojego głosu (dla frazy albo pieśni)", self.start_note),
            ("Shift+F8", "akord tonacji i jej nazwa", self.key_chord),
            ("Tempo i strój", None, None),
            ("Ctrl+Up", "o pół tonu wyżej", lambda: self.transpose(1)),
            ("Ctrl+Down", "o pół tonu niżej", lambda: self.transpose(-1)),
            ("Ctrl+Right", "szybciej (+10 %)", lambda: self.set_tempo(10)),
            ("Ctrl+Left", "wolniej (−10 %)", lambda: self.set_tempo(-10)),
            ("Ctrl+M", "metronom włącz / wyłącz", self.metronome),
            ("Pokaz slajdów (gdy trwa)", None, None),
            ("Page Down", "następny slajd na rzutniku", lambda: self.slide('next')),
            ("Page Up", "poprzedni slajd", lambda: self.slide('prev')),
            ("Ctrl+B", "czarny ekran na rzutniku", lambda: self.slide('black')),
            ("Inne", None, None),
            ("Ctrl+K", "historia komunikatów (do przeczytania brajlem)", self.history),
            ("F1", "ta lista klawiszy", self.help),
            ("Ctrl+W", "zamknij tryb dostępny", self.close),
        ]
        for key, _, fn in self.COMMANDS:
            if fn is None:
                continue
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.WindowShortcut)
            sc.activated.connect(fn)

    def help(self):
        lines = []
        for key, desc, fn in self.COMMANDS:
            lines.append(f"\n{_tr(key)}:" if fn is None else f"{key} – {_tr(desc)}")
        self._text_dialog(_tr("Klawisze trybu dostępnego"), "\n".join(lines).strip())

    def _text_dialog(self, title, text):
        d = QDialog(self)
        d.setWindowTitle(title)
        lay = QVBoxLayout(d)
        t = QPlainTextEdit(text)
        t.setReadOnly(True)
        t.setTextInteractionFlags(Qt.TextSelectableByKeyboard | Qt.TextSelectableByMouse)
        t.setAccessibleName(title)
        t.setStyleSheet("font-size: 14pt;")
        lay.addWidget(t)
        b = QPushButton("Zamknij (Escape)")
        b.clicked.connect(d.accept)
        lay.addWidget(b)
        d.resize(700, 600)
        t.setFocus()
        d.exec()

    def history(self):
        self._text_dialog(_tr("Historia komunikatów"), "\n".join(reversed(self.log[-200:])) or _tr("(pusto)"))

    # ---------------- komunikaty
    def say(self, text, polite=False):
        """Komunikat: do czytnika ekranu (i brajla), na pasek stanu, do historii; opcjonalnie mowa systemowa.
        polite – nie przerywa czytania (np. po zmianie pieśni na liście czytnik najpierw czyta jej tytuł)."""
        text = str(text)
        if getattr(self, '_quiet', False):
            self.status.setText(text)
            return
        self.status.setText(text)
        self.log.append(text)
        try:
            from PySide6.QtGui import QAccessibleAnnouncementEvent
            ev = QAccessibleAnnouncementEvent(self.status, text)
            try:
                ev.setPoliteness(QAccessible.AnnouncementPoliteness.Polite if polite else
                                 QAccessible.AnnouncementPoliteness.Assertive)
            except Exception:
                pass
            QAccessible.updateAccessibility(ev)
        except Exception:                               # starsze Qt – czytnik przeczyta zmianę nazwy kontrolki
            self.status.setAccessibleDescription(text)
        if self.speech.isChecked():
            try:
                if self.tts is None:
                    from PySide6.QtTextToSpeech import QTextToSpeech
                    self.tts = QTextToSpeech(self)
                self.tts.stop()
                self.tts.say(text)
            except Exception:
                pass

    # ---------------- pieśni
    def fill_list(self):
        mode = self.src.currentData()
        q = self.q.text().strip()
        if mode == 'set':
            ids = [sid for _, sid in self.mw.set_entries()]
            rows = [self.db.get(sid) for sid in ids]
            rows = [r for r in rows if r and (not q or P_fold(q) in P_fold(r['title']))]
        else:
            rows = list(self.db.search(q))[:500]
        cur = self.sid
        self._quiet = True
        self.lst.blockSignals(True)
        self.lst.clear()
        for k, r in enumerate(rows):
            key = self.mw.song_key(r['id'])[0]
            extra = ", ".join(x for x in (key, r['spiewnik'] if 'spiewnik' in r.keys() else "") if x)
            label = (f"{k + 1}. " if mode == 'set' else "") + r['title'] + (f" – {extra}" if extra else "")
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, r['id'])
            self.lst.addItem(it)
        self.lst.blockSignals(False)
        row = next((i for i in range(self.lst.count()) if self.lst.item(i).data(Qt.UserRole) == cur), 0)
        if self.lst.count():
            self.lst.setCurrentRow(row)
        self._quiet = False
        self.status.setText(_tr("Pieśni na liście: {n}", n=self.lst.count()))

    def toggle_source(self):
        self.src.setCurrentIndex(1 - self.src.currentIndex())
        self.say(self.src.currentText() + ". " + _tr("Pieśni na liście: {n}", n=self.lst.count()))
        self.lst.setFocus()

    def _song_chosen(self, row):
        it = self.lst.item(row) if row >= 0 else None
        if not it:
            return
        sid = it.data(Qt.UserRole)
        if sid == self.sid:
            return
        self.stop()
        self.sid = sid
        self.song = self.db.get(sid)
        self.mw._set_cur(sid)
        self.transp = self.mw.settings.value(f"proba_transp/{sid}", 0, type=int)
        self.show_text()
        self._load_voices()

    def show_text(self):
        if not self.song:
            return
        import liber_canticorum as L
        lines = [self.song['title'], ""]
        if self.chords.isChecked() and (self.song.get('akordy') or '').strip():
            lines += self.song['akordy'].splitlines()
        else:
            for label, vl in L.song_blocks(self.song):
                if label:
                    lines.append(label)
                lines += vl
                lines.append("")
        self.txt.setPlainText("\n".join(lines).strip())

    def info(self):
        if not self.song:
            return self.say(_tr("Nie wybrano pieśni."))
        parts = [self.song['title']]
        key, orig, k = self.mw.song_key(self.sid)
        if key:
            parts.append(_tr("tonacja {a}", a=key) + (_tr(", w nutach {a}", a=orig) if k else ""))
        if self.voices:
            names = [v.name.split()[0] for v in self.voices if not v.chords]
            parts.append(_tr("głosy: {a}", a=", ".join(names)) + "; " +
                         _tr("mój głos: {a}", a=self.voices[self.mine].name.split()[0]))
            if self.meter:
                parts.append(_tr("metrum {a}", a=f"{self.meter[0]}/{self.meter[1]}"))
            parts.append(_tr("tempo ćwierćnuta {n} na minutę", n=int(round(self.bpm0 * self.tempo / 100))))
            if self.phr:
                parts.append(_tr("fraz: {n}", n=len(self.phr)))
        else:
            parts.append(_tr("brak nut do odtworzenia"))
        entries = self.mw.set_entries()
        k2 = next((i for i, (_, s) in enumerate(entries) if s == self.sid), None)
        if k2 is not None:
            part = entries[k2][0]
            j = sum(1 for p, _ in entries[:k2] if p == part)
            notes = self.mw.setlist.notes(part, j)
            parts.append(_tr("w zestawie nr {n}", n=k2 + 1))
            for f, lab in (('wykonawca', "wykonawca"), ('tonacja', "tonacja w zestawie"), ('uwagi', "uwagi"),
                           ('zwroc', "zwrócić uwagę")):
                if notes.get(f):
                    parts.append(f"{_tr(lab)}: {notes[f]}")
        self.say(". ".join(parts) + ".")

    # ---------------- głosy
    def _load_voices(self):
        import modul_nuty as mn
        self.voices, self.phr, self.phr_i = [], [], -1
        self.eng.stems = None
        mid = None
        try:
            mid = self.mw.song_midi(self.song)
        except Exception:
            mid = None
        if not mid:
            self.say(_tr("Bez nut do odtworzenia."), polite=True)
            return
        try:
            raw, _ = mn.load_midi(bytes(mid))
            self.voices = P.apply_saved_names(mn.prepare_voices(raw, split=True), bytes(mid), self.mw.settings)
            self.beats, self.meter = P.midi_beats(bytes(mid))
            self.bpm0, _ = mn.midi_bpm(bytes(mid))
            self.lyrics = mn.load_midi_lyrics(bytes(mid))
        except Exception as e:
            self.voices = []
            self.say(_tr("Nie da się odczytać nut: {a}", a=e))
            return
        sung = [i for i, v in enumerate(self.voices) if not v.chords]
        want = self.mw.settings.value("dostepny_glos", "Alt")
        self.mine = next((i for i in sung if self.voices[i].name.lower().startswith(want.lower())),
                         sung[1] if len(sung) > 1 else (sung[0] if sung else 0))
        self._make_phrases()
        self._render()
        self.say(_tr("Głosy: {n}, mój głos: {b}.", n=len(sung), b=self.voices[self.mine].name.split()[0]), polite=True)

    def _make_phrases(self):
        import modul_nuty as mn
        self.phr, self.phr_text = [], []
        if self.lyrics:
            groups, chunks = mn.lyric_layout(self.lyrics)
            end_all = max((n[0] + n[1] for v in self.voices for n in v.notes), default=0)
            for a, b in chunks:
                start = groups[a][0]
                end = groups[b][0] if b < len(groups) else end_all
                words = "".join((g[1][0] if g[1] else "") for g in groups[a:b]).strip()
                self.phr.append((start, end))
                self.phr_text.append(re.sub(r"\s+", " ", words))
        if len(self.phr) < 2 and self.voices:
            self.phr = phrases_from_notes(self.voices[self.mine].notes)
            self.phr_text = [""] * len(self.phr)

    def _render(self):
        key = (self.sid, self.tempo, self.transp, tuple(v.name for v in self.voices))
        if key == self.stem_key or not self.voices:
            return
        self.want = key
        voices, tempo, tr = list(self.voices), self.tempo / 100, self.transp
        instr = 'sf:0:52' if self._sf() is not None else 'wb:aa'
        sf = self._sf()

        def work():
            try:
                st = P.render_stems(voices, tempo, tr, instr, sf, P.SR, cancel=lambda: self.want != key)
            except Exception as e:
                st = e
            self._rendered.emit(key, st)
        threading.Thread(target=work, daemon=True).start()

    def _sf(self):
        if not hasattr(self, '_sf_obj'):
            self._sf_obj = None
            try:
                import modul_brzmienia as B
                for p in B.find_soundfonts(self.mw.settings.value("soundfont", "") or ""):
                    try:
                        self._sf_obj = B.load_soundfont(p)
                        break
                    except Exception:
                        continue
            except Exception:
                pass
        return self._sf_obj

    def _on_rendered(self, key, stems):
        if key != self.want or stems is None or isinstance(stems, Exception):
            if isinstance(stems, Exception):
                self.say(_tr("Nie udało się przygotować głosów: {a}", a=stems))
            return
        self.want = None
        was = self.eng.playing
        pos_score = self.eng.audible_pos() / P.SR * (self.stem_tempo if self.stem_key else 1)
        self.eng.playing = False
        self.eng.stems = stems
        self.stem_key, self.stem_tempo = key, self.tempo / 100
        self.eng.pos = min(stems.shape[1] - 1, int(pos_score / self.stem_tempo * P.SR))
        self._gains()
        self._click()
        if was:
            self.eng.playing = True

    def _gains(self):
        n = len(self.voices)
        g = np.ones(n, np.float32)
        for i, v in enumerate(self.voices):
            if self.mode == 'mine_bg':
                g[i] = 1.0 if i == self.mine else 0.3
            elif self.mode == 'mine':
                g[i] = 1.0 if i == self.mine else 0.0
            elif self.mode == 'minus':
                g[i] = 0.0 if i == self.mine else 0.85
        self.eng.gains = g

    def _click(self):
        if self.eng.stems is None:
            return
        N = self.eng.stems.shape[1]
        click = np.zeros(N, np.float32)
        for t, acc in self.beats:
            a = int(t / (self.tempo / 100) * P.SR)
            if a >= N:
                break
            w = P.click_wave(acc)
            click[a:a + len(w)] += w[:N - a]
        self.eng.click = click
        self.eng.click_gain = 0.4 if self.mw.settings.value("dostepny_metronom", False, type=bool) else 0.0

    def _ready(self):
        if not self.voices:
            self.say(_tr("Ta pieśń nie ma nut do odtworzenia."))
            return False
        if self.eng.stems is None:
            self.say(_tr("Chwilę – przygotowuję głosy."))
            return False
        if not self.eng.ensure_stream():
            self.say(_tr("Brak dźwięku: {a}", a=self.eng.error))
            return False
        return True

    def play_pause(self):
        if self.eng.playing:
            self.stop()
            self.say(_tr("Pauza."))
            return
        if not self._ready():
            return
        self.eng.loop, self.eng.stop_at_b = None, False
        if self.eng.pos >= self.eng.length - 10:
            self.eng.pos = 0
        self._start()
        self.say(_tr("Gram: {a}.", a=_tr(dict(MODES)[self.mode])))

    def _start(self):
        self.eng.anchors.clear()
        self.eng.start_pos = self.eng.pos
        self.eng.preroll, self.eng.ppos, self.eng.finished = None, 0, False
        self.eng.playing = True
        self.timer.start()

    def from_start(self):
        self.stop()
        self.eng.pos = 0
        self.phr_i = -1
        self.play_pause()

    def stop(self):
        if self.eng.playing:
            self.eng.pos = self.eng.audible_pos()
        self.eng.playing = False
        self.eng.stop_at_b = False
        self.timer.stop()

    def _tick(self):
        if self.eng.finished and not self.eng.playing:
            self.eng.finished = False
            self.timer.stop()
            if self.eng.stop_at_b:
                self.eng.stop_at_b = False
                self.say(_tr("Koniec frazy {n}. F7 – jeszcze raz, F6 – dalej.", n=self.phr_i + 1))
            else:
                self.eng.pos = 0
                self.say(_tr("Koniec pieśni."))

    def next_voice(self, d):
        sung = [i for i, v in enumerate(self.voices) if not v.chords]
        if not sung:
            return self.say(_tr("Brak głosów."))
        k = sung.index(self.mine) if self.mine in sung else 0
        self.mine = sung[(k + d) % len(sung)]
        name = self.voices[self.mine].name.split()[0]
        self.mw.settings.setValue("dostepny_glos", name)
        self._gains()
        if not self.lyrics:
            self.phr = phrases_from_notes(self.voices[self.mine].notes)
            self.phr_text = [""] * len(self.phr)
        self.say(_tr("Mój głos: {a}.", a=name))

    def next_mode(self):
        keys = [m for m, _ in MODES]
        self.mode = keys[(keys.index(self.mode) + 1) % len(keys)]
        self._gains()
        self.say(_tr(dict(MODES)[self.mode]).capitalize() + ".")

    # ---------------- frazy
    def phrase(self, d):
        if not self._ready():
            return
        if not self.phr:
            return self.say(_tr("Nie udało się podzielić pieśni na frazy."))
        if d == 0 and self.phr_i < 0:
            d = 1
        self.phr_i = max(0, min(len(self.phr) - 1, self.phr_i + d))
        a, b = self.phr[self.phr_i]
        t = self.tempo / 100
        self.stop()
        self.eng.loop = (max(0, int((a - 0.1) / t * P.SR)), int((b + 0.25) / t * P.SR))
        self.eng.stop_at_b = True
        self.eng.pos = self.eng.loop[0]
        words = self.phr_text[self.phr_i] if self.phr_i < len(self.phr_text) else ""
        first = self._first_note(a, b)
        msg = _tr("Fraza {n} z {m}", n=self.phr_i + 1, m=len(self.phr))
        if first is not None:
            msg += ", " + _tr("zaczyna: {a}", a=spoken_note(first))
        if words:
            msg += ": " + words
        self.say(re.sub(r"[,;:\s]+$", "", msg) + ("" if re.search(r"[.!?…]$", msg) else "."))
        QTimer.singleShot(700, self._start)            # chwila na komunikat, potem fraza

    def _first_note(self, a, b):
        if not self.voices:
            return None
        for s, dur, p, _ in sorted(self.voices[self.mine].notes):
            if s >= a - 0.05 and s < b:
                return p + self.transp
        return None

    def _play_notes(self, pitches, dur=1.4):
        if not self.eng.ensure_stream():
            return
        import modul_brzmienia as B
        instr = 'sf:0:52' if self._sf() is not None else 'wb:aa'
        buf = None
        for p in pitches:
            seg = B.render_note(instr, p, dur, 90, self._sf(), P.SR)
            buf = seg if buf is None else (buf[:len(seg)] + seg[:len(buf)])
        buf = buf / max(1e-6, float(np.abs(buf).max())) * 0.7
        self.stop()
        self.eng.preroll, self.eng.ppos = buf.astype(np.float32), 0
        saved = (self.eng.pos, self.eng.loop, self.eng.stop_at_b)
        self.eng.loop, self.eng.stop_at_b = (self.eng.pos, self.eng.pos), True   # tylko dźwięk, bez muzyki po nim
        self.eng.playing = True
        QTimer.singleShot(int(dur * 1000) + 400, lambda: self._restore(saved))

    def _restore(self, saved):
        self.eng.playing = False
        self.eng.pos, self.eng.loop, self.eng.stop_at_b = saved

    def start_note(self):
        if not self.voices:
            return self.say(_tr("Ta pieśń nie ma nut do odtworzenia."))
        if 0 <= self.phr_i < len(self.phr):
            a, b = self.phr[self.phr_i]
        else:
            a, b = 0.0, 1e9
        n = self._first_note(a, b)
        if n is None:
            return self.say(_tr("Mój głos tu nie śpiewa."))
        self.say(_tr("Dźwięk początkowy: {a}.", a=spoken_note(n)))
        self._play_notes([n])

    def key_chord(self):
        key, orig, k = self.mw.song_key(self.sid) if self.sid else ("", "", 0)
        import modul_nuty as mn
        root = None
        if key:
            row = next((a for a in self.db.attachments(self.sid) if a['name'].lower().endswith(
                ('.mscz', '.mscx', '.musicxml', '.mxl', '.xml'))), None)
            if row:
                full = self.db.attachment(row['id'])
                d = self.db.get_derived(row['id'])
                kk = mn.score_key(row['name'], bytes(full['data']), bytes(d['mid']) if d and d['mid'] else None)
                if kk:
                    f, minor = mn.transposed_key(kk, self.transp)
                    root = (f * 7) % 12 + (9 if minor else 0)
                    root = 60 + root % 12
                    third = 3 if minor else 4
                    self.say(_tr("Tonacja {a}.", a=mn.key_name(f, minor)))
                    self._play_notes([root - 12, root, root + third, root + 7])
                    return
        self.say(_tr("Nie znam tonacji tej pieśni."))

    # ---------------- tempo, strój, metronom
    def transpose(self, d):
        self.transp = max(-12, min(12, self.transp + d))
        if self.sid:
            self.mw.settings.setValue(f"proba_transp/{self.sid}", self.transp)
        key = self.mw.song_key(self.sid)[0] if self.sid else ""
        self.say(_tr("Transpozycja {a} półtonów", a=f"{self.transp:+d}") + (f", {key}" if key else "") + ".")
        self._render()

    def set_tempo(self, d):
        self.tempo = max(30, min(200, self.tempo + d))
        self.say(_tr("Tempo {n} procent.", n=self.tempo))
        self._render()

    def metronome(self):
        on = not self.mw.settings.value("dostepny_metronom", False, type=bool)
        self.mw.settings.setValue("dostepny_metronom", on)
        self.eng.click_gain = 0.4 if on else 0.0
        self.say(_tr("Metronom włączony.") if on else _tr("Metronom wyłączony."))

    # ---------------- pokaz slajdów
    def slide(self, action):
        pw = getattr(self.mw, 'present', None)
        if not pw or not pw.isVisible():
            return self.say(_tr("Pokaz slajdów nie trwa."))
        pw.do_action(action)
        if action == 'black':
            return self.say(_tr("Czarny ekran.") if pw.black else _tr("Slajd widoczny."))
        self.say(_tr("Slajd {n} z {m}.", n=pw.i + 1, m=len(pw.deck)))

    def closeEvent(self, e):
        self.stop()
        self.eng.close()
        super().closeEvent(e)



def P_fold(s):
    import modul_hurt
    return modul_hurt.fold(s)
